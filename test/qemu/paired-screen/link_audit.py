# SPDX-License-Identifier: Apache-2.0
"""Read authenticated tar metadata without materializing any package member."""
from dataclasses import dataclass
import hashlib
import json
from pathlib import PurePosixPath
import re
import subprocess
import tarfile

from noble_inputs import BOARD, PACKAGE
from runtime import GIB, member_path, selected, symbolic_target
from setup_fault import SetupFault

MEMBERS = 150_000
MAX_NAME = 512
MAX_REJECTED = 256
MAX_LINE = 65_536
MAX_TAR = 2 * GIB + 128 * (1 << 20)
MAX_EXTENSION = 64 << 10
MAX_HOPS = 40
SCHEMA = "paired-runtime-links-v1"
INCOMPLETE = frozenset({"limit", "reader", "metadata", "duplicate", "unsafe-member", "identity", "collision"})


class InvalidAudit(ValueError):
    """The metadata could not support a complete, bounded result."""

    def __init__(self, reason):
        super().__init__()
        self.reason = reason


class AuditTarInfo(tarfile.TarInfo):
    @classmethod
    def frombuf(cls, buf, encoding, errors):
        try:
            item = super().frombuf(buf, encoding, errors)
        except tarfile.EOFHeaderError:
            raise
        except tarfile.HeaderError:
            raise InvalidAudit("reader") from None
        if item.type in (tarfile.XHDTYPE, tarfile.XGLTYPE, tarfile.SOLARIS_XHDTYPE,
                         tarfile.GNUTYPE_LONGNAME, tarfile.GNUTYPE_LONGLINK) and item.size > MAX_EXTENSION:
            raise InvalidAudit("limit")
        if item.type == tarfile.GNUTYPE_SPARSE:
            raise InvalidAudit("metadata")
        return item


class Budget:
    def __init__(self):
        self.members = 0
        self.payload = 0
        self.stream = 0

    def read(self, pipe, size):
        if size < 0 or self.stream + size > MAX_TAR:
            raise InvalidAudit("limit")
        data = pipe.read(size)
        self.stream += len(data)
        return data


class BoundedPipe:
    def __init__(self, pipe, budget):
        self.pipe = pipe
        self.budget = budget

    def read(self, size):
        return self.budget.read(self.pipe, size)


@dataclass(frozen=True)
class Entry:
    kind: str
    link: str


def safe_text(text):
    return len(text.encode("utf-8")) <= MAX_NAME and not any(ord(char) < 32 or ord(char) == 127 for char in text)


def read_members(members, budget):
    result = {}
    for member in members:
        budget.members += 1
        budget.payload += member.size
        if budget.members > MEMBERS or budget.payload > 2 * GIB:
            raise InvalidAudit("limit")
        if member.size < 0 or not safe_text(member.name) or getattr(member, "sparse", None) is not None:
            raise InvalidAudit("metadata")
        try:
            path = member_path(member.name)
        except SetupFault:
            raise InvalidAudit("unsafe-member") from None
        if path in result:
            raise InvalidAudit("duplicate")
        if len(path.parts) > 24:
            raise InvalidAudit("limit")
        kind = ("directory" if member.isdir() else "regular" if member.isfile() else
                "symbolic" if member.issym() else "hard" if member.islnk() else "other")
        if selected(path) and (kind == "other" or (kind in ("regular", "hard") and member.mode & 0o7022)):
            raise InvalidAudit("unsafe-member")
        result[path] = Entry(kind, member.linkname)
    return result


def archive_members(archive, budget):
    with subprocess.Popen(
        ["/usr/bin/dpkg-deb", "--fsys-tarfile", str(archive)],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        env={"PATH": "/usr/bin:/bin"},
    ) as process:
        try:
            with tarfile.open(fileobj=BoundedPipe(process.stdout, budget), mode="r|",
                              tarinfo=AuditTarInfo) as stream:
                entries = read_members(stream, budget)
                # tarfile consumes the first end block. Read the second and any
                # padding through its own stream so buffered bytes are checked too.
                if stream.fileobj.read(512) != bytes(512):
                    raise InvalidAudit("reader")
                if stream.fileobj.read(1 << 20).strip(b"\0") or stream.fileobj.read(1):
                    raise InvalidAudit("reader")
            if process.wait(timeout=30) != 0:
                raise InvalidAudit("reader")
            return entries
        finally:
            if process.poll() is None:
                process.terminate()


def target_for(path, entry):
    if not safe_text(entry.link):
        return "unsafe-path", None
    if not entry.link:
        return "empty", None
    try:
        if entry.kind == "symbolic":
            target = symbolic_target(path, entry.link, "closure")
            return (None if selected(target) else "outside-selection"), target
        return None, member_path(entry.link)
    except SetupFault:
        return "unsafe-path", None


def signed_public(record, arch):
    package, version, actual, sha = (record[key] for key in ("package", "version", "arch", "sha256"))
    if (len(package) > 128 or not PACKAGE.fullmatch(package) or actual not in (arch, "all")
            or not re.fullmatch(r"(?:[0-9]+:)?[0-9][A-Za-z0-9.+~:-]{0,127}", version)
            or len(version) > 128 or not re.fullmatch(r"[a-f0-9]{64}", sha)):
        raise InvalidAudit("identity")
    return {"package": package, "version": version, "arch": actual, "sha256": sha}


