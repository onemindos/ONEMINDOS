# SPDX-License-Identifier: Apache-2.0
"""The v1 event catalogue: which events become notifications and alerts (contract §12.14).

An incoming event (an `onemind.event.v1` envelope from `publish_event`, a node outbox event from
NATS, or an action-ledger audit line mapped by `from_audit`) is looked up here by its type:

- `open`:    opens or updates the alert `dedupe` (one per key while open) and notifies its audience;
- `resolve`: resolves the alerts named in `resolves` (and tells the audience it cleared, if the
             alert had `notify_resolve`);
- `notify`:  a one-off inbox item (and may also resolve alerts);
- `inbox`:   a one-off inbox item that is never pushed to a channel (in-app only).

Types not listed are ignored. The gateway orders its five alert levels from info to emergency.
Topics are the fixed tree of contract §12.14.
"""

from __future__ import annotations

import string
from collections.abc import Callable
from dataclasses import dataclass, field

if __package__:  # Runtime imports only. `make lint` also runs this file with the standard library alone.
    from ..events import SEVERITIES

    RANK = {s: i for i, s in enumerate(SEVERITIES)}
TOPICS = ("approvals", "backups", "updates", "nodes", "apps", "storage", "security", "automation")

# Audiences: who receives it (resolved to people by role; contract §12.14 / N-R9).
OWNERS = "owners"
OWNERS_AND_REQUESTER = "owners+requester"
OWNERS_AND_ADULTS = "owners+adults"
PERSON = "person"  # only the person named by data.person_id (their own download, #693); never pushed for them by role


@dataclass(frozen=True)
class Spec:
    type: str
    kind: str                     # open | resolve | notify | inbox
    topic: str
    severity: str = "info"
    title: str = ""
    body: str = ""
    dedupe: str | None = None     # alert key template (kind open)
    resolves: tuple[str, ...] = ()
    audience: str = OWNERS
    link: str | None = None
    fix: Callable[[dict], dict | None] | None = None
    notify_resolve: bool = False  # tell the audience when the alert clears
    auto_resolve: bool = True     # False: only an owner can resolve it (§12.14)
    learn_more: str | None = None
    unless_alerted: str | None = None  # alert key template: left out for whoever already got that open alert
    aliases: tuple[str, ...] = field(default=())


class _Missing(dict):
    def __missing__(self, key: str) -> str:
        return "?"


_FMT = string.Formatter()


def render(template: str, data: dict) -> str:
    """str.format with missing keys shown as "?", only plain field names (no attribute access)."""
    safe = {k: v for k, v in data.items() if isinstance(v, (str, int, float, bool)) or v is None}
    out = []
    for literal, name, _spec, _conv in _FMT.parse(template):
        out.append(literal)
        if name is not None:
            out.append(str(_Missing(safe)[name]) if name.isidentifier() else "?")
    return "".join(out)


def _fix(type_: str, *keys: str) -> Callable[[dict], dict | None]:
    def make(data: dict) -> dict | None:
        params = {k: data[k] for k in keys if data.get(k) is not None}
        return {"type": type_, "params": params} if len(params) == len(keys) else None
    return make


def _topic_for_action(action_type: str | None) -> str:
    prefix = (action_type or "").split(".", 1)[0]
    return {"app": "apps", "backup": "backups", "node": "nodes", "os": "updates",
            "automation": "automation", "tls": "security", "agent": "security"}.get(prefix, "apps")


# Where a download is now (GET /v1/files/downloads/{id}): the page and the phone ask with the reader's own rights.
_DOWNLOAD = "/files/downloads/{download_id}"
_DOCS = "https://github.com/onemindos/ONEMINDOS/blob/main/docs"
_NODE_HELP = "https://github.com/onemindos/ONEMINDOS/blob/main/site/src/content/docs/docs/guides/troubleshooting.md"
_STORAGE_HELP = f"{_DOCS}/leap/core/STORAGE-ACTIONS.md"


