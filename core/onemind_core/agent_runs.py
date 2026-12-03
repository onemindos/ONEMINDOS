# SPDX-License-Identifier: Apache-2.0
"""MH-13: the AGENT_RUNS ledger, a JetStream record of what the hub asked of each agent and what came back.

In plain words: when the hub prompts an agent (today: Legacy's turn on the agent bus) it writes one
record per step into a JetStream stream, so the history survives a restart and the owner can read
it per agent (GET /v1/agents/{name}/runs, the Runs tab in Legacy). A step is a `prompt`, a `chunk`
summary (counts, never the text), a `question`, an `approval` link or the `outcome`.

- **Signed.** Every record carries an `Agent-Sender` header (Synadia Agent Protocol §13, the MH-4
  format) signed with the gateway's own NATS key over the record's subject and body, and the
  header's nonce is the record's `Nats-Msg-Id`, so a retried publish is stored once. A prompt record
  also keeps the exact payload and the signed header that went to the agent, so authorship can be
  checked offline. `signature` in the history says `verified`, `invalid` or `unsigned` (a hub without
  a NATS seed has no identity and signs nothing, §13.4; the record says so, it is never faked).
- **Inside the core budget.** The stream comes from the subject tree (kind `agentrun`) and is made
  by jetstream.py with the other core streams: file storage, a share of the capped JetStream
  store, deny delete and purge, and a size and age limit, so a busy agent never fills the data disk.
- **Never retried.** After a gateway restart a run that has a prompt and no outcome is marked
  `failed` (reason `gateway_restarted`). The protocol has no cancel, so repeating the prompt could
  repeat a side effect.
- **Never in the way.** Writing a record never raises into the caller: NATS down or a refused publish
  is logged and the chat goes on. History is empty, with `state` saying why, when the ledger is not ready.
"""

from __future__ import annotations

import asyncio
import json
import logging
from collections import deque
from datetime import UTC, datetime
from typing import Any, Callable, Literal

from .agent_identity import SENDER_HEADER, SenderRejected, parse_header, sender_input, verify
from .natsconf import load_seed

log = logging.getLogger("onemind.agent_runs")

STREAM = "AGENT_RUNS"
SUBJECT_ROOT = "onemind.agentrun"
KINDS = ("prompt", "chunk", "question", "approval", "outcome")
OUTCOMES = ("completed", "failed")
MAX_SCAN = 2000     # records read from the stream for one history or restart sweep
MAX_RUNS = 50       # runs one history call returns, newest first
RESTART_REASON = "gateway_restarted"
Signature = Literal["verified", "invalid", "unsigned"]


def subject_for(agent: str, kind: str) -> str:
    return f"{SUBJECT_ROOT}.{agent}.{kind}"


def _signature(record_subject: str, body: bytes, header: str | None, gateway_user: str | None) -> Signature:
    """Check one stored record's own Agent-Sender offline: the subject and body it signed, by the gateway's key."""
    if not header:
        return "unsigned"
    try:
        parsed = parse_header(header)
    except SenderRejected:
        return "invalid"
    if not parsed or "sig" not in parsed or parsed["sub"] != record_subject:
        return "invalid"
    if gateway_user is not None and parsed["user"] != gateway_user:
        return "invalid"
    signed = sender_input(parsed["account"], parsed["user"], parsed["sub"], parsed["ts"], parsed["nonce"], body)
    return "verified" if verify(parsed["user"], signed, parsed["sig"]) else "invalid"


