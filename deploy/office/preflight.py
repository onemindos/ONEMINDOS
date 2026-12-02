# SPDX-License-Identifier: Apache-2.0
"""Check the Collabora trial source pin and OneMind's five WOPI operations."""

import json
import os
import subprocess
from pathlib import Path

ref = "refs/tags/cp-26.04.5-3^{}"
commit = "8d4843f62d8ba2eaf726c29db078fe26944ec2fe"
for repository in ("https://gerrit.collaboraoffice.com/online",
                   "https://github.com/CollaboraOnline/online.mirror"):
    try:
        result = subprocess.check_output(
            ["git", "-c", "credential.helper=", "ls-remote", "--exit-code", repository, ref],
            text=True, timeout=30, env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise SystemExit(f"Could not check the public source ref at {repository}: {exc}") from None
    if result.strip() != f"{commit}\t{ref}":
        raise SystemExit(f"Collabora source ref changed at {repository}")
print(f"Collabora source ref verified: {commit}")

spec_path = Path(os.environ.get("OFFICE_OPENAPI_PATH", "sdk/openapi/onemind-v1.json"))
try:
    paths = json.loads(spec_path.read_text(encoding="utf-8"))["paths"]
except (OSError, ValueError, KeyError, TypeError) as exc:
    raise SystemExit(f"Could not read an OpenAPI paths object from {spec_path}: {exc}") from None
if not isinstance(paths, dict):
    raise SystemExit(f"Expected an OpenAPI paths object in {spec_path}")
file_route = "/v1/files/wopi/files/{file_id}"
required = {
    ("post", "/v1/files/wopi/tokens"): "files.wopi.tokens.create",
    ("get", file_route): "files.wopi.check_file_info",
    ("post", file_route): "files.wopi.lock",
    ("get", file_route + "/contents"): "files.wopi.get_file",
    ("post", file_route + "/contents"): "files.wopi.put_file",
}
for (method, path), operation in required.items():
    if paths.get(path, {}).get(method, {}).get("operationId") != operation:
        raise SystemExit(f"WOPI operation missing: {method.upper()} {path}")
print(f"WOPI contract verified: {len(required)} operations")
