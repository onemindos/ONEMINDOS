# SPDX-License-Identifier: Apache-2.0
"""Hub NATS accounts: one account per joined node (H-06; NETWORKING.md §7; contract §12.9).

Why accounts and not users with permissions: the FB-3 lab (research-output/evidence/lab/
fb3-mesh-nat, E2) showed nats-server v2.15.2 refuses `permissions` on leaf users, and a leaf in a
shared account could publish as any other node. With one account per node the isolation is
structural: whatever a node's leaf publishes lands in that node's own account, and the hub account
imports only that node's own subjects from it. Node A publishing `onemind.node.B.status` stays in
A's account, where nobody listens.

Layout of the generated file (included by the hub's nats.conf; the gateway rewrites it on every
join and removal, and a systemd path unit reloads NATS):

- account ONEMIND: the hub's own clients (gateway, hub onemindd) on the loopback client port, each
  with its own service nkey (CORE-SEC-4, #161), allowed on STANDARD connections only, so a leaf can
  never fall into it. A client with no key or an unknown key is refused. Without any service key
  (the dev compose stack, a box installed before #161) the account falls back to the passwordless
  `no_auth_user` "hub-local", also STANDARD only;
- account NODE_<node_id> per node: one nkey user (the node's own public key, sent at join; the
  seed never leaves the node), allowed on LEAFNODE connections only. It exports its
  status/event/jobresult subjects to ONEMIND and imports its own job subjects from it;
- account AGENTS (#627), written only when the owner has registered at least one agent key: one
  nkey user per agent principal `agent:<token>`, STANDARD connections only. Its users carry
  permissions (that works for client users; only leaf users refuse them). A registered candidate
  may publish its own heartbeat, status and MCP join-status request. An admitted agent can publish and
  subscribe its own Synadia Agent Protocol subjects, its own
  inbox `_INBOX_<token>.>` and the `$SRV` discovery subjects, answer what it is sent
  (allow_responses), and send `onemind.request.agent.<token>.<type>`, a service the hub exports, so
  the subject itself names the real sender. Its protocol subjects are bound to its NKEY (MH-3): a key
  registered with a binding (harness, owner, instance) gets exactly
  `agents.{prompt,status,hb}.<harness>.<owner>.<instance>` (instance `*` for a multi-session harness),
  so two Claude Code agents can both be `cc`; a key registered before MH-3, or without a binding, keeps
  `agents.{prompt,status,hb}.<token>.*.*`. No two users may hold overlapping protocol subjects
  (agent_subjects_overlap). MH-4: an admitted agent may also serve the `agents` micro service that
  every Synadia agent registers (`$SRV.*.agents`, `$SRV.*.agents.<id>`), and ONEMIND imports
  `$SRV.INFO.agents` (stream responses, one per agent), so the gateway reads each registration and
  checks its id_sig (agent_identity.py). Nothing else: no onemind.event/asset/node/audit
  subject, no JetStream (the account has none, and `$JS.>` is outside every allow list). ONEMIND
  imports the prompt service and the status and heartbeat streams, so the gateway talks to agents.
- hub sourcing (#747): the hub keeps a copy of each node's leaf outbox in a source stream
  (jetstream.HubSource, internal/leaf HubSourceStream). Each NODE_<id> exports to ONEMIND only what
  that needs, in the shape of the NATS "Mirrors and sources" page (cross-account): the consumer API
  of its outbox in its own JetStream domain and the flow-control replies as service exports, and the
  delivery subject as a stream export. The delivery subject sits under the node's own prefix, so a
  node can feed only its own source stream, and ONEMIND exports nothing back for it.

- account SYS and `system_account: SYS` (#620), written only when the service-key directory holds an
  `observer.pub`: one nkey user, the gateway's read-only observer, allowed on STANDARD connections
  only, that may subscribe to exactly the connect, disconnect and auth-error events of the server and
  may publish nothing. No other user is in SYS, so no app, agent or machine can read or send `$SYS`.
  MH-15: with the auth callout on, SYS also holds the gateway's kick user (a seed the gateway makes next to
  the callout's), which may only send `$SYS.REQ.SERVER.*.KICK` and read the answer on `_INBOX_kick.>`, and
  `system_account: SYS` is written even without an observer key.
  The server then announces every client and leaf connection and every refused sign-in there, and the
  gateway turns those into `fabric.*` audit lines and alerts (core/onemind_core/fabricwatch.py).

- MH-5 (D-029), only with ONEMIND_FABRIC_NATS_AUTH_CALLOUT=1 (default off; off, the file is byte for
  byte as before): the AGENTS account is always written, account AUTH holds the callout service's own
  user, and an `authorization { auth_callout }` line hands every AGENTS sign-in (and every unknown key)
  to the gateway (agent_callout.py), which answers with exactly the permissions of the static user
  line. The static lines stay, plus one "epoch" user whose key is a digest of them: nats-server
  v2.15.3 asks the callout again for its clients only when a static user's key changes
  (reload.go calloutInputsChanged), so a permission-only change (admission) must change a key too.
  auth_users lists the callout user and every node key: in config mode a leaf connection is always
  sent to the callout unless it is an auth user (auth.go), and nodes must not depend on the gateway.

The file holds public keys only; no secret is written.
"""

