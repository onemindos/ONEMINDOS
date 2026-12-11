# SPDX-License-Identifier: Apache-2.0
"""OAuth device grant and read-only export of explicitly app-authorized Drive files."""

import json
import re
from dataclasses import dataclass, field
from hashlib import sha256
from time import monotonic

import httpx

from ..errors import ApiError
from ..files.paths import PathRefused, validate_name
from .provider_http import decode, provider_client, read, require_ok, unavailable

AUTH = "https://oauth2.googleapis.com"
DRIVE = "https://www.googleapis.com/drive/v3/files"
SCOPE = "https://www.googleapis.com/auth/drive.file"
VERIFY_URL = "https://www.google.com/device"
GOOGLE = "application/vnd.google-apps."
DOC = GOOGLE + "document"
EXPORTS = {
    DOC: ("text/markdown", ".md"),
    GOOGLE + "spreadsheet": ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", ".xlsx"),
    GOOGLE + "presentation": ("application/vnd.openxmlformats-officedocument.presentationml.presentation", ".pptx"),
}
MAX_PAGES = 5
MAX_FILE_BYTES = 10 * 1024 * 1024
MAX_TOTAL_BYTES = 64 * 1024 * 1024


@dataclass(frozen=True)
class DeviceGrant:
    device_code: str = field(repr=False)
    user_code: str
    verification_url: str
    expires_in: int
    interval: int


@dataclass(frozen=True)
class DriveTokens:
    access_token: str = field(repr=False)
    refresh_token: str = field(repr=False)


@dataclass
class DriveSnapshot:
    files: dict[str, bytes]
    notes: dict[str, tuple[str, str]]
    copied: int
    skipped: int


def _filename(file_id: str, name: str, extension: str) -> str:
    try:
        validate_name(name)
    except PathRefused:
        name = "file"
    # Keep provider filenames recognizable while avoiding duplicates and reserved manifest names.
    digest = sha256(file_id.encode()).hexdigest()[:24]
    stem = name[:40] if extension else name.rsplit(".", 1)[0][:40]
    suffix = extension
    if not extension and "." in name:
        suffix = "." + name.rsplit(".", 1)[1][:12]
    return f"{stem}-{digest}{suffix}"


