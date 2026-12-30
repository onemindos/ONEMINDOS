# SPDX-License-Identifier: Apache-2.0
"""Stage one exact, reviewed rootfs artifact. Run only on the test runner."""
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess
import sys
import tarfile
from zipfile import BadZipFile, ZipFile

REPO = "onemindos/ONEMINDOS"
REPO_ID = 1453222341
RUN = 52697094581
REVISION = "fc7fb2c3e0f49275ed91ee397771554bf4e8213f"
BRANCH = "test/joined-debian-1"
WORKFLOW_ID = 415506587
WORKFLOW_PATH = ".github/workflows/image.yml"
JOBS = {"x86_64-efi": "build-once (rootfs)", "arm64-efi": "build-once (arm64 rootfs)"}
HEX = re.compile(r"[a-f0-9]{64}")
ARCHIVE_LIMIT = 6 << 30
ROOTFS_LIMIT = 12 << 30


def require(condition, message):
    if not condition:
        raise ValueError(message)


def parse_inputs(raw, board):
    payload = json.loads(raw)
    require(type(payload) is dict and set(payload) == {"attempt", *JOBS}, "Invalid proof manifest shape")
    require(type(payload["attempt"]) is int and payload["attempt"] > 0, "Invalid run attempt")
    for key in JOBS:
        entry = payload[key]
        require(type(entry) is dict and set(entry) == {"job", "artifact", "archive_sha256", "rootfs_sha256"},
                "Invalid board manifest shape")
        require(all(type(entry[k]) is int and entry[k] > 0 for k in ("job", "artifact")), "Invalid immutable ID")
        require(all(type(entry[k]) is str and HEX.fullmatch(entry[k]) for k in ("archive_sha256", "rootfs_sha256")),
                "Invalid digest")
    require(all(payload["x86_64-efi"][k] != payload["arm64-efi"][k] for k in
                ("job", "artifact", "archive_sha256", "rootfs_sha256")), "Board inputs must be independent")
    return payload["attempt"], payload[board]


def verify_metadata(run, job, artifact, board, attempt, expected):
    require(
        run["id"] == RUN and run["run_attempt"] == attempt and run["workflow_id"] == WORKFLOW_ID
        and run["path"] == WORKFLOW_PATH and run["event"] == "workflow_dispatch"
        and run["repository"]["id"] == REPO_ID and run["head_repository"]["id"] == REPO_ID
        and run["head_sha"] == REVISION and run["head_branch"] == BRANCH and run["status"] == "completed",
        "Source run identity mismatch",
    )
    require(
        job["id"] == expected["job"] and job["name"] == JOBS[board] and job["run_id"] == RUN
        and job["run_attempt"] == attempt and job["head_sha"] == REVISION
        and job["status"] == "completed" and job["conclusion"] == "success",
        "Source board producer did not succeed",
    )
    association = artifact["workflow_run"]
    require(
        artifact["id"] == expected["artifact"] and artifact["name"] == f"built-once-rootfs-{board}-{attempt}"
        and artifact["expired"] is False and artifact["digest"] == "sha256:" + expected["archive_sha256"]
        and association["id"] == RUN and association["repository_id"] == REPO_ID
        and association["head_repository_id"] == REPO_ID and association["head_branch"] == BRANCH
        and association["head_sha"] == REVISION,
        "Source artifact identity mismatch",
    )
    size = artifact["size_in_bytes"]
    require(type(size) is int and 0 < size <= ARCHIVE_LIMIT, "Invalid artifact size")
    return size


def copy_verified(source, dest, size, expected_sha):
    digest = hashlib.sha256()
    total = 0
    with dest.open("xb") as output:
        while chunk := source.read(1024 * 1024):
            total += len(chunk)
            require(total <= size, "Artifact exceeded its declared size")
            digest.update(chunk)
            output.write(chunk)
    require(total == size and digest.hexdigest() == expected_sha, "Artifact digest or size mismatch")


def unpack(archive, target, filename, expected_sha):
    with ZipFile(archive) as source:
        members = source.infolist()
        require(len(members) == 1 and members[0].filename == filename, "Unexpected artifact ZIP layout")
        member = members[0]
        kind = stat.S_IFMT(member.external_attr >> 16)
        require(not member.is_dir() and kind in (0, stat.S_IFREG) and not (member.flag_bits & 1)
                and 0 < member.file_size <= ROOTFS_LIMIT, "Unsafe rootfs ZIP member")
        with source.open(member) as payload:
            copy_verified(payload, target, member.file_size, expected_sha)


def check_tar(path):
    """Never extract the rootfs on the host. Reject unsafe member names and special nodes before import."""
    with tarfile.open(path, "r:") as archive:
        seen = set()
        for entry in archive:
            name = PurePosixPath(entry.name)
            require(not name.is_absolute() and ".." not in name.parts and name not in seen, "Unsafe rootfs path")
            seen.add(name)
            require(entry.isfile() or entry.isdir() or entry.issym() or entry.islnk(), "Unsafe rootfs entry type")
            if entry.islnk():
                link = PurePosixPath(entry.linkname)
                require(not link.is_absolute() and ".." not in link.parts, "Unsafe rootfs hard link")
    for marker in ("usr/lib/onemind/gateway/venv/bin/python3", "usr/lib/onemind/maps/places/cities.sqlite"):
        require(PurePosixPath(marker) in seen, "Shipped provider or index is absent")


def api(path):
    return json.loads(subprocess.check_output(["gh", "api", f"repos/{REPO}/{path}"], stderr=subprocess.DEVNULL))


def stage(directory, board, manifest):
    attempt, expected = parse_inputs(manifest, board)
    run = api(f"actions/runs/{RUN}/attempts/{attempt}")
    job = api(f"actions/jobs/{expected['job']}")
    artifact = api(f"actions/artifacts/{expected['artifact']}")
    size = verify_metadata(run, job, artifact, board, attempt, expected)
    archive = directory / "rootfs.zip"
    with subprocess.Popen(["gh", "api", f"repos/{REPO}/actions/artifacts/{expected['artifact']}/zip"],
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as response:
        try:
            copy_verified(response.stdout, archive, size, expected["archive_sha256"])
        except BaseException:
            response.terminate()
            raise
        require(response.wait() == 0, "GitHub artifact transfer failed")
    target = directory / "rootfs.tar"
    unpack(archive, target, f"rootfs-debian-{board}.tar", expected["rootfs_sha256"])
    check_tar(target)
    print(json.dumps({"board": board, "repository_id": REPO_ID, "run": RUN, "attempt": attempt,
                      "revision": REVISION, **expected}))


if __name__ == "__main__":
    try:
        stage(Path(sys.argv[1]), sys.argv[2], os.environ["PROOF_MANIFEST"])
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError, tarfile.TarError, BadZipFile) as exc:
        sys.exit(f"Rootfs staging failed: {type(exc).__name__}")