from __future__ import annotations

import base64
import hashlib
import os
import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

HUB_ACCOUNT = "ONEMIND"
HUB_LOCAL_USER = "hub-local"
NODE_ID_RE = re.compile(r"^[a-z0-9]{1,32}$")
_B32 = re.compile(r"^[A-Z2-7]+$")

SERVICE_RE = re.compile(r"^[a-z][a-z0-9-]{0,31}$")

# The system account (#620). The one service key that does not go into the hub account: the gateway's
# read-only observer of the server's own connect, disconnect and auth-error events.
SYS_ACCOUNT = "SYS"
OBSERVER_SERVICE = "observer"
# Exactly what the observer may subscribe to (nats-server v2.15.3 server/events.go: connectEventSubj,
# disconnectEventSubj, authErrorEventSubj). It publishes nothing: `deny: [">"]`.
OBSERVER_SUBJECTS = ("$SYS.ACCOUNT.*.CONNECT", "$SYS.ACCOUNT.*.DISCONNECT", "$SYS.SERVER.*.CLIENT.AUTH.ERR")

# Subjects a node publishes (contract §12.9), relative to onemind.node.<node_id>.
NODE_EXPORTS = ("status", "event.>", "jobresult.>")
# Subjects the hub sends to one node.
NODE_IMPORTS = ("job.>",)

POLICY_STREAM = "ONEMIND_POLICY"  # fabric_policy.py: the newest stop and revoke snapshot per machine (D-029 N7)


def policy_get_subject(node_id: str) -> str:
    """Where a node reads its newest policy snapshot (internal/jobs PolicyGetSubject)."""
    return f"onemind.node.{node_id}.policyget"


def policy_service(node_id: str) -> str:
    """The one hub service that returns a node's own snapshot: JetStream direct get, last message of
    its subject (allow_direct on ONEMIND_POLICY). Read-only; a node reads no other node's note."""
    return f"$JS.API.DIRECT.GET.{POLICY_STREAM}.onemind.node.{node_id}.policy"

# The AGENTS account (#627). An agent principal agent:<token> may use NATS only when <token> is one
# subject token (the `agent_name` part regex of sdk/schema/onemind.subjects.json): a dotted name
# would let agent "a" own a prefix of agent "a.b"'s subjects.
AGENTS_ACCOUNT = "AGENTS"
AGENT_TOKEN_RE = re.compile(r"^[a-z0-9_-]{1,63}$")
AGENT_VERBS = ("prompt", "status", "hb")  # Synadia Agent Protocol 0.3.1: agents.<verb>.<agent>.<owner>.<name>
AGENT_SERVICE = "agents"  # the protocol's one micro service name (§3.1)
AGENT_REGISTRATIONS = f"$SRV.INFO.{AGENT_SERVICE}"  # MH-4: what the gateway asks to read registrations
# MH-3: the owner binds a key to one harness token (Synadia's `cc`, `codex`, `hermes`), one owner label and
# one instance name, or `*` for every session of a multi-session harness. One NATS token each: no dot,
# wildcard, space or quote can reach the accounts file. `legacy` is the hub runtime's own harness
# (legacy/bus.py), so no AGENTS user may hold it. MH-6: `lobby` is where unknown keys send their heartbeat
# (agent_lobby.py), so no registered key may hold it either, as a harness or as an agent name.
AGENT_HARNESS_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,62}$")  # the third-token shape agent_discovery reads
AGENT_LABEL_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
LOBBY_HARNESS = "lobby"
RESERVED_HARNESSES = frozenset({"legacy", LOBBY_HARNESS})
# Account limits. Field names checked against nats-server v2.15.3 (server/opts.go parseAccountLimits:
# max_connections, max_subscriptions, max_payload, max_leafnodes; any other name fails the config).
AGENTS_LIMITS = (("max_connections", 64), ("max_subscriptions", 1024), ("max_payload", 262144), ("max_leafnodes", 0))
# How many reply messages an agent may send to one request it received, and for how long.
AGENT_RESPONSES = (1000, "10m")
# Hub sourcing of a leaf's outbox (#747). OUTBOX_STREAM is internal/leaf OutboxStream; a node's leaf
# runs JetStream in the domain node-<node_id> (internal/leaf Config.Domain).
OUTBOX_STREAM = "OUTBOX"


