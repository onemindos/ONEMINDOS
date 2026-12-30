# SPDX-License-Identifier: Apache-2.0
"""Resolve and verify official Noble QEMU archives. Never extracts or executes them."""
from dataclasses import asdict, dataclass
import errno
from enum import Enum
import hashlib
import json
import os
from pathlib import Path
import posixpath
import re
import shlex
import socket
import stat
import subprocess
import sys
import tarfile
from urllib.parse import unquote, urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from setup_fault import SetupFault, category, check, operation

ARCHIVE = "https://archive.ubuntu.com/ubuntu"
SECURITY = "https://security.ubuntu.com/ubuntu"
PORTS = "https://ports.ubuntu.com/ubuntu-ports"
TRUST = Path("/etc/apt/trusted.gpg.d/ubuntu-keyring-2018-archive.gpg")
# Canonical's Noble archive definition authorizes the 2018 archive signer for all
# three pockets on archive and ports. Pin the full primary identity, not a key ID.
ARCHIVE_SIGNER = "F6ECB3762474EDA9D21B7022871920D1991BC93C!"
BOARD = {
    "x86_64-efi": ("amd64", "x86_64", ("qemu-utils", "qemu-system-x86", "ovmf")),
    "arm64-efi": ("arm64", "aarch64", ("qemu-utils", "qemu-system-arm", "qemu-efi-aarch64")),
}
PACKAGE = re.compile(r"[a-z0-9][a-z0-9+.-]*")
POOL = re.compile(r"pool/(main|universe)/[a-z0-9./+~_%:-]+\.deb", re.IGNORECASE)
CHUNK = 1 << 20
LIMIT = 512 << 20


@dataclass(frozen=True)
class Receipt:
    package: str
    version: str
    arch: str
    uri: str
    size: int
    sha256: str


def require(condition):
    if not condition:
        raise ValueError


def suites(arch):
    if arch == "amd64":
        return ((ARCHIVE, "noble"), (ARCHIVE, "noble-updates"), (SECURITY, "noble-security"))
    require(arch == "arm64")
    return tuple((PORTS, suite) for suite in ("noble", "noble-updates", "noble-security"))


def apt_config(directory, arch):
    require(re.fullmatch(r"/[a-zA-Z0-9_./-]+", str(directory)))
    for folder in ("lists", "cache", "archives", "packages"):
        (directory / folder).mkdir(mode=0o700)
    (directory / "status").touch(exist_ok=False)
    (directory / "sources.list").write_text("".join(
        f"deb [arch={arch} signed-by={TRUST},{ARCHIVE_SIGNER}] {url} {suite} main universe\n"
        for url, suite in suites(arch)
    ))
    config = directory / "apt.conf"
    config.write_text(f'''
Dir::Etc::main "/dev/null";
Dir::Etc::parts "-";
Dir::Etc::sourcelist "{directory}/sources.list";
Dir::Etc::sourceparts "-";
Dir::Etc::preferences "/dev/null";
Dir::Etc::preferencesparts "-";
Dir::Etc::netrc "/dev/null";
Dir::Etc::netrcparts "-";
Dir::Etc::trusted "/dev/null";
Dir::Etc::trustedparts "-";
Dir::State::lists "{directory}/lists";
Dir::State::status "{directory}/status";
Dir::State::extended_states "{directory}/extended_states";
Dir::Cache "{directory}/cache";
Dir::Cache::archives "{directory}/archives";
Dir::Log "{directory}";
APT::Architecture "{arch}";
APT::Architectures {{ "{arch}"; }};
APT::Install-Recommends "false";
APT::Install-Suggests "false";
APT::Get::AllowUnauthenticated "false";
APT::Update::Error-Mode "any";
Acquire::AllowInsecureRepositories "false";
Acquire::AllowDowngradeToInsecureRepositories "false";
Acquire::Check-Valid-Until "true";
Acquire::https::Verify-Peer "true";
Acquire::https::Verify-Host "true";
Acquire::https::AllowRedirect "false";
Acquire::http::AllowRedirect "false";
Acquire::Languages "none";
Acquire::IndexTargets::deb::DEP-11::DefaultEnabled "false";
Acquire::IndexTargets::deb::CNF::DefaultEnabled "false";
Acquire::Retries "0";
Acquire::https::Timeout "30";
''')
    return config


def apt(config, command, *args, capture=False):
    result = subprocess.run([f"/usr/bin/{command}", *args],
                            env={"PATH": "/usr/bin:/bin", "LC_ALL": "C", "APT_CONFIG": str(config)},
                            timeout=600, check=True, stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            stdout=subprocess.PIPE if capture else subprocess.DEVNULL)
    if not capture:
        return ""
    require(len(result.stdout) <= 4 << 20)
    return result.stdout.decode()