_SPECS = [
    # ---- approvals and actions (from the action ledger) ----------------------------------
    Spec("approval.requested", "open", "approvals", "info",
         "Needs your approval: {action_label}", "{requested_by_label} asked. Expires {expires_at}.",
         dedupe="approval:{action_id}", link="/approvals/{action_id}",
         learn_more=f"{_DOCS}/learning/09-gateway-approvals-agents-mcp.md"),
    Spec("approval.closed", "resolve", "approvals", resolves=("approval:{action_id}",)),
    # Gateway permissions PR 13: an owner's standing approval accepted a request. It carries a Revoke rule
    # action and never an approve one. `each` rules are pushed; `digest` rules go to the inbox and the
    # daily list; `silent` (read-only rules) is not notified at all.
    Spec("approval.auto", "notify", "approvals", "info",
         "Approved by your rule: {action_label}",
         "{requested_by_label} asked; rule {policy_id} approved it ({uses} today). Revoke the rule if this is not what you meant.",
         link="/settings/permissions/rules/{policy_id}"),
    Spec("approval.auto.digest", "notify", "approvals", "info",
         "Approved by your rules today: {count}",
         "{count} requests went through on rules you made. Rules in force: {rules} ({forever} with no end date).",
         link="/settings/permissions/auto-approved"),
    Spec("action.succeeded", "notify", "apps", "info",
         "Done: {action_label}", "{message}", audience=OWNERS_AND_REQUESTER,
         link="/activity/{action_id}", resolves=("approval:{action_id}",)),
    Spec("action.failed", "notify", "apps", "warning",
         "Failed: {action_label}", "{message}", audience=OWNERS_AND_REQUESTER,
         link="/activity/{action_id}", resolves=("approval:{action_id}",)),
    Spec("action.outcome_unknown", "open", "apps", "critical",
         "Outcome unknown: {action_label}",
         "OneMind cannot tell whether this change was applied. Check the app before retrying. {message}",
         dedupe="action:{action_id}", link="/activity/{action_id}", auto_resolve=False,
         learn_more=f"{_DOCS}/learning/09-gateway-approvals-agents-mcp.md"),
    # ---- work (in the app only; addressed to the assignee named in person_id) -------------
    Spec("work.task.assigned", "inbox", "automation", "info", "Assigned to you: {title}", "",
         audience=PERSON, link="/work"),
    Spec("work.task.due_soon", "inbox", "automation", "info", "Due soon: {title}", "Due {due_at}.",
         audience=PERSON, link="/work"),
    Spec("work.task.overdue", "inbox", "automation", "warning", "Overdue: {title}", "Was due {due_at}.",
         audience=PERSON, link="/work"),
    # ---- nodes ---------------------------------------------------------------------------
    Spec("node.joined", "notify", "nodes", "info", "Node {node_id} joined",
         "The node joined as a {role}.", link="/nodes"),
    Spec("node.stale", "inbox", "nodes", "info", "{hostname} is late",
         "No heartbeat from {hostname} for {age_s} s.", link="/nodes/{node_id}"),
    Spec("node.offline", "open", "nodes", "warning", "{hostname} is offline",
         "No heartbeat from {hostname} for {age_s} s.", dedupe="node:{node_id}:offline",
         link="/nodes/{node_id}", notify_resolve=True, learn_more=_NODE_HELP),
    Spec("node.online", "resolve", "nodes", resolves=("node:{node_id}:offline",)),
    Spec("disk.low", "open", "storage", "warning", "Disk almost full on {hostname}",
         "{free_pct}% free on {mount} ({free_gb} GB).", dedupe="node:{node_id}:disk",
         link="/nodes/{node_id}", notify_resolve=True, learn_more=_STORAGE_HELP),
    Spec("disk.ok", "resolve", "storage", resolves=("node:{node_id}:disk",)),
    Spec("disk.budget_near", "open", "storage", "warning", "Image disk filling up on {hostname}",
         "{disk_used_pct}% used; the image budget is {budget_pct}%. OneMind already removes only superseded "
         "app images (never an installed app's, stopped or not); add a disk or remove apps you no longer need.",
         dedupe="node:{node_id}:disk_budget", link="/nodes/{node_id}", notify_resolve=True, learn_more=_STORAGE_HELP),
    Spec("disk.budget_ok", "resolve", "storage", resolves=("node:{node_id}:disk_budget",)),
    Spec("memory.high", "open", "nodes", "warning", "Memory almost full on {hostname}",
         "{used_pct}% of memory in use.", dedupe="node:{node_id}:memory", link="/nodes/{node_id}", learn_more=_NODE_HELP),
    Spec("memory.ok", "resolve", "nodes", resolves=("node:{node_id}:memory",)),
    Spec("temperature.high", "open", "nodes", "warning", "{hostname} is running hot",
         "{temp_c} °C (limit {limit_c} °C).", dedupe="node:{node_id}:temperature",
         link="/nodes/{node_id}", notify_resolve=True, learn_more=_NODE_HELP),
    Spec("temperature.ok", "resolve", "nodes", resolves=("node:{node_id}:temperature",)),
    Spec("hardware.corrected", "open", "nodes", "warning", "Corrected memory errors on {hostname}",
         "The memory controller has recorded {count} corrected errors since reset.", dedupe="node:{node_id}:edac:corrected",
         link="/nodes/{node_id}", learn_more=f"{_DOCS}/learning/box-care.md"),
    Spec("hardware.corrected_clear", "resolve", "nodes", resolves=("node:{node_id}:edac:corrected",)),
    Spec("hardware.uncorrected", "open", "nodes", "critical", "Uncorrected memory errors on {hostname}",
         "The memory controller has recorded {count} uncorrected errors since reset.", dedupe="node:{node_id}:edac:uncorrected",
         link="/nodes/{node_id}", learn_more=f"{_DOCS}/learning/box-care.md"),
    Spec("hardware.uncorrected_clear", "resolve", "nodes", resolves=("node:{node_id}:edac:uncorrected",)),
    Spec("hardware.pcie_errors", "open", "nodes", "warning", "PCIe errors on {hostname}",
         "rasdaemon counted {count} PCIe errors in the last day, among its newest 4096 PCIe records.",
         dedupe="node:{node_id}:ras:pcie_errors", link="/nodes/{node_id}", learn_more=f"{_DOCS}/learning/box-care.md"),
    Spec("hardware.pcie_errors_clear", "resolve", "nodes", resolves=("node:{node_id}:ras:pcie_errors",)),
    Spec("hardware.machine_checks", "open", "nodes", "warning", "CPU machine checks on {hostname}",
         "rasdaemon counted {count} machine checks in the last day, among its newest 4096 machine-check records.",
         dedupe="node:{node_id}:ras:machine_checks", link="/nodes/{node_id}", learn_more=f"{_DOCS}/learning/box-care.md"),
    Spec("hardware.machine_checks_clear", "resolve", "nodes", resolves=("node:{node_id}:ras:machine_checks",)),
    Spec("power.on_battery", "open", "nodes", "warning", "{hostname} is running on battery",
         "Check the power supply.", dedupe="node:{node_id}:on_battery", link="/nodes/{node_id}",
         notify_resolve=True, learn_more=f"{_DOCS}/HARDWARE.md"),
    Spec("power.on_mains", "resolve", "nodes", resolves=("node:{node_id}:on_battery",)),
    Spec("cpu.high", "open", "nodes", "warning", "{hostname} is overloaded",
         "CPU at {cpu_pct}% for {minutes} minutes.", dedupe="node:{node_id}:cpu", link="/nodes/{node_id}", learn_more=_NODE_HELP),
    Spec("cpu.ok", "resolve", "nodes", resolves=("node:{node_id}:cpu",)),
    Spec("storage.disk.warning", "open", "storage", "warning", "Disk health warning on {node_id}",
         "Check the health report for {disk} in Storage.", dedupe="storage:{node_id}:disk:{disk_key}",
         link="/storage", learn_more=_STORAGE_HELP),
    Spec("storage.disk.failing", "open", "storage", "critical", "Disk failing on {node_id}",
         "Check {disk} in Storage and verify an off-box backup.", dedupe="storage:{node_id}:disk:{disk_key}",
         link="/storage", learn_more=_STORAGE_HELP),
    Spec("storage.disk.ok", "resolve", "storage", resolves=("storage:{node_id}:disk:{disk_key}",)),
    # P-10: smartd (the background disk watcher on the image) raised a warning. Only an owner clears it.
    Spec("storage.smart.warning", "open", "storage", "warning", "Disk warning on {device}",
         "{message} Check {device} in Storage and keep a backup.", dedupe="storage:{node_id}:smartd:{alert_id}",
         link="/storage", auto_resolve=False, learn_more=_STORAGE_HELP),
    Spec("storage.smart.failing", "open", "storage", "critical", "Disk failing: {device}",
         "{message} Back up now, then check {device} in Storage.", dedupe="storage:{node_id}:smartd:{alert_id}",
         link="/storage", auto_resolve=False, learn_more=_STORAGE_HELP),
    # ---- automation and security ---------------------------------------------------------
    Spec("auth.remote_recovery.started", "notify", "security", "critical", "Remote approval recovery requested",
         "A new proven key can be added after {available_at}. Cancel the request in Sign-in keys if you did not start it.",
         link="/settings/sign-in-keys"),
    Spec("automation.breaker.opened", "open", "automation", "warning", "Automation paused: {name}",
         "{failures} requests failed. Review the rule and run a dry run before enabling it again.",
         dedupe="automation:{rule_id}:breaker", link="/automation", learn_more=f"{_DOCS}/leap/core/AUTOMATION.md"),
    Spec("automation.rule.enabled", "resolve", "automation", resolves=("automation:{rule_id}:breaker",)),
    Spec("security.owner_override.enabled", "open", "security", "warning", "Owner overrides are enabled",
         "An owner may approve eligible app installs with a failed scan. Review the gateway setting.",
         dedupe="owner-override-enabled", link="/activity", learn_more=f"{_DOCS}/leap/core/SECRETS.md",
         auto_resolve=False),
    Spec("app.owner_override", "notify", "security", "critical", "Owner override for {app_id}",
         "An owner approved the install despite a failed scan. Review the audit entry in Activity.",
         link="/activity"),
    # Design 25c: owner access recovered with the printed kit at the box's console. Every owner is told.
    Spec("auth.recovery.kit.unlocked", "notify", "security", "critical", "Owner access recovered at the box",
         "Someone typed this box's emergency kit key on its own console. If it was not you, change your password, "
         "remove passkeys you do not recognise and keep the kit somewhere safer.", link="/activity"),
    Spec("auth.recovery.kit.failed", "notify", "security", "warning", "Wrong emergency kit key at the box",
         "Someone typed a wrong kit key on the box's own console. After five wrong keys the box waits before the "
         "next try; nothing is deleted.", link="/activity"),
    # What the kit session then changed: each step is its own notice, so an owner who did not do it sees exactly what.
    Spec("auth.recovery.kit.password_set", "notify", "security", "critical", "Owner password changed at the box",
         "An owner's password was set from the box's console with the emergency kit, and every device signed in with "
         "it was signed out. If it was not you, recover access with your kit and change it again.", link="/activity"),
    Spec("auth.recovery.kit.passkey_removed", "notify", "security", "critical", "Passkey removed at the box",
         "A passkey was removed from the box's console with the emergency kit. It no longer signs in or approves "
         "anything.", link="/activity"),
    Spec("auth.recovery.kit.authenticator_cleared", "notify", "security", "critical",
         "Authenticator code turned off at the box",
         "An owner's authenticator code was turned off from the box's console with the emergency kit. Set it up "
         "again after you sign in.", link="/activity"),
    Spec("auth.recovery.kit.code_issued", "notify", "security", "warning", "Passkey sign-in code made at the box",
         "A one-time code to add a passkey was made on the box's console with the emergency kit. It works once, "
         "for 15 minutes.", link="/activity"),
    # ---- apps ----------------------------------------------------------------------------
    Spec("app.unhealthy", "open", "apps", "warning", "{app_id} is not working",
         "{reason}", dedupe="app:{app_id}:health", audience=OWNERS_AND_ADULTS,
         link="/apps/{app_id}", fix=_fix("app.restart", "app_id"), notify_resolve=True),
    Spec("app.healthy", "resolve", "apps", resolves=("app:{app_id}:health", "app:{app_id}:rollback")),
    # App rollback (appstore/releases.py): an app updated in the last day has not been healthy for the owner's minutes.
    # The fix files app.rollback without data: the owner approves it, and chooses on the app page to restore data.
    Spec("app.rollback_suggested", "open", "apps", "warning", "{app_id} is not healthy since its update",
         "Not healthy for {minutes} minutes since the update to {from_version}. You can roll it back to "
         "{to_version}; its data stays as it is unless you choose to restore it.",
         dedupe="app:{app_id}:rollback", link="/apps/{app_id}", fix=_fix("app.rollback", "app_id")),
    # Automatic app updates (appstore/autoupdate.py): the one notice the owner gets per update the switch made.
    Spec("app.auto_updated", "notify", "apps", "info", "{name} updated to {to_version}",
         "Updated automatically from the OneMind catalogue and healthy since. Turn this off in Update policy.",
         link="/apps/{app_id}"),
    Spec("app.auto_update_rolled_back", "notify", "apps", "warning", "{name} was put back to {to_version}",
         "The automatic update to {from_version} was rolled back: {why}. Its code and settings are as before; its "
         "data stays as it is (you can restore the pre-update copy on the app's page).", link="/apps/{app_id}"),
    Spec("app.auto_update_failed", "notify", "apps", "warning", "{name} did not update",
         "The automatic update did not go through: {why}.", link="/apps/{app_id}"),
    Spec("app.crashlooping", "open", "apps", "warning", "{app_id} keeps restarting",
         "{restarts} restarts in {window_min} minutes. Last exit: {last_exit_reason}.",
         dedupe="app:{app_id}:crashloop", link="/apps/{app_id}", fix=_fix("app.restart", "app_id")),
    Spec("app.crashloop_ended", "resolve", "apps", resolves=("app:{app_id}:crashloop",)),
    # app.needs_attention has two senders, told apart by `cause` (one alert key each, so each closes on its own):
    #   drift      Market 3.0 task 12 (monitoring): what runs differs from what the owner approved;
    #   attention  Market 3.0 task 8 (appstore/recheck.py): the daily or weekly re-check found something new.
    # Both are reported only (nothing is changed, so no `fix`); topic_for files the re-check under security.
    Spec("app.needs_attention", "open", "apps", "warning", "{app_id} needs attention",
         "{reason} Nothing was changed; you decide what to do.", dedupe="app:{app_id}:{cause}",
         audience=OWNERS_AND_ADULTS, link="/apps/{app_id}", notify_resolve=True,
         learn_more=f"{_DOCS}/leap/core/APP-LIFECYCLE.md"),
    Spec("app.attention_ended", "resolve", "apps", resolves=("app:{app_id}:drift",)),
    Spec("app.restarted", "inbox", "apps", "info", "{app_id} restarted",
         "Component {component} restarted ({last_exit_reason}).", link="/apps/{app_id}"),
    Spec("app.oom_killed", "notify", "apps", "warning", "{app_id} ran out of memory",
         "Component {component} was stopped for using too much memory and restarted.", link="/apps/{app_id}"),
    Spec("app.rolled_back", "open", "apps", "warning", "{app_id} was rolled back",
         "{reason}", dedupe="app:{app_id}:revert", link="/apps/{app_id}", auto_resolve=False,
         learn_more=f"{_DOCS}/leap/core/APP-LIFECYCLE.md", aliases=("app.update_reverted",)),
    Spec("app.scan_blocked", "open", "security", "critical", "{app_id} failed its security scan",
         "The last scan of {app_id} found a problem. Remove it or wait for a fixed version.",
         dedupe="app:{app_id}:scan", link="/apps/{app_id}", fix=_fix("app.remove", "app_id")),
    Spec("app.scan_stale", "open", "security", "warning", "{app_id} has not been scanned recently",
         "{reason}", dedupe="app:{app_id}:scan_stale", link="/apps/{app_id}",
         fix=lambda _d: {"type": "catalog.refresh", "params": {}}),
    Spec("app.scan_ok", "resolve", "security", resolves=("app:{app_id}:scan", "app:{app_id}:scan_stale")),
    # ---- Market 3.0 task 8: the daily and weekly re-check (appstore/recheck.py). Nothing here stops an app. ----
    # app.needs_attention (cause=attention) is the shared spec above, in the apps section.
    Spec("app.attention_cleared", "resolve", "security", resolves=("app:{app_id}:attention",)),
    Spec("app.malware_found", "open", "security", "critical", "Malware found in {app_id}",
         "{reason}. Approving the request below stops {app_id}; until you do, it keeps running.",
         dedupe="app:{app_id}:malware", link="/apps/{app_id}", fix=_fix("app.stop", "app_id"), auto_resolve=False),
    Spec("app.update_available", "open", "apps", "notice", "{app_id} {version} is available",
         "You have {installed}; the {channel} track offers {version}. Updating is your decision.",
         dedupe="app:{app_id}:update", link="/apps/{app_id}", learn_more=f"{_DOCS}/leap/core/APP-LIFECYCLE.md"),
    Spec("app.update_applied", "resolve", "apps", resolves=("app:{app_id}:update",)),
    # ---- bridges (#610: core/onemind_core/bridges.py) ------------------------------------
    Spec("bridge.paused", "open", "apps", "warning", "{app_id} was paused",
         "It sent {rejects} events OneMind refused within {window_min} minutes (last: {reason}). Nothing more "
         "is taken from it until you resume it.", dedupe="bridge:{app_id}:paused", link="/apps/{app_id}",
         learn_more="https://github.com/onemindos/ONEMINDOS/blob/release/next/sdk/contracts/connectors.md#the-intake-post-v1bridgesidevents-610"),
    Spec("bridge.resumed", "resolve", "apps", resolves=("bridge:{app_id}:paused",)),
    # ---- OS updates ----------------------------------------------------------------------
    Spec("update.available", "open", "updates", "notice", "Update {version} available for {hostname}",
         "", dedupe="os:{node_id}:available", link="/updates",
         fix=_fix("os.update.apply", "node_id", "version"), learn_more=f"{_DOCS}/leap/core/UPDATES.md"),
    Spec("update.applied", "notify", "updates", "info", "{hostname} updated to {version}", "",
         link="/updates", resolves=("os:{node_id}:available", "os:{node_id}:rollback")),
    Spec("update.rolled_back", "open", "updates", "warning", "Update on {hostname} was rolled back",
         "{reason}", dedupe="os:{node_id}:rollback", link="/updates", auto_resolve=False, learn_more=f"{_DOCS}/leap/core/UPDATES.md"),
    # ---- backups -------------------------------------------------------------------------
    Spec("backup.destination.reminder", "inbox", "backups", "info", "Choose a backup destination",
         "You skipped backup setup. Choose a destination in Backups to protect your files and settings.",
         link="/backups"),
    Spec("backup.failed", "open", "backups", "warning", "Backup to {target} failed", "{reason}",
         dedupe="backup:{target}", link="/backups", fix=lambda _d: {"type": "backup.run", "params": {"scope": "box"}},
         notify_resolve=True, aliases=("backup.run.failed",)),
    Spec("backup.succeeded", "resolve", "backups", resolves=("backup:{target}",),
         aliases=("backup.run.succeeded",)),
    Spec("backup.verify_failed", "open", "backups", "warning", "Test restore of {unit} failed", "{reason}",
         dedupe="verify:{unit}", link="/backups", learn_more=f"{_DOCS}/leap/core/BACKUPS.md",
         aliases=("backup.verify.failed",)),
    Spec("backup.verified", "notify", "backups", "info", "Test restore of {unit} passed", "",
         link="/backups", resolves=("verify:{unit}",), aliases=("backup.verify.succeeded",)),
    Spec("backup.maintenance_failed", "open", "backups", "critical", "{operation} failed for {target}",
         "Open Backups and review the verification result.", dedupe="backup:verify:{target_id}:{kind}:{unit}",
         link="/backups", learn_more=f"{_DOCS}/leap/core/BACKUPS.md", auto_resolve=False),
    Spec("backup.maintenance_passed", "resolve", "backups", resolves=("backup:verify:{target_id}:{kind}:{unit}",)),
    # ---- browser downloads (#693; files/downloads.py) ---------------------------------------
    # A held file is an owner's alert; it clears when the file is released to Files (by a clean
    # rescan or an owner's approval of the fix) or discarded. Nothing in quarantine is ever opened.
    Spec("files.download.quarantined", "open", "security", "warning", "Download held: {display_name}",
         "{reason} The file stays in quarantine, unopened, until an owner approves moving it to Files "
         "or discards it.", dedupe="download:{download_id}", link=_DOWNLOAD,
         fix=_fix("files.download.release", "download_id", "verdict")),
    # The person who downloaded it is told as well, in plain words. An owner who already got the alert is not told twice.
    Spec("files.download.held", "inbox", "storage", "warning", "{message}", "", audience=PERSON, link=_DOWNLOAD,
         unless_alerted="download:{download_id}"),
    Spec("files.download.waiting", "inbox", "storage", "info", "{message}", "", audience=PERSON, link=_DOWNLOAD),
    Spec("files.download.delivered", "inbox", "storage", "info", "Downloaded: {display_name}",
         "{message}", audience=PERSON, link=_DOWNLOAD,  # where it was saved, and "Not checked for viruses." when nobody did
         resolves=("download:{download_id}",)),
    # A file from the box's screen that nothing proves to be one person's: no name, and nobody gets it (WO-98).
    Spec("files.download.ownerless", "inbox", "storage", "info", "A download on the box's screen is waiting.",
         "The box could not tell whose it is."),
    Spec("files.download.discarded", "resolve", "security", resolves=("download:{download_id}",)),
    # ---- the notifier itself -------------------------------------------------------------
    # ---- recovery contacts (gateway permissions design 25d, D-028): ids only in the event --------------
    Spec("recovery.contact.invited", "notify", "security", "info", "A recovery contact was invited",
         "Someone was invited to help you get back into your account. If this was not you, remove the invite "
         "in Settings, Account and change your password."),
    Spec("recovery.contact.accepted", "notify", "security", "info", "A recovery contact accepted",
         "They can help you get back in from {usable_at}. If you do not know about this, remove them in "
         "Settings, Account."),
    Spec("recovery.contact.removed", "notify", "security", "info", "A recovery contact was removed", ""),
    Spec("recovery.contact.resigned", "notify", "security", "info", "A recovery contact stepped down",
         "Add another one in Settings, Account so you still have a way back in."),
    # ---- contact-assisted and remote recovery (25e): every owner hears of every step --------------------
    Spec("recovery.request.started", "notify", "security", "warning", "Someone started recovering an account",
         "A {path} recovery started. If this is not you or someone you know, cancel it now in Settings, Account."),
    Spec("recovery.request.vouched", "notify", "security", "warning", "A recovery contact confirmed a recovery",
         "It can finish after {not_before}. If this is not you, cancel it in Settings, Account."),
    Spec("recovery.request.reminder", "notify", "security", "warning", "A recovery is still running",
         "It can finish after {not_before}. If this is not you, cancel it in Settings, Account."),
    Spec("recovery.request.completed", "notify", "security", "warning", "A recovery finished",
         "A new passkey or password was set for the account. If this was not you, remove that passkey and "
         "contact your other owners."),
    Spec("recovery.request.cancelled", "notify", "security", "info", "A recovery was cancelled", ""),
    Spec("recovery.request.expired", "inbox", "security", "info", "A recovery request lapsed", ""),
    Spec("recovery.request.failed", "notify", "security", "warning", "A recovery was stopped after wrong answers", ""),
    # ---- legacy contacts and claims (25f): every owner and adult hears of a claim -------------------------
    Spec("legacy.contact.invited", "notify", "security", "info", "A legacy contact was invited",
         "Someone was invited to receive a copy of your files after your death. If this was not you, remove the "
         "invite in Settings, Account."),
    Spec("legacy.contact.accepted", "notify", "security", "info", "A legacy contact accepted", ""),
    Spec("legacy.contact.removed", "notify", "security", "info", "A legacy contact was removed", ""),
    Spec("legacy.contact.resigned", "notify", "security", "info", "A legacy contact stepped down", ""),
    Spec("legacy.claim.started", "notify", "security", "critical", "Someone asked for legacy access",
         "A legacy contact asked for a copy of an owner's files, saying the owner has died. It can be granted "
         "after {ends_at}. If the owner is alive, any sign-in, key or personal-token use by them cancels it; an owner can "
         "also cancel it in Settings, Account.", audience=OWNERS_AND_ADULTS),
    Spec("legacy.claim.reminder", "notify", "security", "critical", "A legacy access request is still open",
         "It can be granted after {ends_at}. If the owner is alive, they only need to sign in.",
         audience=OWNERS_AND_ADULTS),
    Spec("legacy.claim.confirmed", "notify", "security", "warning", "A second person confirmed a legacy request",
         "", audience=OWNERS_AND_ADULTS),
    Spec("legacy.claim.awaiting_second", "notify", "security", "warning", "A legacy request waits for a second person",
         "Another legacy contact or an adult of the household must confirm it.", audience=OWNERS_AND_ADULTS),
    Spec("legacy.claim.no_second_person", "notify", "security", "warning", "A legacy request has no second person left",
         "Nobody else could confirm it any more (they were disabled or removed), so it goes on without one.",
         audience=OWNERS_AND_ADULTS),
    Spec("legacy.claim.granted", "notify", "security", "critical", "Legacy access was granted",
         "The legacy contact can download a read-only copy of the owner's files until {access_until}. Nothing "
         "was deleted.", audience=OWNERS_AND_ADULTS),
    Spec("legacy.claim.cancelled", "notify", "security", "info", "A legacy request was cancelled", "",
         audience=OWNERS_AND_ADULTS),
    Spec("notify.channel_failing", "open", "security", "warning", "Notification channel {label} is failing",
         "{reason}", dedupe="channel:{channel_id}", link="/settings/notifications", learn_more=f"{_DOCS}/leap/core/NOTIFICATIONS.md"),
    Spec("notify.channel_ok", "resolve", "security", resolves=("channel:{channel_id}",)),
    # ---- the message bus (#620, fabricwatch.py): who tried to connect ----------------------
    Spec("fabric.unknown_key", "open", "security", "warning", "An unknown device tried to join the message bus",
         "A key this box never issued ({key_short}) was refused. Nothing was let in.",
         dedupe="fabric:unknown:{key}", auto_resolve=False, link="/settings/about",
         learn_more=f"{_DOCS}/learning/nats-fabric.md"),
    Spec("fabric.revoked_retry", "open", "security", "warning", "{who} was removed but keeps trying to connect",
         "A key that was removed ({key_short}) is still being refused at the message bus.",
         dedupe="fabric:revoked:{key}", auto_resolve=False, link="/settings/about",
         learn_more=f"{_DOCS}/learning/nats-fabric.md"),
    Spec("fabric.key_refused", "open", "security", "warning", "A device was refused while using {who}'s key",
         "A sign-in claiming the key {key_short} was refused. The key is real, so someone may be trying to pose as it.",
         dedupe="fabric:refused:{key}", auto_resolve=False, link="/settings/about",
         learn_more=f"{_DOCS}/learning/nats-fabric.md"),
    Spec("fabric.flapping", "open", "security", "warning", "{who} keeps disconnecting",
         "It connected {connects} times in {window_s} seconds.", dedupe="fabric:flap:{key}", link="/settings/about",
         learn_more=f"{_DOCS}/learning/nats-fabric.md"),
    Spec("fabric.flap_cleared", "resolve", "security", resolves=("fabric:flap:{key}",)),
]