def node_domain(node_id: str) -> str:
    """The JetStream domain of a node's leaf."""
    return f"node-{node_id}"


def node_js_api(node_id: str) -> str:
    """The prefix under which the hub reaches the JetStream API of a node's leaf, over the leaf link."""
    return f"$JS.{node_domain(node_id)}.API"


def source_deliver_prefix(node_id: str) -> str:
    """Where a node's leaf delivers its outbox to the hub's source stream: under the node's own prefix."""
    return f"onemind.node.{node_id}.outbox"


def source_services(node_id: str) -> tuple[str, ...]:
    """The service subjects the hub's source stream needs in a node's account: create and delete its
    consumer on the outbox (nats-server v2.15.3 stream.go setupSourceConsumer, tryDeleteSourcingConsumer:
    CONSUMER.CREATE.<stream> plain or extended, CONSUMER.DELETE.<stream>.<consumer>) and answer flow
    control (consumer.go: $JS.FC.<stream>.<consumer>.<n>).

    Known gap: a leaf names its flow-control subject without its domain (the v1 format; v2 needs the
    leaf's js_ack_fc_v2 feature flag), so every node account imports the same $JS.FC.OUTBOX.> and the
    hub's empty flow-control replies (two sequence counters, no event) reach every node. Follow-up on
    #747: turn the flag on in internal/leaf's leaf.conf, then import $JS.FC.node-<id>.> per node."""
    api = node_js_api(node_id)
    return (f"{api}.CONSUMER.CREATE.{OUTBOX_STREAM}", f"{api}.CONSUMER.CREATE.{OUTBOX_STREAM}.>",
            f"{api}.CONSUMER.DELETE.{OUTBOX_STREAM}.>", f"$JS.FC.{OUTBOX_STREAM}.>")


def _crc16(data: bytes) -> int:
    """CRC-16/XMODEM, the checksum nkeys appends to every encoded key."""
    crc = 0
    for b in data:
        crc ^= b << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) if crc & 0x8000 else crc << 1
            crc &= 0xFFFF
    return crc


USER_PREFIX, ACCOUNT_PREFIX, SERVER_PREFIX = 20 << 3, 0, 13 << 3  # nkeys PrefixByteUser, Account, Server


def public_nkey_bytes(value: str, prefix: int = USER_PREFIX) -> bytes | None:
    """The raw Ed25519 public key of a well-formed public nkey of that kind (56 base32 chars, valid CRC)."""
    if not isinstance(value, str) or len(value) != 56 or not _B32.match(value):
        return None
    try:
        raw = base64.b32decode(value)  # 56 characters = 35 bytes, no padding
    except ValueError:
        return None
    if len(raw) != 35 or raw[0] != prefix or _crc16(raw[:-2]) != int.from_bytes(raw[-2:], "little"):
        return None
    return raw[1:33]


def is_user_public_nkey(value: str) -> bool:
    """True for a well-formed NATS *user* public nkey (prefix U, 56 base32 chars, valid CRC)."""
    return public_nkey_bytes(value) is not None


@dataclass(frozen=True)
class NodeAccount:
    node_id: str
    nkey: str  # the node's user public nkey

    def __post_init__(self):
        if not NODE_ID_RE.match(self.node_id):
            raise ValueError(f"node id {self.node_id!r} is not a lowercase id")
        if not is_user_public_nkey(self.nkey):
            raise ValueError(f"node {self.node_id}: not a NATS user public nkey")

    @property
    def account(self) -> str:
        return f"NODE_{self.node_id}"