class GoogleDriveProvider:
    id = "google-drive"
    name = "Google Drive"

    def __init__(self, client: httpx.Client | None = None):
        self.client = client

    def begin(self, client_id: str) -> DeviceGrant:
        response, payload = self._oauth("/device/code", {"client_id": client_id, "scope": SCOPE})
        require_ok(response)
        data = decode(payload)
        if isinstance(data, dict) and data.get("verification_url") == VERIFY_URL:
            device, code, expires, interval = (data.get(key) for key in ("device_code", "user_code", "expires_in", "interval"))
            if (isinstance(device, str) and 1 <= len(device) <= 1024 and isinstance(code, str)
                    and re.fullmatch(r"[A-Za-z0-9-]{1,24}", code) and type(expires) is int and 0 < expires <= 3600
                    and type(interval) is int and 0 < interval <= 60):
                return DeviceGrant(device, code, VERIFY_URL, expires, interval)
        raise unavailable("Google returned an invalid device authorization response")

    def poll(self, client_id: str, client_secret: str, device_code: str) -> DriveTokens | str:
        response, payload = self._oauth("/token", {
            "client_id": client_id, "client_secret": client_secret, "device_code": device_code,
            "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
        })
        data = decode(payload)
        if not response.is_success and isinstance(data, dict) and data.get("error") in (
            "authorization_pending", "slow_down", "access_denied", "expired_token",
        ):
            return data["error"]
        require_ok(response)
        return self._tokens(data)

    def refresh(self, client_id: str, client_secret: str, refresh_token: str) -> DriveTokens:
        response, payload = self._oauth("/token", {
            "client_id": client_id, "client_secret": client_secret,
            "refresh_token": refresh_token, "grant_type": "refresh_token",
        })
        require_ok(response)
        return self._tokens(decode(payload), refresh_token)

    def _oauth(self, path: str, fields: dict) -> tuple[httpx.Response, bytes]:
        with provider_client(self.client) as client:
            return read(client, AUTH + path, form=fields, limit=8192)

    @staticmethod
    def _tokens(data, previous: str = "") -> DriveTokens:
        if isinstance(data, dict):
            access, refresh = data.get("access_token"), data.get("refresh_token", previous)
            scope = data.get("scope", SCOPE if previous else "")
            if (isinstance(access, str) and 0 < len(access) <= 4096 and isinstance(refresh, str)
                    and 0 < len(refresh) <= 4096 and isinstance(scope, str) and SCOPE in scope.split()
                    and data.get("token_type") == "Bearer"):
                return DriveTokens(access, refresh)
        raise unavailable("Google did not grant the required Drive file access")

    def snapshot(self, access_token: str) -> DriveSnapshot:
        files, notes, index = {}, {}, {}
        headers = {"Authorization": f"Bearer {access_token}"}
        params = {"q": "trashed = false", "spaces": "drive", "pageSize": 100,
                  "fields": "nextPageToken,incompleteSearch,files(id,name,mimeType,size,capabilities(canDownload))"}
        seen: set[str] = set()
        remaining = MAX_TOTAL_BYTES
        deadline = monotonic() + 60
        with provider_client(self.client) as client:
            for _ in range(MAX_PAGES):
                response, payload = read(client, DRIVE, params=params, headers=headers, deadline=deadline)
                require_ok(response)
                page = decode(payload)
                if not isinstance(page, dict) or page.get("incompleteSearch") is True:
                    raise unavailable("Google Drive returned an incomplete or invalid file list")
                rows = page.get("files", [])
                if not isinstance(rows, list) or len(rows) > 100:
                    raise unavailable("Google Drive returned an invalid file list")
                for row in rows:
                    if not isinstance(row, dict):
                        raise unavailable("Google Drive returned an invalid file")
                    file_id, name, mime = (row.get(key) for key in ("id", "name", "mimeType"))
                    if (not isinstance(file_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,256}", file_id)
                            or not isinstance(name, str) or not isinstance(mime, str)):
                        raise unavailable("Google Drive returned an invalid file")
                    if file_id in index:
                        continue
                    bytes_limit = min(remaining, MAX_FILE_BYTES)
                    index[file_id] = meta = {"name": name, "mime_type": mime}
                    copied = self._copy(client, headers, row, file_id, name, mime, bytes_limit, deadline)
                    if isinstance(copied, str):
                        meta["skipped"] = copied
                        continue
                    filename, data = copied
                    files[filename] = data
                    meta["file"] = filename
                    remaining -= len(data)
                    if mime == DOC:
                        try:
                            notes[file_id] = (name, data.decode("utf-8"))
                        except UnicodeDecodeError:
                            pass
                token = page.get("nextPageToken")
                if token is None or token == "":
                    break
                if not isinstance(token, str) or len(token) > 2048 or token in seen:
                    raise unavailable("Google Drive returned invalid pagination")
                seen.add(token)
                params["pageToken"] = token
            else:
                raise unavailable("Google Drive export exceeds its page limit")
        copied = len(files)
        files["manifest.json"] = json.dumps({"scope": "drive.file", "files": index}, ensure_ascii=True).encode()
        return DriveSnapshot(files, notes, copied, len(index) - copied)

    @staticmethod
    def _copy(client: httpx.Client, headers: dict, row: dict, file_id: str, name: str, mime: str,
              limit: int, deadline: float) -> str | tuple[str, bytes]:
        if mime.startswith(GOOGLE) and mime not in EXPORTS:
            return "unsupported_file_type"
        capabilities = row.get("capabilities")
        if not isinstance(capabilities, dict) or capabilities.get("canDownload") is not True:
            return "download_not_permitted"
        size = row.get("size")
        if limit <= 0 or (isinstance(size, str) and size.isascii() and size.isdecimal()
                          and (len(size) > 12 or int(size) > limit)):
            return "size_limit"
        url = f"{DRIVE}/{file_id}"
        export = EXPORTS.get(mime)
        suffix = ""
        params = {"alt": "media"}
        if export:
            mime_type, suffix = export
            url += "/export"
            params = {"mimeType": mime_type}
        try:
            response, data = read(client, url, params=params, headers=headers, limit=limit, deadline=deadline)
        except ApiError as exc:
            if exc.reason == "provider_response_too_large":
                return "size_limit"
            raise
        require_ok(response)
        return _filename(file_id, name, suffix), data
