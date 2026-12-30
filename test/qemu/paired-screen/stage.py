# SPDX-License-Identifier: Apache-2.0
"""Stage pinned public disk inputs. Never launches a guest or browser."""
import hashlib
import json
import lzma
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from check_member import stage as extract_member
from runtime import executable, firmware

REPO = "onemindos/ONEMINDOS"
BRANCH = "test/joined-debian-1"
API = f"https://api.github.com/repos/{REPO}/actions"
GIB = 1 << 30
CHUNK = 1 << 20
MODES = {"admit", "acquire", "prepare"}
BOARD = {
    "x86_64-efi": ("x86_64", "ubuntu-24.04", "OVMF/OVMF_CODE_4M.fd", "OVMF/OVMF_VARS_4M.fd"),
    "arm64-efi": ("aarch64", "ubuntu-24.04-arm", "AAVMF/AAVMF_CODE.fd", "AAVMF/AAVMF_VARS.fd"),
}


def require(condition):
    if not condition:
        raise ValueError


def matches(record, expected):
    require(all(record[key] == value for key, value in expected.items()))


def verify(pins, board, run, job, artifact):
    expected = pins["boards"][board]
    source = {
        "head_branch": BRANCH,
        "head_sha": pins["revision"],
    }
    matches(run, {
        **source, "id": pins["run_id"], "path": pins["workflow_path"], "workflow_id": pins["workflow_id"],
        "run_attempt": pins["attempt"], "event": "workflow_dispatch", "status": "completed",
        "conclusion": "success",
    })
    for key in ("repository", "head_repository"):
        matches(run[key], {"id": pins["repository_id"]})
    matches(job, {
        "id": expected["job"], "name": f"image ({board}, {BOARD[board][1]})",
        "run_id": pins["run_id"], "run_attempt": pins["attempt"], "head_sha": pins["revision"],
        "status": "completed", "conclusion": "success",
    })
    matches(artifact, {
        "id": expected["artifact"], "name": expected["name"], "expired": False,
        "digest": "sha256:" + expected["archive_sha256"], "size_in_bytes": expected["archive_bytes"],
    })
    require(artifact["expired"] is False)
    matches(artifact["workflow_run"], {
        **source, "id": pins["run_id"], "repository_id": pins["repository_id"],
        "head_repository_id": pins["repository_id"],
    })


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def api_request(path, token):
    return Request(f"{API}/{path}", headers={
        "Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    })


def blob_request(url):
    target = urlsplit(url)
    require(target.scheme == "https" and not target.fragment and bool(
        re.fullmatch(r"[a-z0-9]+\.blob\.core\.windows\.net", target.netloc)))
    return Request(url)


def api_json(opener, path, token):
    with opener.open(api_request(path, token), timeout=30) as source:
        require(source.status == 200)
        raw = source.read(CHUNK + 1)
        require(len(raw) <= CHUNK)
        return json.loads(raw)


def copy_exact(source, dest, size, digest):
    sha = hashlib.sha256()
    with dest.open("xb") as output:
        while size:
            block = source.read(min(size, CHUNK))
            require(bool(block))
            size -= len(block)
            sha.update(block)
            output.write(block)
        require(not source.read(1) and sha.hexdigest() == digest)


def acquire(pins, board, directory):
    opener = build_opener(ProxyHandler({}), NoRedirect())
    token = os.environ["GH_TOKEN"]
    wanted = pins["boards"][board]
    artifact_path = f"artifacts/{wanted['artifact']}"
    run = api_json(opener, f"runs/{pins['run_id']}/attempts/{pins['attempt']}", token)
    job = api_json(opener, f"jobs/{wanted['job']}", token)
    artifact = api_json(opener, artifact_path, token)
    verify(pins, board, run, job, artifact)
    try:
        with opener.open(api_request(f"{artifact_path}/zip", token), timeout=30):
            raise ValueError
    except HTTPError as redirect:
        with redirect:
            require(redirect.code == 302)
            request = blob_request(redirect.headers["Location"])
    with opener.open(request, timeout=30) as source:
        require(source.status == 200 and int(source.headers["Content-Length"]) == wanted["archive_bytes"])
        copy_exact(source, directory / "artifact.zip", wanted["archive_bytes"], wanted["archive_sha256"])


def raw_image(member, target, size, digest):
    decoder = lzma.LZMADecompressor(format=lzma.FORMAT_XZ, memlimit=128 << 20)
    sha = hashlib.sha256()
    with member.open("rb") as source, target.open("xb") as output:
        while not decoder.eof:
            data = source.read(CHUNK) if decoder.needs_input else b""
            require(not decoder.needs_input or bool(data))
            chunk = decoder.decompress(data, max_length=min(CHUNK, size + 1))
            require(len(chunk) <= size)
            size -= len(chunk)
            sha.update(chunk)
            output.write(chunk)
        require(size == 0 and not decoder.unused_data and not source.read(1) and sha.hexdigest() == digest)
    target.chmod(0o400)


def admit(board, directory, expected, mark=lambda _: None):
    mark("native-platform")
    require(sys.platform == "linux" and os.uname().machine == BOARD[board][0])
    mark("cpu-headroom")
    cpus = len(os.sched_getaffinity(0))
    require(cpus >= 2 and os.getloadavg()[0] < cpus)
    mark("disk-headroom")
    require(shutil.disk_usage(directory).free >= expected["archive_bytes"] + expected["member_bytes"]
            + 2 * expected["raw_bytes"] + 7 * GIB)


def prepare(board, directory, expected, prefix):
    archive, member, raw = (directory / name for name in ("artifact.zip", "disk.xz", "base.raw"))
    extract_member(archive, member, expected)
    raw_image(member, raw, expected["raw_bytes"], expected["raw_sha256"])
    code, variables = firmware(prefix, board)
    for src, name, mode in ((code, "code.fd", 0o400), (variables, "vars.fd", 0o600)):
        dest = directory / name
        with src.open("rb") as inp, dest.open("xb") as out:
            shutil.copyfileobj(inp, out)
        dest.chmod(mode)
    overlay = directory / "guest.qcow2"
    require(not os.path.lexists(overlay))
    subprocess.run(
        executable(prefix, board, "qemu-img") + ["create", "-q", "-f", "qcow2", "-F", "raw", "-b", str(raw), str(overlay)],
        env={"PATH": "/usr/bin:/bin"}, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL, check=True, timeout=30,
    )


def main():
    action, board, path = sys.argv[1:]
    require(action in MODES and board in BOARD)
    directory = Path(path)
    info = directory.lstat()
    require(directory.is_absolute() and directory == directory.resolve() and stat.S_ISDIR(info.st_mode)
            and info.st_uid == os.getuid() and stat.S_IMODE(info.st_mode) == 0o700)
    pins = json.loads(Path(__file__).with_name("assembled-images.json").read_text())
    expected = pins["boards"][board]
    if action in ("admit", "acquire"):
        admit(board, directory, expected)
        require(not any(directory.iterdir()))
    if action == "acquire":
        require((directory.parent / "admitted").read_text() == board + "\n")
        acquire(pins, board, directory)
    elif action == "prepare":
        require(sorted(path.name for path in directory.iterdir()) == ["artifact.zip"])
        prepare(board, directory, expected, directory.parent / "runtime")
    if action == "admit":
        return
    print({"admit": "runner-admitted", "acquire": "archive-verified",
           "prepare": "boot-inputs-staged"}[action])


if __name__ == "__main__":
    os.umask(0o077)
    try:
        main()
    except Exception:
        sys.exit("stage-rejected")