@dataclass(frozen=True)
class ServiceKey:
    """A hub-local service (gateway, onemindd) and its user public nkey (CORE-SEC-4, #161)."""
    name: str
    nkey: str

    def __post_init__(self):
        if not SERVICE_RE.match(self.name):
            raise ValueError(f"service name {self.name!r} is not a lowercase name")
        if not is_user_public_nkey(self.nkey):
            raise ValueError(f"service {self.name}: not a NATS user public nkey")


@dataclass(frozen=True)
class AgentBinding:
    """MH-3: the protocol subjects an agent's key is approved for, `agents.<verb>.<harness>.<owner>.<instance>`."""
    harness: str
    owner: str
    instance: str  # one token, or "*" for every session of a multi-session harness

    def __post_init__(self):
        if not isinstance(self.harness, str) or not AGENT_HARNESS_RE.match(self.harness):
            raise ValueError("harness: one token of a-z, 0-9, '_' and '-'")
        if self.harness in RESERVED_HARNESSES:
            raise ValueError(f"harness: {self.harness!r} is reserved for the hub")
        if not isinstance(self.owner, str) or not AGENT_LABEL_RE.match(self.owner):
            raise ValueError("owner: one token of letters, digits, '_' and '-'")
        if not isinstance(self.instance, str) or not (self.instance == "*" or AGENT_LABEL_RE.match(self.instance)):
            raise ValueError("instance: one token of letters, digits, '_' and '-', or '*' for every session")


@dataclass(frozen=True)
class AgentUser:
    """An agent principal `agent:<token>` and the user public nkey it signs in to NATS with (#627).

    `binding` None is the pre-MH-3 grant: the third subject token is the principal token itself."""
    token: str
    nkey: str
    admitted: bool = True
    binding: AgentBinding | None = None

    def __post_init__(self):
        if not isinstance(self.token, str) or not AGENT_TOKEN_RE.match(self.token):
            raise ValueError(f"agent {self.token!r}: a NATS agent name is one token of a-z, 0-9, '_', '-'")
        if not is_user_public_nkey(self.nkey):
            raise ValueError(f"agent {self.token}: not a NATS user public nkey")
        if self.binding is not None and not isinstance(self.binding, AgentBinding):
            raise ValueError(f"agent {self.token}: binding must be an AgentBinding")

    @property
    def protocol_tail(self) -> str:
        """The last three tokens of every protocol subject this key may use."""
        b = self.binding
        return f"{self.token}.*.*" if b is None else f"{b.harness}.{b.owner}.{b.instance}"

    @property
    def principal_id(self) -> str:
        return f"agent:{self.token}"

    @property
    def inbox_prefix(self) -> str:
        return f"_INBOX_{self.token}"

    def subjects(self) -> list[str]:
        """What this agent may publish and subscribe on, besides replies and $SRV discovery."""
        return [f"agents.{v}.{self.protocol_tail}" for v in AGENT_VERBS] + [f"{self.inbox_prefix}.>"]

    def request_subject(self) -> str:
        """The request subject names the sender. Candidates can only learn their join status."""
        return f"onemind.request.agent.{self.token}.{'*' if self.admitted else 'mcp'}"

    def grants(self) -> tuple[list[str], list[str], tuple[int, str] | None]:
        """(publish allow, subscribe allow, allow_responses or None). The static user line and the auth
        callout's user JWT (MH-5, agent_callout.py) are both made from this, so they cannot differ."""
        own = self.subjects()
        if not self.admitted:
            # Keep the subscriptions valid through admission so the existing connection can start
            # answering after reload. The pending user cannot publish prompts or dynamic replies.
            pub = [f"agents.{v}.{self.protocol_tail}" for v in ("status", "hb")] + [self.request_subject()]
            return pub, own, None
        srv = ["$SRV.PING", "$SRV.INFO", "$SRV.STATS", f"$SRV.*.{self.token}", f"$SRV.*.{self.token}.*",
               f"$SRV.*.{AGENT_SERVICE}", f"$SRV.*.{AGENT_SERVICE}.*"]
        return [*own, self.request_subject()], [*own, *srv], AGENT_RESPONSES

    def permissions(self) -> str:
        pub, sub, resp = self.grants()
        q = lambda xs: ", ".join(f'"{x}"' for x in xs)  # noqa: E731
        out = f"permissions: {{publish: {{allow: [{q(pub)}]}}, subscribe: {{allow: [{q(sub)}]}}"
        return out + (f', allow_responses: {{max: {resp[0]}, expires: "{resp[1]}"}}}}' if resp else "}")


