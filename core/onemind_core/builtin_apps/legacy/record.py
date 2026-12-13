# SPDX-License-Identifier: Apache-2.0
"""Privacy for saved model chats in the shared record store."""

CHAT_TAG = "legacy-chat"
PRIVATE = True


def author_only(record) -> bool:
    return CHAT_TAG in record.tags