def deb822(raw):
    # Only signed fields used below. Ignore continuation text and unrelated fields.
    for paragraph in raw.strip().split("\n\n"):
        fields = {}
        for line in paragraph.splitlines():
            if line and not line[0].isspace():
                key, value = line.split(":", 1)
                require(key not in fields)
                fields[key] = value.strip()
        if fields:
            yield fields


def path_in_pool(uri, arch):
    url = urlsplit(uri)
    for origin, _ in suites(arch):
        prefix = origin + "/"
        if uri.startswith(prefix):
            part = unquote(uri[len(prefix):])
            check(url.scheme == "https" and not url.query and not url.fragment and POOL.fullmatch(part)
                    and all(segment not in ("", ".", "..") for segment in part.split("/")), "archive-origin", "closure")
            return part
    raise SetupFault("archive-origin", "closure")


def resolve(raw, arch, roots, records):
    receipts = []
    for line in raw.splitlines():
        if not line.startswith("'"):
            continue
        with operation("plan-record", "closure"):
            uri, name, size_text, _legacy_hash = shlex.split(line)
            package = name.split("_", 1)[0]
            check(PACKAGE.fullmatch(package) and name == Path(name).name and name.endswith(".deb"),
                  "plan-record", "closure")
            size = int(size_text)
        pool = path_in_pool(uri, arch)
        with operation("signed-record", category(package)):
            matched = {
                (entry["Version"], entry["Architecture"], entry["SHA256"])
                for entry in deb822(records(package))
                if entry.get("Package") == package and entry.get("Filename") == pool
                and entry.get("Architecture") in (arch, "all") and entry.get("Size") == str(size)
                and re.fullmatch(r"[0-9a-f]{64}", entry.get("SHA256", ""))
            }
        check(len(matched) == 1 and 0 < size <= LIMIT, "signed-record", category(package))
        version, actual_arch, sha = matched.pop()
        receipts.append(Receipt(package, version, actual_arch, uri, size, sha))
    packages = {r.package for r in receipts}
    check(set(roots) <= packages and len(receipts) == len(packages) <= 300
          and sum(entry.size for entry in receipts) <= LIMIT, "incomplete-plan", "closure")
    return receipts


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def verify_bytes(source, dest, receipt):
    remaining = receipt.size
    sha = hashlib.sha256()
    with dest.open("xb") as output:
        while remaining:
            data = source.read(min(remaining, CHUNK))
            check(data, "short-payload", category(receipt.package))
            remaining -= len(data)
            sha.update(data)
            output.write(data)
        check(not source.read(1) and sha.hexdigest() == receipt.sha256,
              "payload-mismatch", category(receipt.package))


def acquire(directory, receipts, required):
    opener = build_opener(ProxyHandler({}), NoRedirect())
    for record in receipts:
        subject = category(record.package)
        with operation("package-operation", subject), opener.open(Request(record.uri), timeout=30) as source:
            with operation("http-length", subject):
                check(source.status == 200 and int(source.headers["Content-Length"]) == record.size,
                      "http-length", subject)
            archive = directory / f"{record.package}.deb"
            verify_bytes(source, archive, record)
        if record.package in required:
            inventory(archive, required[record.package])


def required_paths(arch):
    firmware, suffix, emulator = (
        ("OVMF", "_4M", "x86_64") if arch == "amd64" else ("AAVMF", "", "aarch64")
    )
    return {
        "qemu-utils": {"usr/bin/qemu-img"},
        "qemu-system-x86" if arch == "amd64" else "qemu-system-arm": {f"usr/bin/qemu-system-{emulator}"},
        "ovmf" if arch == "amd64" else "qemu-efi-aarch64": {
            f"usr/share/{firmware}/{firmware}_{kind}{suffix}.fd" for kind in ("CODE", "VARS")
        },
    }


def inspect_members(files, required, subject):
    # Firmware may use package-owned aliases. Only resolve within the same
    # firmware directory and archive. Never consult the host filesystem.
    members = {}
    parents = {posixpath.dirname(name) for name in required}
    for entry in files:
        name = entry.name.removeprefix("./")
        if name in required or (subject == "firmware" and posixpath.dirname(name) in parents
                                and name.endswith(".fd")):
            check(name not in members, "duplicate-member", subject)
            members[name] = entry
    for name in sorted(required):
        visited = set()
        while True:
            check(name in members, "missing-member" if not visited else "member-link", subject)
            entry = members[name]
            if subject != "firmware" or not entry.issym():
                break
            check(name not in visited and bool(entry.linkname), "member-link", subject)
            visited.add(name)
            parent = posixpath.dirname(name)
            target = posixpath.normpath(posixpath.join(parent, entry.linkname.lstrip("/"))
                                       if not entry.linkname.startswith("/") else entry.linkname[1:])
            family = posixpath.basename(name).split(".", 1)[0]
            target_base = posixpath.basename(target)
            check(posixpath.dirname(target) == parent and
                  target_base.startswith(family + "."), "member-link", subject)
            name = target
        check(entry.isfile() and entry.size > 0, "member-type", subject)
        if subject in ("disk-tool", "emulator"):
            check(entry.mode & 0o111, "member-mode", subject)