CATALOGUE: dict[str, Spec] = {}
for _s in _SPECS:
    for _name in (_s.type, *_s.aliases):
        CATALOGUE[_name] = _s

# Types whose alerts reach only the in-app inbox (a failing channel must not hide behind itself).
INAPP_ONLY_ALERTS = {"notify.channel_failing"}

# Types a node may raise through its NATS outbox (§12.9: the gateway validates them). Only
# conditions of the node itself, whose alert keys carry the node id taken from the subject, plus
# backup results from the node's backup agent. Never approvals, actions, app health, scans or the
# notifier's own alerts: a node (or anything able to publish on its subject) must not be able to
# resolve a security alert, forge an approval prompt or address a notification to a person.
NODE_SOURCED = frozenset({
    "disk.low", "disk.ok", "memory.high", "memory.ok", "temperature.high", "temperature.ok",
    "cpu.high", "cpu.ok", "update.available", "update.applied", "update.rolled_back",
    "backup.failed", "backup.succeeded", "backup.verify_failed", "backup.verified",
})
# Fields a node never sets: they pick recipients or link the item to an action.
NODE_RESERVED_FIELDS = frozenset({"person_id", "requested_by", "requested_by_kind", "action_id", "channel_id"})


def lookup(event_type: str) -> Spec | None:
    return CATALOGUE.get(event_type)