def staged_members(indexes):
    staged = {}
    directories = set()
    advertised = {}
    for index in indexes:
        for path, entry in index.items():
            advertised.setdefault(path, set()).add(entry.kind)
        for path, entry in index.items():
            if not selected(path) or entry.kind == "directory":
                continue
            if path in staged:
                raise InvalidAudit("duplicate")
            staged[path] = entry
            directories.update(path.parents)
    if staged.keys() & directories:
        raise InvalidAudit("collision")
    return staged, directories, advertised


def symbolic_relation(path, target, staged, directories, advertised, hard_ok):
    visited = {path}
    for _ in range(MAX_HOPS):
        if target in visited:
            return "self" if len(visited) == 1 else "cycle", "symbolic"
        visited.add(target)
        # Directory aliases are resolved component by component in metadata.
        for prefix in (*reversed(target.parents), target):
            entry = staged.get(prefix)
            if entry is None:
                continue
            if entry.kind != "symbolic":
                if prefix != target:
                    return "target-type", entry.kind
                if entry.kind == "hard" and prefix not in hard_ok:
                    return "chain", "hard"
                return None, entry.kind
            failure, link = target_for(prefix, entry)
            if failure is not None:
                return "chain", "symbolic"
            target = link / target.relative_to(prefix)
            break
        else:
            if target in directories:
                return None, "directory"
            if target in advertised:
                return "unselected", "absent"
            return "missing", "absent"
    return "chain", "symbolic"


def hard_chain(path, target, index):
    visited = {path}
    for _ in range(MAX_HOPS):
        if target in visited:
            return "cycle"
        visited.add(target)
        entry = index.get(target)
        if entry is None or entry.kind != "hard":
            break
        failure, target = target_for(target, entry)
        if failure is not None:
            break
    return "chain"


def audit_indexes(indexes, identities):
    staged, directories, advertised = staged_members(indexes)
    hard_ok = set()
    links = []
    for index, identity in zip(indexes, identities):
        for path, entry in index.items():
            if not selected(path) or entry.kind not in ("hard", "symbolic"):
                continue
            failure, target = target_for(path, entry)
            target_type = "unknown"
            if failure == "outside-selection":
                kinds = advertised.get(target, set())
                failure = "unselected" if kinds else "outside-selection"
                target_type = next(iter(kinds)) if len(kinds) == 1 else "mixed" if kinds else "absent"
            if failure is None and entry.kind == "hard":
                existing = index.get(target)
                target_type = existing.kind if existing else "absent"
                if target == path:
                    failure = "self"
                elif not selected(target) and target in advertised:
                    failure = "unselected"
                elif existing is None:
                    kinds = advertised.get(target, set())
                    failure = "other-package-only" if kinds else "missing"
                    target_type = next(iter(kinds)) if len(kinds) == 1 else "mixed" if kinds else "absent"
                elif existing.kind != "regular":
                    failure = (hard_chain(path, target, index) if existing.kind == "hard" else
                               "chain" if existing.kind == "symbolic" else "target-type")
                else:
                    hard_ok.add(path)
            links.append((identity, path, entry.kind, target, failure, target_type))

    rejected = []
    accepted = {"hard": 0, "symbolic": 0}
    for identity, path, kind, target, failure, target_type in links:
        if kind == "symbolic" and failure is None:
            failure, target_type = symbolic_relation(path, target, staged, directories, advertised, hard_ok)
        if failure is None:
            accepted[kind] += 1
        else:
            if len(rejected) == MAX_REJECTED:
                raise InvalidAudit("limit")
            identifier = hashlib.sha256(b"paired-runtime-link-v1\0" + str(path).encode("utf-8")).hexdigest()
            rejected.append({**identity, "member_id": identifier, "class": kind,
                             "relation": failure, "target_type": target_type})
    return len(links), accepted, sorted(rejected, key=lambda row: (row["package"], row["member_id"]))


def audit(board, archives, receipts):
    try:
        if not 0 < len(archives) == len(receipts) <= 300:
            raise InvalidAudit("identity")
        identities = [signed_public(record, BOARD[board][0]) for record in receipts]
        if len({item["package"] for item in identities}) != len(identities):
            raise InvalidAudit("duplicate")
        budget = Budget()
        indexes = [archive_members(archive, budget) for archive in archives]
        count, accepted, rejected = audit_indexes(indexes, identities)
        data = {"schema": SCHEMA, "board": board, "status": "refused" if rejected else "passed",
                "links": count, "accepted": accepted, "rejected": rejected}
        line = json.dumps(data, ensure_ascii=True, separators=(",", ":"))
        if len(line) + 1 > MAX_LINE:
            raise InvalidAudit("limit")
    except (TimeoutError, subprocess.TimeoutExpired):
        raise
    except Exception as error:
        # Never label a partial scan complete or emit archive exception text.
        reason = error.reason if isinstance(error, InvalidAudit) and error.reason in INCOMPLETE else "reader"
        print(json.dumps({"schema": SCHEMA, "status": "incomplete", "reason": reason},
                         separators=(",", ":")), flush=True)
        raise SetupFault("runtime-operation", "closure") from None
    print(line, flush=True)
    if rejected:
        raise SetupFault("runtime-link", "closure")
