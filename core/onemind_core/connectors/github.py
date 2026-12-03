# SPDX-License-Identifier: Apache-2.0
"""Read issues from a single owner-selected GitHub repository."""

import re
from collections.abc import Iterator
from time import monotonic
from urllib.parse import parse_qs, urlsplit

import httpx

from ..errors import ApiError
from .import_tasks import SourceTask, TaskSnapshot
from .provider_http import decode, provider_client, read, require_ok, unavailable

BASE = "https://api.github.com"
REPO = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_.-]{1,100}")
MAX_PAGES = 40
MAX_SNAPSHOT_BYTES = 16 * 1024 * 1024


def _next(response: httpx.Response, page: int, endpoint: str) -> bool:
    link = response.links.get("next")
    if link is None:
        return False
    try:
        url = urlsplit(link["url"])
        next_page = parse_qs(url.query).get("page")
        valid_path = url.path == response.request.url.path or re.fullmatch(r"/repositories/[0-9]+" + endpoint, url.path)
        if url.scheme == "https" and url.netloc == "api.github.com" and valid_path and next_page == [str(page + 1)]:
            return True
    except (KeyError, ValueError):
        pass
    raise unavailable("GitHub returned invalid pagination")


def _task(row: dict, project: str) -> SourceTask:
    source_id, title, body, state = row.get("id"), row.get("title"), row.get("body"), row.get("state")
    labels = row.get("labels", [])
    if (type(source_id) is not int or source_id <= 0 or not isinstance(title, str) or not title.strip()
            or (body is not None and not isinstance(body, str)) or state not in ("open", "closed")
            or not isinstance(labels, list)):
        raise unavailable("GitHub returned an invalid issue")
    names = tuple(dict.fromkeys(
        label["name"].strip()[:64] for label in labels
        if isinstance(label, dict) and isinstance(label.get("name"), str) and label["name"].strip()
    ))[:32]
    return SourceTask(str(source_id), project, title.strip()[:160], body=(body or "")[:10000],
                      labels=names, status="done" if state == "closed" else "todo")


class GithubProvider:
    id = "github"
    name = "GitHub"

    def __init__(self, client: httpx.Client | None = None):
        self.client = client

    def snapshot(self, key: str, source: str | None) -> TaskSnapshot:
        return self._snapshot(key, source, comments=False)

    def archive(self, key: str, source: str) -> dict:
        return self._snapshot(key, source, comments=True).raw

    def _snapshot(self, key: str, source: str | None, *, comments: bool) -> TaskSnapshot:
        if not source or not REPO.fullmatch(source) or source.split("/")[1] in {".", ".."}:
            raise ApiError(422, "conflict", "Choose a GitHub repository in owner/repo form", reason="invalid_source")
        project = source.casefold()
        headers = {"Authorization": f"Bearer {key}", "Accept": "application/vnd.github+json",
                   "X-GitHub-Api-Version": "2022-11-28"}
        rows: dict[str, dict] = {}
        tasks: dict[str, SourceTask] = {}
        deadline = monotonic() + 60
        with provider_client(self.client) as client:
            base = f"{BASE}/repos/{project}"
            for row in self._rows(client, base, "/issues", headers, deadline, {"state": "all"}):
                if "pull_request" in row:
                    continue
                task = _task(row, project)
                tasks[task.id] = task
                rows[task.id] = row
            raw = {"issues": list(rows.values())}
            if comments:
                numbers = {row.get("number") for row in rows.values() if type(row.get("number")) is int}
                if len(numbers) != len(rows) or any(number <= 0 for number in numbers):
                    raise unavailable("GitHub returned an issue without a valid number")
                prefix = base + "/issues/"
                by_id: dict[int, dict] = {}
                for row in self._rows(client, base, "/issues/comments", headers, deadline, {}):
                    ident, link = row.get("id"), row.get("issue_url")
                    if (type(ident) is not int or ident <= 0 or not isinstance(link, str)
                            or not link.casefold().startswith(prefix) or not re.fullmatch(r"[1-9][0-9]{0,17}", link[len(prefix):])):
                        raise unavailable("GitHub returned an invalid issue comment")
                    if int(link[len(prefix):]) in numbers:
                        by_id[ident] = row
                raw["comments"] = list(by_id.values())
        return TaskSnapshot({project: source}, list(tasks.values()), raw)

    @staticmethod
    def _rows(client: httpx.Client, base: str, endpoint: str, headers: dict, deadline: float,
              params: dict) -> Iterator[dict]:
        bytes_read = 0
        for page in range(1, MAX_PAGES + 1):
            response, payload = read(client, base + endpoint, params=params | {"per_page": 100, "page": page},
                                     headers=headers, deadline=deadline)
            require_ok(response)
            bytes_read += len(payload)
            if bytes_read > MAX_SNAPSHOT_BYTES:
                raise unavailable("GitHub issue export exceeds its snapshot size limit")
            rows = decode(payload)
            if not isinstance(rows, list) or len(rows) > 100 or any(not isinstance(row, dict) for row in rows):
                raise unavailable("GitHub returned an invalid issue list")
            yield from rows
            if not _next(response, page, endpoint):
                return
        raise unavailable("GitHub issue export exceeds its page limit")