def agent_subjects_overlap(a: AgentUser, b: AgentUser) -> bool:
    """True when one protocol subject could be used by both keys (each token equal, or either is `*`).
    The broker would then let one agent speak as, or listen as, the other."""
    return all(x == y or "*" in (x, y) for x, y in zip(a.protocol_tail.split("."), b.protocol_tail.split(".")))


# MH-5 (D-029): the auth callout. AUTH holds only the callout service's user; the subject is nats-server's
# (v2.15.3 auth_callout.go AuthCalloutSubject). The service answers once per request and publishes nothing else.
AUTH_ACCOUNT = "AUTH"
CALLOUT_SUBJECT = "$SYS.REQ.USER.AUTH"
NOBODY = 'permissions: {publish: {deny: [">"]}, subscribe: {deny: [">"]}}'
# MH-15: the gateway's kick user in the system account (only with the callout on). It may ask the server to close
# one connection by id (nats-server v2.15.3 events.go clientKickReqSubj, KickClientReq {cid}) and read the answer
# on its own inbox; nothing else. The gateway picks the AGENTS connections to close (stop.py).
KICK_SUBJECT = "$SYS.REQ.SERVER.*.KICK"
KICK_INBOX = "_INBOX_kick"


@dataclass(frozen=True)
class Callout:
    """The callout's public keys: `issuer` (an account nkey "A...") signs every answer; `user` signs in to AUTH."""
    issuer: str
    user: str
    lobby_open: bool = False  # MH-6: part of the epoch, so closing the lobby (a Stop) re-asks for every candidate
    kick: str | None = None  # MH-15: the system-account user that closes AGENTS connections on Stop and revoke

    def __post_init__(self):
        if public_nkey_bytes(self.issuer, ACCOUNT_PREFIX) is None:
            raise ValueError("callout issuer: not a NATS account public nkey")
        if not is_user_public_nkey(self.user):
            raise ValueError("callout user: not a NATS user public nkey")
        if self.kick is not None and not is_user_public_nkey(self.kick):
            raise ValueError("callout kick user: not a NATS user public nkey")


def render_agents_account(agents: list[AgentUser], callout: Callout | None = None) -> list[str]:
    """The AGENTS account block: one user per line, so removing a line removes exactly one agent."""
    users = [f'      {{nkey: "{a.nkey}", allowed_connection_types: ["STANDARD"], {a.permissions()}}}  # {a.principal_id}'
             for a in agents]
    if callout is not None:  # a key nobody holds (a digest), that changes whenever any agent line changes
        digest = "\n".join(users) + ("\nlobby open" if callout.lobby_open else "")
        epoch = _encode(bytes([USER_PREFIX]), hashlib.sha256(digest.encode()).digest())
        users.append(f'      {{nkey: "{epoch}", allowed_connection_types: ["STANDARD"], {NOBODY}}}  # callout epoch')
    return [
        f"  {AGENTS_ACCOUNT}: {{",
        "    users: [",
        *users,
        "    ]",
        "    limits: {" + ", ".join(f"{k}: {v}" for k, v in AGENTS_LIMITS) + "}",
        "    exports: [",
        f'      {{service: "agents.prompt.>", accounts: ["{HUB_ACCOUNT}"], response_type: "stream"}}',
        f'      {{stream: "agents.status.>", accounts: ["{HUB_ACCOUNT}"]}}',
        f'      {{stream: "agents.hb.>", accounts: ["{HUB_ACCOUNT}"]}}',
        f'      {{service: "{AGENT_REGISTRATIONS}", accounts: ["{HUB_ACCOUNT}"], response_type: "stream"}}',
        "    ]",
        "    imports: [",
        f'      {{service: {{account: "{HUB_ACCOUNT}", subject: "onemind.request.agent.>"}}}}',
        "    ]",
        "  }",
    ]


# What the hub account may keep in JetStream: file storage only (no memory store: a restart must not
# lose events silently), capped in total. App streams are carved out of this (streams.py).
JETSTREAM_MAX_STREAMS = 32
JETSTREAM_MAX_CONSUMERS = 128