def from_audit(record: dict, get_action: Callable[[str], object | None]) -> tuple[str, dict] | None:
    """Map one action-ledger audit line to (catalogue type, data), or None.

    The ledger writes audit lines directly (not through publish_event), so the notifier reads
    them; lines written by publish_event carry `data.event_id` and arrive as events instead.
    """
    data = record.get("data") or {}
    if "event_id" in data:
        return None
    event = record.get("event")
    if event == "automation.rule.enabled" and data.get("rule_id"):
        return event, {"rule_id": data["rule_id"]}
    action_id = record.get("action_id")
    if not action_id or not isinstance(event, str) or not event.startswith("action."):
        return None
    a = get_action(action_id)
    if a is None:
        return None
    params = getattr(a, "params", {}) or {}
    facts = {
        "action_id": action_id,
        "action_type": getattr(a, "type", None),
        "app_id": params.get("app_id"),
        "action_label": describe_action(getattr(a, "type", None), params, getattr(a, "plan", None)),
        "requested_by_label": requester_label(getattr(a, "requested_by", None)),
        "requested_by": (getattr(a, "requested_by", {}) or {}).get("id"),
        "requested_by_kind": (getattr(a, "requested_by", {}) or {}).get("kind"),
        "expires_at": data.get("expires_at") or _iso(getattr(a, "expires_at", None)),
        "message": str(data.get("message") or "")[:500],
    }
    mapped = {
        "action.awaiting_approval": "approval.requested",
        "action.approved": "approval.closed",
        "action.denied": "approval.closed",
        "action.expired": "approval.closed",
        "action.cancelled": "approval.closed",
        "action.succeeded": "action.succeeded",
        "action.failed": "action.failed",
        "action.outcome_unknown": "action.outcome_unknown",
    }.get(event)
    return (mapped, facts) if mapped else None


