# SPDX-License-Identifier: Apache-2.0
"""Report a problem: the owner's one-line reports from the dashboard, kept in an owner-only inbox on the hub.

redact.py   the rules every captured part passes through (no secrets or tokens in a report)
logring.py  the gateway's own recent log lines and errors, bounded, redacted as they are captured
store.py    the inbox on /data: one JSON file per report, bounded in count and bytes

Nothing here sends anything anywhere: a report stays on the hub until the owner reads it."""