def render_accounts(nodes: Iterable[NodeAccount], services: Iterable[ServiceKey] = (),
                    jetstream_max_bytes: int = 0, agents: Iterable[AgentUser] = (),
                    callout: Callout | None = None) -> str:
    """The accounts include file. Deterministic: same nodes, services and agents, same bytes (no reload churn).

    jetstream_max_bytes > 0 turns JetStream on for the hub account with that file-storage cap. Node
    and agent accounts never get JetStream: a leaf's events are kept by its own outbox and by the hub
    account. With no agents the AGENTS account is left out and the file is byte for byte as before."""
    nodes = sorted({n.node_id: n for n in nodes}.values(), key=lambda n: n.node_id)
    services = sorted({s.name: s for s in services}.values(), key=lambda s: s.name)
    observer = next((s for s in services if s.name == OBSERVER_SERVICE), None)
    services = [s for s in services if s.name != OBSERVER_SERVICE]  # the observer lives in SYS, not ONEMIND
    agents = sorted({a.token: a for a in agents}.values(), key=lambda a: a.token)
    for i, a in enumerate(agents):  # the registry refuses this (agents_nats.set); never write it either
        if clash := next((b for b in agents[i + 1:] if agent_subjects_overlap(a, b)), None):
            raise ValueError(f"{a.principal_id} and {clash.principal_id} would share protocol subjects")
    if services:  # strict: every hub-local client signs with its own key
        hub_users = [f'      {{nkey: "{s.nkey}", allowed_connection_types: ["STANDARD"]}}  # {s.name}'
                     for s in services]
    else:  # no service keys: the passwordless loopback user (see the module docstring)
        hub_users = [f'      {{user: "{HUB_LOCAL_USER}", allowed_connection_types: ["STANDARD"]}}']
    out = [
        "# Generated by the OneMind gateway (core/onemind_core/natsconf.py). Do not edit: rewritten on",
        "# every node join and removal. Public keys only. One account per node (H-06, FB-3 lab E2).",
        "accounts {",
        f"  {HUB_ACCOUNT}: {{",
        "    users: [",
        *hub_users,
        "    ]",
    ]
    if jetstream_max_bytes > 0:
        out.append(f"    jetstream: {{max_mem: 0, max_file: {int(jetstream_max_bytes)}, "
                   f"max_streams: {JETSTREAM_MAX_STREAMS}, max_consumers: {JETSTREAM_MAX_CONSUMERS}}}")
    imports = []
    for n in nodes:
        imports += [f'      {{stream: {{account: "{n.account}", subject: "onemind.node.{n.node_id}.{s}"}}}}'
                    for s in NODE_EXPORTS]
        imports += [f'      {{service: {{account: "{n.account}", subject: "{s}"}}}}' for s in source_services(n.node_id)]
        imports.append(f'      {{stream: {{account: "{n.account}", subject: "{source_deliver_prefix(n.node_id)}.>"}}}}')
    exports = [
        f'      {{stream: "onemind.node.{n.node_id}.{s}", accounts: ["{n.account}"]}}'
        for n in nodes for s in NODE_IMPORTS
    ]
    if jetstream_max_bytes > 0:  # D-029 N7: each node reads its own stop and revoke snapshot, nothing else
        exports += [f'      {{service: "{policy_service(n.node_id)}", accounts: ["{n.account}"]}}' for n in nodes]
    if agents or callout:  # the gateway prompts agents and hears their status and heartbeats; agents send requests
        imports += [
            f'      {{service: {{account: "{AGENTS_ACCOUNT}", subject: "agents.prompt.>"}}}}',
            f'      {{stream: {{account: "{AGENTS_ACCOUNT}", subject: "agents.status.>"}}}}',
            f'      {{stream: {{account: "{AGENTS_ACCOUNT}", subject: "agents.hb.>"}}}}',
            f'      {{service: {{account: "{AGENTS_ACCOUNT}", subject: "{AGENT_REGISTRATIONS}"}}}}',
        ]
        exports.append(f'      {{service: "onemind.request.agent.>", accounts: ["{AGENTS_ACCOUNT}"]}}')
    out += ["    imports: [", *imports, "    ]"] if imports else []
    out += ["    exports: [", *exports, "    ]"] if exports else []
    out.append("  }")
    for n in nodes:
        out += [
            f"  {n.account}: {{",
            f'    users: [{{nkey: "{n.nkey}", allowed_connection_types: ["LEAFNODE"]}}]',
            "    exports: [",
            *[f'      {{stream: "onemind.node.{n.node_id}.{s}", accounts: ["{HUB_ACCOUNT}"]}}' for s in NODE_EXPORTS],
            *[f'      {{service: "{s}", accounts: ["{HUB_ACCOUNT}"]}}' for s in source_services(n.node_id)],
            f'      {{stream: "{source_deliver_prefix(n.node_id)}.>", accounts: ["{HUB_ACCOUNT}"]}}',
            "    ]",
            "    imports: [",
            *[f'      {{stream: {{account: "{HUB_ACCOUNT}", subject: "onemind.node.{n.node_id}.{s}"}}}}'
              for s in NODE_IMPORTS],
            *([f'      {{service: {{account: "{HUB_ACCOUNT}", subject: "{policy_service(n.node_id)}"}}, '
               f'to: "{policy_get_subject(n.node_id)}"}}'] if jetstream_max_bytes > 0 else []),
            "    ]",
            "  }",
        ]
    if agents or callout:
        out += render_agents_account(agents, callout)
    if callout is not None:
        out += [f"  {AUTH_ACCOUNT}: {{",
                f'    users: [{{nkey: "{callout.user}", allowed_connection_types: ["STANDARD"], permissions: '
                f'{{publish: {{deny: [">"]}}, subscribe: {{allow: ["{CALLOUT_SUBJECT}"]}}, '
                f'allow_responses: {{max: 1, expires: "10s"}}}}}}]  # callout',
                "  }"]
    kick = callout.kick if callout is not None else None
    subs = ", ".join(f'"{x}"' for x in OBSERVER_SUBJECTS)
    observer_user = (f'{{nkey: "{observer.nkey}", allowed_connection_types: ["STANDARD"], '
                     f'permissions: {{publish: {{deny: [">"]}}, subscribe: {{allow: [{subs}]}}}}}}') if observer else None
    if kick is None and observer_user is not None:  # byte for byte as before MH-15
        out += [f"  {SYS_ACCOUNT}: {{", f"    users: [{observer_user}]  # {OBSERVER_SERVICE}", "  }"]
    elif kick is not None:
        out += [f"  {SYS_ACCOUNT}: {{", "    users: [",
                *([f"      {observer_user}  # {OBSERVER_SERVICE}"] if observer_user else []),
                (f'      {{nkey: "{kick}", allowed_connection_types: ["STANDARD"], permissions: '
                 f'{{publish: {{allow: ["{KICK_SUBJECT}"]}}, subscribe: {{allow: ["{KICK_INBOX}.>"]}}}}}}  # kick'),
                "    ]", "  }"]
    out.append("}")
    if observer is not None or kick is not None:
        out.append(f"system_account: {SYS_ACCOUNT}")
    if callout is not None:  # one line: onemind-nats-reload restarts NATS when it changes (no reload for it)
        bypass = ", ".join(f'"{k}"' for k in [callout.user, *(n.nkey for n in nodes)])
        out.append(f'authorization {{auth_callout {{issuer: "{callout.issuer}", account: "{AUTH_ACCOUNT}", '
                   f'auth_users: [{bypass}], allowed_accounts: ["{AGENTS_ACCOUNT}"]}}}}')
    if not services:
        out.append(f'no_auth_user: "{HUB_LOCAL_USER}"')
    out.append("")
    return "\n".join(out)