_APP_VERBS = {"app.install": "install", "app.remove": "remove", "app.update": "update", "app.start": "start",
              "app.stop": "stop", "app.restart": "restart", "app.configure": "change the settings of",
              "app.delete_data": "delete the data of"}
_PLAIN = {
    "system.restart": "restart the box", "system.shutdown": "shut the box down",
    "system.factory_reset": "erase this box and start over", "os.rollback": "go back to the previous system version",
    "os.update.install": "install the system update", "instance.rename": "rename the box",
    "storage.eject": "eject a storage disk", "service.restart": "restart a service",
    "node.join": "add a machine to this box", "backup.run": "run a backup", "backup.kit.issue": "make a recovery kit",
    "system.set_keymap": "change the keyboard layout", "mesh.reach.set": "change how the box is reached from away",
}


def _sentence(label: str) -> str:
    """Start in lower case ("Needs your approval: install Grafana") unless the first word is an acronym."""
    return label[:1].lower() + label[1:] if label[1:2].islower() else label


def describe_action(action_type: str | None, params: dict | None, plan: dict | None = None) -> str:
    """What an action does, in words for the owner. The plan's own summary wins; never None or an internal id."""
    summary = plan.get("summary") if isinstance(plan, dict) else None
    if isinstance(summary, str) and summary.strip():
        return _sentence(summary.strip()[:200].rstrip(". "))
    params = params if isinstance(params, dict) else {}
    kind = action_type or ""
    if kind in _APP_VERBS:
        app = params.get("app_id")
        return f"{_APP_VERBS[kind]} {app}" if isinstance(app, str) and app else f"{_APP_VERBS[kind]} an app"
    if kind == "system.set_timezone":
        zone = next((params[k] for k in ("zone", "time_zone", "timezone") if isinstance(params.get(k), str) and params[k]), None)
        return f"set the box time zone to {zone}" if zone else "set the box time zone"
    if kind in _PLAIN:
        return _PLAIN[kind]
    return " ".join(kind.replace("_", " ").replace(".", " ").split()) or "a change"


