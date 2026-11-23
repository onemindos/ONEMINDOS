# SPDX-License-Identifier: Apache-2.0
"""Accounts and connections (#775): a person's own API keys for outside services.

A key comes in sealed to the box's key (the same sealed input as app secrets, with the context
`onemind/connections/<provider>`), is stored AES-256-GCM encrypted with the secret-store key and is
never shown back. Each record belongs to one person; agents can neither list nor connect.

Modules: providers (the services a key can be checked against), store (the table), service (the
logic; wired by routers/connections.py).
"""