class AgentRuns:
    """The gateway's side of the ledger. `bus` is the NatsBus (its connection and signing identity)."""

    def __init__(self, bus, clock: Callable[[], datetime] = lambda: datetime.now(UTC)):
        self.bus, self.clock = bus, clock
        self.live: set[str] = set()   # runs this process started: the restart sweep never fails these
        self.swept = False

    # ------------------------------------------------------------------ writing
    def _js(self):
        nc = self.bus.nc if self.bus.connected else None
        return nc.jetstream() if nc is not None else None

    async def record(self, agent: str, run_id: str, kind: str, detail: dict[str, Any] | None = None) -> bool:
        """Append one signed record. Returns whether the stream stored it; never raises."""
        if kind not in KINDS:
            raise ValueError(f"unknown run record kind {kind!r}")
        js = self._js()
        if js is None:
            return False
        subject = subject_for(agent, kind)
        body = json.dumps({"v": 1, "run_id": run_id, "agent": agent, "kind": kind,
                           "at": self.clock().astimezone(UTC).isoformat(), "detail": detail or {}},
                          separators=(",", ":"), ensure_ascii=False).encode()
        headers = dict(self.bus.sender_headers(subject, body))  # signed once: a retry reuses it, so it dedupes
        if SENDER_HEADER in headers:
            headers["Nats-Msg-Id"] = json.loads(headers[SENDER_HEADER])["nonce"]
        for attempt in (1, 2):
            try:
                await js.publish(subject, body, headers=headers or None, stream=STREAM, timeout=3)
                return True
            except Exception as exc:  # NATS down, stream not ready, refused: the chat is never held up
                if attempt == 2:
                    log.warning("agent run record %s/%s not stored (%s)", agent, kind, exc.__class__.__name__)
        return False

    async def start(self, agent: str, run_id: str, *, subject: str, payload: bytes, sender: str | None) -> bool:
        """The prompt record: the exact payload and the Agent-Sender header that went to the agent."""
        self.live.add(run_id)
        return await self.record(agent, run_id, "prompt", {
            "subject": subject, "payload": payload.decode("utf-8", "replace"), "sender": sender})

    async def finish(self, agent: str, run_id: str, outcome: str, reason: str = "") -> bool:
        if outcome not in OUTCOMES:
            raise ValueError(f"unknown run outcome {outcome!r}")
        try:
            return await self.record(agent, run_id, "outcome", {"outcome": outcome, **({"reason": reason} if reason else {})})
        finally:
            self.live.discard(run_id)

    # ------------------------------------------------------------------ reading
    async def _read(self, filter_subject: str) -> list[dict]:
        """The last MAX_SCAN records on the filter, oldest first, each with its signature check."""
        js = self._js()
        if js is None:
            raise ConnectionError("not connected to NATS")
        from nats.js.api import AckPolicy, ConsumerConfig, DeliverPolicy
        from nats.js.errors import NotFoundError

        user = self._gateway_user()
        rows: deque[dict] = deque(maxlen=MAX_SCAN)
        try:
            sub = await js.pull_subscribe(filter_subject, stream=STREAM, config=ConsumerConfig(
                deliver_policy=DeliverPolicy.ALL, ack_policy=AckPolicy.NONE, inactive_threshold=30.0))
        except NotFoundError:
            return []
        try:
            while True:
                try:
                    batch = await sub.fetch(256, timeout=1.0)
                except TimeoutError:
                    break
                for msg in batch:
                    try:
                        data = json.loads(msg.data)
                    except ValueError:
                        continue
                    if isinstance(data, dict) and data.get("kind") in KINDS and isinstance(data.get("run_id"), str):
                        rows.append({**data, "seq": msg.metadata.sequence.stream,
                                     "signature": _signature(msg.subject, msg.data, (msg.headers or {}).get(SENDER_HEADER), user)})
                if len(batch) < 256:
                    break
        finally:
            await sub.unsubscribe()
        return list(rows)

    def _gateway_user(self) -> str | None:
        seed = getattr(self.bus, "nkey_seed", None)
        return load_seed(seed)[0] if seed is not None else None

    @staticmethod
    def _runs(records: list[dict]) -> list[dict]:
        by_run: dict[str, dict] = {}
        for r in records:
            run = by_run.setdefault(r["run_id"], {"run_id": r["run_id"], "agent": r["agent"], "started_at": None,
                                                  "state": "running", "reason": None, "records": []})
            run["records"].append({"seq": r["seq"], "kind": r["kind"], "at": r.get("at"),
                                   "detail": r.get("detail") if isinstance(r.get("detail"), dict) else {},
                                   "signature": r["signature"]})
            if r["kind"] == "prompt" and run["started_at"] is None:
                run["started_at"] = r.get("at")
            if r["kind"] == "outcome" and isinstance(r.get("detail"), dict):
                run["state"] = r["detail"].get("outcome") if r["detail"].get("outcome") in OUTCOMES else "failed"
                run["reason"] = r["detail"].get("reason")
        return list(by_run.values())

    async def history(self, agent: str, limit: int = MAX_RUNS) -> dict:
        """One agent's runs, newest first. `state` says whether the ledger could be read."""
        if not self.bus.url:
            return {"state": "off", "runs": []}
        try:
            records = await self._read(f"{SUBJECT_ROOT}.{agent}.*")
        except Exception as exc:
            log.info("agent run history not read (%s)", exc.__class__.__name__)
            return {"state": "unavailable", "runs": []}
        runs = [r for r in self._runs([r for r in records if r["agent"] == agent])]
        runs.sort(key=lambda r: r["records"][0]["seq"], reverse=True)
        return {"state": "ready", "runs": runs[:max(1, min(limit, MAX_RUNS))]}

    # ------------------------------------------------------------------ restart
    async def fail_open(self) -> int:
        """Mark every run that has a prompt and no outcome, and was not started by this process, as failed."""
        records = await self._read(f"{SUBJECT_ROOT}.>")
        failed = 0
        for run in self._runs(records):
            if run["state"] == "running" and run["run_id"] not in self.live and any(
                    r["kind"] == "prompt" for r in run["records"]):
                if await self.record(run["agent"], run["run_id"], "outcome",
                                     {"outcome": "failed", "reason": RESTART_REASON}):
                    failed += 1
        return failed

    async def sweep_once(self, interval_s: float = 5.0) -> None:
        """Wait for the stream, mark the runs a restart left open, once per process."""
        while not self.swept:
            try:
                self.swept = True if (self._js() is not None and await self.fail_open() >= 0) else False
            except Exception as exc:  # stream not made yet, or NATS went away: try again
                log.debug("agent run restart sweep waits (%s)", exc.__class__.__name__)
            if not self.swept:
                await asyncio.sleep(interval_s)