def load_service_keys(directory: Path | None) -> list[ServiceKey]:
    """Every `<service>.pub` in `directory` (ONEMIND_FABRIC_NATS_SERVICE_KEYS). A bad file raises:
    silently skipping it would lock that service out of NATS."""
    if directory is None or not directory.is_dir():
        return []
    return [ServiceKey(p.stem, p.read_text(encoding="ascii").strip()) for p in sorted(directory.glob("*.pub"))]


def _encode(prefix: bytes, payload: bytes) -> str:
    raw = prefix + payload
    return base64.b32encode(raw + _crc16(raw).to_bytes(2, "little")).decode().rstrip("=")


def new_user_key(prefix: int = USER_PREFIX) -> tuple[str, str]:
    """A fresh NATS nkey pair as (seed "SU...", public "U..."), in the nkeys encoding (Ed25519,
    base32, CRC-16), made with `cryptography`. The seed is a secret; the public key is not.
    `prefix` ACCOUNT_PREFIX makes an account pair ("SA...", "A..."), as the callout issuer (MH-5)."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat, PublicFormat

    key = Ed25519PrivateKey.generate()
    seed = key.private_bytes(Encoding.Raw, PrivateFormat.Raw, NoEncryption())
    pub = key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    seed_type = 18 << 3  # nkeys PrefixByteSeed
    seed_prefix = bytes([seed_type | (prefix >> 5), (prefix & 31) << 3])
    return _encode(seed_prefix, seed), _encode(bytes([prefix]), pub)


def load_seed(path: Path, prefix: int = USER_PREFIX):
    """Read a user (or, with `prefix`, account) nkey seed file: returns (public key "U...", sign(bytes) ->
    64-byte Ed25519 signature). With `cryptography`, not the `nkeys` package, which has no wheel for the
    image's --only-binary install (#269)."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

    text = Path(path).read_text(encoding="ascii").strip()
    try:
        raw = base64.b32decode(text + "=" * (-len(text) % 8))
    except ValueError:
        raw = b""
    if (len(raw) != 36 or _crc16(raw[:-2]) != int.from_bytes(raw[-2:], "little")
            or raw[0] != (18 << 3 | prefix >> 5) or raw[1] != (prefix & 31) << 3):
        raise ValueError(f"{path} is not a NATS {'user' if prefix == USER_PREFIX else 'account'} nkey seed")
    key = Ed25519PrivateKey.from_private_bytes(raw[2:34])
    pub = _encode(bytes([prefix]), key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw))
    return pub, key.sign


