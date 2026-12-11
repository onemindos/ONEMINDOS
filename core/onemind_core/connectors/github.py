# SPDX-License-Identifier: Apache-2.0
"""Read issues from a single owner-selected GitHub repository."""

import re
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


def _next(response: httpx.Response, page: int) -> bool:
    link = response.links.get("next")
    if link is None:
        return False
    try:
        url = urlsplit(link["url"])
        next_page = parse_qs(url.query).get("page")
        valid_path = url.path == response.request.url.path or re.fullmatch(r"/repositories/[0-9]+/issues", url.path)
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
        if not source or not REPO.fullmatch(source) or source.split("/")[1] in {".", ".."}:
            raise ApiError(422, "conflict", "Choose a GitHub repository in owner/repo form", reason="invalid_source")
        project = source.casefold()
        url = f"{BASE}/repos/{project}/issues"
        headers = {"Authorization": f"Bearer {key}", "Accept": "application/vnd.github+json",
                   "X-GitHub-Api-Version": "2022-11-28"}
        rows: dict[str, dict] = {}
        tasks: dict[str, SourceTask] = {}
        bytes_read = 0
        deadline = monotonic() + 60
        with provider_client(self.client) as client:
            for page in range(1, MAX_PAGES + 1):
                response, payload = read(client, url, params={"state": "all", "per_page": 100, "page": page},
                                         headers=headers, deadline=deadline)
                require_ok(response)
                bytes_read += len(payload)
                if bytes_read > MAX_SNAPSHOT_BYTES:
                    raise unavailable("GitHub issue export exceeds its snapshot size limit")
                items = decode(payload)
                if not isinstance(items, list) or len(items) > 100:
                    raise unavailable("GitHub returned an invalid issue list")
                for row in items:
                    if not isinstance(row, dict):
                        raise unavailable("GitHub returned an invalid issue")
                    if "pull_request" in row:
                        continue
                    task = _task(row, project)
                    tasks[task.id] = task
                    rows[task.id] = row
                if not _next(response, page):
                    break
            else:
                raise unavailable("GitHub issue export exceeds its page limit")
        return TaskSnapshot({project: source}, list(tasks.values()), {"issues": list(rows.values())})