def finish_archive(process, subject):
    # tarfile stops at the marker and can leave padding in the pipe.
    check(not process.stdout.read(1 << 20).strip(b"\0") and not process.stdout.read(1),
          "archive-reader", subject)
    check(process.wait(timeout=30) == 0, "archive-reader", subject)


def inventory(archive, required):
    subject = category(archive.stem)
    # Inspect only authenticated archives. No filesystem extraction and no maintainer scripts.
    with operation("archive-reader", subject), subprocess.Popen(
        ["/usr/bin/dpkg-deb", "--fsys-tarfile", str(archive)],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        env={"PATH": "/usr/bin:/bin", "LC_ALL": "C"},
    ) as process:
        try:
            with tarfile.open(fileobj=process.stdout, mode="r|") as files:
                inspect_members(files, required, subject)
            finish_archive(process, subject)
        finally:
            if process.poll() is None:
                process.terminate()


class TrustReason(Enum):
    MISSING = "missing-or-unresolvable"
    TYPE = "non-regular"
    OWNER = "wrong-owner"
    WRITABLE = "group-or-other-writable"
    ACCESS = "access-denied"
    METADATA = "metadata-failure"
    ALIAS = "aliased-trust-path"
    CHANGED = "trust-path-changed"


class ArchiveTrustError(ValueError):
    def __init__(self, reason: TrustReason):
        super().__init__()
        self.reason = reason


def protected_metadata(path, directory=False):
    try:
        info = path.lstat()
    except TimeoutError:
        raise
    except OSError as error:
        if error.errno in (errno.ENOENT, errno.ENOTDIR, errno.ELOOP):
            reason = TrustReason.MISSING
        elif isinstance(error, PermissionError):
            reason = TrustReason.ACCESS
        else:
            reason = TrustReason.METADATA
        raise ArchiveTrustError(reason) from None
    if stat.S_ISLNK(info.st_mode) or (not directory and info.st_nlink != 1):
        raise ArchiveTrustError(TrustReason.ALIAS)
    expected_type = stat.S_ISDIR if directory else stat.S_ISREG
    if not expected_type(info.st_mode):
        raise ArchiveTrustError(TrustReason.TYPE)
    if info.st_uid != 0:
        raise ArchiveTrustError(TrustReason.OWNER)
    if info.st_mode & 0o022:
        raise ArchiveTrustError(TrustReason.WRITABLE)
    return info


def check_archive_trust():
    # Validate ancestry before touching the member. No symlink traversal or
    # alternative keyring search. Apt alone consumes the preinstalled member.
    for parent in reversed(TRUST.parents):
        protected_metadata(parent, directory=True)
    info = protected_metadata(TRUST)
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def require_same_trust(expected):
    if check_archive_trust() != expected:
        raise ArchiveTrustError(TrustReason.CHANGED)


def run(board, directory, mode, extra=(), quiet=False, mark=lambda _: None):
    mark("apt-context")
    arch, machine, roots = BOARD[board]
    roots += tuple(extra)
    info = directory.lstat()
    require(os.getuid() != 0 and sys.platform == "linux" and os.uname().machine == machine
            and directory == directory.resolve() and stat.S_ISDIR(info.st_mode)
            and info.st_uid == os.getuid() and stat.S_IMODE(info.st_mode) == 0o700 and not any(directory.iterdir()))
    mark("archive-trust")
    trust = check_archive_trust()
    mark("apt-configuration")
    config = apt_config(directory, arch)
    mark("package-index")
    apt(config, "apt-get", "update")
    for origin, suite in suites(arch):
        key = urlsplit(origin).netloc + urlsplit(origin).path.replace("/", "_")
        check((directory / "lists" / f"{key}_dists_{suite}_InRelease").is_file(),
              "missing-release", "closure")
    require_same_trust(trust)
    mark("package-plan")
    plan = apt(config, "apt-get", "--assume-yes", "--print-uris", "--download-only", "--no-remove",
               "install", *roots, capture=True)
    receipts = resolve(plan, arch, roots, lambda name: apt(config, "apt-cache", "show", name, capture=True))
    name = "verified-archives.json" if mode == "archives" else "signed-candidates.json"
    mark("package-integrity")
    if mode == "archives":
        require_same_trust(trust)
        acquire(directory / "packages", receipts, required_paths(arch))
    with (directory / name).open("x") as stream:
        json.dump([asdict(record) for record in receipts], stream, indent=2)
        stream.write("\n")
    if not quiet:
        print("noble-archives-verified" if mode == "archives" else "noble-candidates-authenticated")


if __name__ == "__main__":
    os.umask(0o077)
    socket.setdefaulttimeout(30)
    try:
        mode, board, location = sys.argv[1:]
        require(mode in ("plan", "archives"))
        run(board, Path(location), mode)
    except Exception:
        sys.exit("noble-inputs-rejected")
