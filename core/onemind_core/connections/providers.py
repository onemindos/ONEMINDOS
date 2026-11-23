# SPDX-License-Identifier: Apache-2.0
"""Services a person can connect with an API key, and the one read-only request that checks a key.

The check is a plain authenticated GET that lists something harmless; it changes nothing at the
provider. 2xx means the key works (live), 401 or 403 means the provider refused it (needs sign-in).
Sources for each request: the providers' public API references.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class Provider:
    id: str
    name: str
    check_url: str
    headers: Callable[[str], dict[str, str]]


PROVIDERS: dict[str, Provider] = {p.id: p for p in (
    # https://platform.openai.com/docs/api-reference/models/list
    Provider("openai", "OpenAI", "https://api.openai.com/v1/models", lambda k: {"Authorization": f"Bearer {k}"}),
    # https://docs.anthropic.com/en/api/models-list
    Provider("anthropic", "Anthropic", "https://api.anthropic.com/v1/models",
             lambda k: {"x-api-key": k, "anthropic-version": "2023-06-01"}),
    # https://docs.github.com/en/rest/users/users#get-the-authenticated-user
    Provider("github", "GitHub", "https://api.github.com/user",
             lambda k: {"Authorization": f"Bearer {k}", "Accept": "application/vnd.github+json"}),
)}