def make_service_key(directory: Path, name: str) -> str:
    """Write `<name>.nk` (seed, 0600) and `<name>.pub` (0644) once; keep an existing pair.
    Returns the public key. The installer then hands the seed file to the service's user."""
    if not SERVICE_RE.match(name):
        raise ValueError(f"service name {name!r} is not a lowercase name")
    directory.mkdir(parents=True, exist_ok=True)
    seed_file, pub_file = directory / f"{name}.nk", directory / f"{name}.pub"
    if seed_file.exists() and pub_file.exists():
        return pub_file.read_text(encoding="ascii").strip()
    seed, pub = new_user_key()
    fd = os.open(seed_file, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.write(fd, (seed + "\n").encode())
    finally:
        os.close(fd)
    os.chmod(seed_file, 0o600)
    pub_file.write_text(pub + "\n", encoding="ascii")
    os.chmod(pub_file, 0o644)
    return pub


def write_accounts(path: Path, nodes: Iterable[NodeAccount], services: Iterable[ServiceKey] = (),
                   jetstream_max_bytes: int = 0, agents: Iterable[AgentUser] = (), *, force_reload: bool = False,
                   callout: Callout | None = None) -> bool:
    """Write the public include atomically. Return true when the watcher needs to reload it."""
    body = render_accounts(nodes, services, jetstream_max_bytes, agents, callout).encode()
    try:
        if not force_reload and path.read_bytes() == body:
            return False
    except OSError:
        pass
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o644)
    try:
        os.write(fd, body)
        os.fsync(fd)
    finally:
        os.close(fd)
    os.chmod(tmp, 0o644)
    os.replace(tmp, path)  # a rename, so the systemd path unit sees one change and NATS never half a file
    return True


USAGE = """usage: python -m onemind_core.natsconf ACCOUNTS_FILE [SERVICE_KEYS_DIR]
       python -m onemind_core.natsconf service-key SERVICE_KEYS_DIR NAME"""


def main(argv: list[str] | None = None) -> int:
    """The installer's steps on the hub. `service-key DIR NAME` makes a service's nkey pair (kept if
    it exists) and prints the public key. `ACCOUNTS_FILE [DIR]` writes the first accounts file (hub
    account, plus the service keys in DIR) before the hub NATS first starts; an existing file is
    left alone, and the gateway rewrites it from the ledger and DIR when it starts."""
    import sys

    args = sys.argv[1:] if argv is None else argv
    if len(args) == 3 and args[0] == "service-key":
        print(make_service_key(Path(args[1]), args[2]))
        return 0
    if len(args) not in (1, 2) or args[0] == "service-key":
        print(USAGE, file=sys.stderr)
        return 2
    path = Path(args[0])
    if not path.exists():
        write_accounts(path, [], load_service_keys(Path(args[1])) if len(args) == 2 else [],
                       int(os.environ.get("ONEMIND_FABRIC_JETSTREAM_MAX_BYTES") or 0))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