def requester_label(requested_by: dict | None) -> str:
    """Who asked, for a notification. A person's account id is internal, so a person is not named."""
    who = requested_by if isinstance(requested_by, dict) else {}
    ident = who.get("id")
    if who.get("kind", "person") == "person" or not isinstance(ident, str) or not ident:
        return "A household member"
    return ident


def topic_for(spec: Spec, data: dict) -> str:
    if spec.type.startswith("action."):
        return _topic_for_action(data.get("action_type"))
    if spec.type == "app.needs_attention" and data.get("cause") == "attention":
        return "security"  # the re-check's findings (CVE, malware) belong with the other scan alerts
    return spec.topic


def _iso(dt) -> str | None:
    return None if dt is None else dt.isoformat().replace("+00:00", "Z")


if __name__ == "__main__":
    # Run standalone from make lint. This needs only the standard library on the CI runner.
    from urllib.parse import urlsplit

    missing = []
    for alert in _SPECS:
        if alert.kind != "open" or callable(alert.fix):
            continue
        help_url = urlsplit(alert.learn_more or "")
        local_page = not help_url.netloc and (alert.learn_more or "").startswith("/")
        if not local_page and not (help_url.scheme in {"https", "http"} and help_url.hostname):
            missing.append(alert.type)
    if missing:
        raise SystemExit("Alerts without a fix action or help link: " + ", ".join(missing))
