# SPDX-License-Identifier: Apache-2.0
"""Inbox records are mail received from an account, with author-only access."""

PRIVATE = True
READ_ONLY = True
EVENTS = ("created", "updated", "account_updated", "sent")
