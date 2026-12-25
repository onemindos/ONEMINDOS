# SPDX-License-Identifier: Apache-2.0
"""Browser downloads: quarantine, scan, then Files (#693).

A file a person downloads in their browser lands in their intake folder
`<files root>/.system/downloads/<space dir>/incoming/`, outside every space, so Files never shows
it and no app reads it. The worker here, once the file has stopped changing:

1. moves it into `held/` under a random id (so the browser cannot change it any more) and makes it
   not executable; a symbolic link is removed, never followed;
2. checks the name (a name Files would refuse, such as one with a control character, is replaced),
   the type by its first bytes and its extension (executables and archives are held, as the app
   gate holds them), and scans it with ClamAV as a separate process (`clamdscan`, configurable);
3. a clean file of an allowed type moves into the person's Home `Downloads/` folder (never over an
   existing file) and the person gets an Inbox item; anything else stays held and the owners get an
   alert in their Inbox (notify/catalogue.py `files.download.quarantined`).

A box without a scanner (WO-98) does not hold a document: a file that is neither a program nor a packed file, and
whose name Files takes, goes on to Files. Its verdict stays "unscanned", never "clean", and the audit chain and the
person's Inbox say "Not checked for viruses." A scanner that is there and fails still holds the file.

The box's own screen (worklist 60) has one more intake folder outside Files, `screen_intake`
(/data/onemind/screen-downloads): its regular browser saves there (Chromium policy onemind-downloads.json), as the
screen's Unix account, and the folder is group-readable by the gateway. The hub looks there about once a second. Each
finished file is taken in the same way and belongs to the person whose session was open on the screen when the file
was finished (identity/screenpeople.py), so it lands in their Downloads or waits in their quarantine. When nobody
was signed in there then, or more than one person, nobody gets it: it stays where it is, unread, and the audit chain
says so once. The owners get one Inbox line without its name, at most one an hour, and never the file.

Nothing is put where its person cannot open it: someone whose role has no Home (files/access.py) gets nothing
delivered. The file stays held with that reason (`no_home`), and an owner decides about it.

A download that left quarantine is remembered for a day (`left/`), so a message can lead to where the file is now.

A held file leaves quarantine only through `files.download.release`, an action an owner requests
(the alert's fix, or POST /v1/files/downloads/{id}/release) and an owner approves. Releasing an
infected file is a destructive-risk approval. A scanner that is missing or fails is never a clean
scan. Nothing here opens or runs a downloaded file. Every move is an event, so it
is in the audit chain.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import secrets
import shutil
import stat as stat_mod
import subprocess
import threading
import time
import zipfile
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from ..auth import Principal
from ..executors import ExecResult
from ..ledger import iso
from ..sections import config_section
from . import paths
from .access import Root, no_home_reason
from .displayname import display_name
from .errors import FilesError, not_found
from .service import SYSTEM_DIR, FilesService, _ensure_dir

log = logging.getLogger("onemind.files.downloads")

DOWNLOADS, INCOMING, HELD, LEFT = "downloads", "incoming", "held", "left"
DEST = "Downloads"                # the folder in the person's Home
RELEASE_ACTION = "files.download.release"
ID_RE = re.compile(r"^dl_[0-9a-f]{24}$")
VERDICTS = ("clean", "infected", "name", "executable", "archive", "unscanned")
PARTIAL = (".part", ".crdownload", ".download", ".partial", ".tmp")  # Firefox, Chromium, Safari, others
READ_CHUNK = 1024 * 1024
# The screen's folder: Chromium gives a file its real name only when it is complete, so a short rest is enough there.
SCREEN_LOOK_S, SCREEN_REST_S = 1.0, 1.0
REMEMBER = timedelta(days=1)      # how long the hub knows where a download that left quarantine went
NOT_CHECKED = "Not checked for viruses."
GONE = "This file is no longer there."
NO_HOME = "no_home"               # the check let it through, but its person has no Files to put it in
NO_RELEASE = "This person has no Files of their own, so the file cannot be moved there. It stays held."
NOBODYS = "nobodys.json"          # the screen's files nobody could be given, and when the owners last heard of one
TELL_OWNERS = timedelta(hours=1)  # at most one such Inbox line in this time

EXECUTABLE_EXT = frozenset({
    "exe", "dll", "msi", "msix", "com", "scr", "bat", "cmd", "ps1", "vbs", "vbe", "wsf", "hta", "lnk", "jar",
    "sh", "bash", "zsh", "run", "bin", "elf", "so", "appimage", "deb", "rpm", "apk", "snap", "flatpak",
    "app", "dmg", "pkg", "command", "desktop", "iso", "img",
})
ARCHIVE_EXT = frozenset({"zip", "tar", "gz", "tgz", "bz2", "tbz2", "xz", "txz", "7z", "rar", "zst", "cab", "lz", "lzma"})
# Office and e-book formats are zip containers; they pass when they carry their format's marker.
DOC_ZIP = {"docx": "[Content_Types].xml", "xlsx": "[Content_Types].xml", "pptx": "[Content_Types].xml",
           "odt": "mimetype", "ods": "mimetype", "odp": "mimetype", "epub": "mimetype"}
_EXEC_MAGIC = (b"\x7fELF", b"MZ", b"#!", b"\xfe\xed\xfa\xce", b"\xfe\xed\xfa\xcf", b"\xce\xfa\xed\xfe",
               b"\xcf\xfa\xed\xfe", b"\xca\xfe\xba\xbe", b"\x00asm")
_ARCHIVE_MAGIC = (b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08", b"\x1f\x8b", b"BZh", b"\xfd7zXZ\x00",
                  b"7z\xbc\xaf\x27\x1c", b"Rar!\x1a\x07", b"\x28\xb5\x2f\xfd", b"MSCF", b"LZIP")


@config_section("downloads")
@dataclass(frozen=True)
class DownloadSettings:
    worker: bool = True               # ONEMIND_DOWNLOADS_WORKER: run the quarantine worker thread
    poll_s: float = 10.0              # ONEMIND_DOWNLOADS_POLL_S: people's intake folders (the screen's: SCREEN_LOOK_S)
    settle_s: float = 3.0             # ONEMIND_DOWNLOADS_SETTLE_S: unchanged this long = the download finished
    scanner: str = "clamdscan"        # ONEMIND_DOWNLOADS_SCANNER: clamdscan (clamd) or clamscan, by path or name
    scan_timeout_s: float = 300.0     # ONEMIND_DOWNLOADS_SCAN_TIMEOUT_S
    # ONEMIND_DOWNLOADS_SCREEN_INTAKE: where the box screen's browser saves (worklist 60); skipped while it is missing
    screen_intake: Path | None = Path("/data/onemind/screen-downloads")

    def validate(self) -> None:
        if self.poll_s <= 0 or self.settle_s < 0 or self.scan_timeout_s <= 0:
            raise ValueError("ONEMIND_DOWNLOADS_POLL_S and _SCAN_TIMEOUT_S must be positive, _SETTLE_S not negative")
        if not self.scanner.strip():
            raise ValueError("ONEMIND_DOWNLOADS_SCANNER must name the ClamAV scanner")


def type_problem(name: str, head: bytes, fd: int) -> str | None:
    """"executable" or "archive" when the type check holds the file, else None (by bytes, then name)."""
    ext = name.rsplit(".", 1)[-1].lower() if "." in name.strip(".") else ""
    if head.startswith(_EXEC_MAGIC) or ext in EXECUTABLE_EXT:
        return "executable"
    is_zip = head.startswith(_ARCHIVE_MAGIC[:3])
    if ext in DOC_ZIP and is_zip:
        try:
            with os.fdopen(os.dup(fd), "rb") as f, zipfile.ZipFile(f) as z:  # reads the directory only
                names = z.namelist()
        except (zipfile.BadZipFile, OSError, ValueError, RuntimeError):
            return "archive"
        bad = any(n.rsplit(".", 1)[-1].lower() in EXECUTABLE_EXT | ARCHIVE_EXT for n in names if "." in n)
        return None if DOC_ZIP[ext] in names and not bad else "archive"
    if head.startswith(_ARCHIVE_MAGIC) or head[257:262] == b"ustar" or ext in ARCHIVE_EXT:
        return "archive"
    return None


@dataclass(frozen=True)
class ScanResult:
    result: str      # clean | infected | unscanned
    detail: str = ""
    missing: bool = False  # there is no scanner on this box (not: it is there and failed)


def scan(scanner: str, path: Path, timeout_s: float, runner: Callable[..., subprocess.CompletedProcess] = subprocess.run) -> ScanResult:
    """ClamAV in its own process. Exit 0 = clean, 1 = found (signature in stdout), anything else = not scanned."""
    args = [scanner, "--no-summary", *(["--fdpass"] if Path(scanner).name.startswith("clamdscan") else []), str(path)]
    try:
        cp = runner(args, capture_output=True, text=True, timeout=timeout_s, check=False)
    except FileNotFoundError:
        if shutil.which(scanner) is not None:  # it is there, but what it needs to start is not: a scanner that fails
            return ScanResult("unscanned", "The virus scanner could not start, so the file was not scanned.")
        return ScanResult("unscanned", "The virus scanner (ClamAV) is not installed on this box, so the file was not scanned.",
                          missing=True)
    except (OSError, subprocess.SubprocessError) as exc:
        return ScanResult("unscanned", f"The virus scanner did not finish ({exc.__class__.__name__}).")
    if cp.returncode == 0:
        return ScanResult("clean")
    if cp.returncode == 1:
        m = re.search(r":\s*(\S+)\s+FOUND\s*$", cp.stdout or "", re.M)
        return ScanResult("infected", m.group(1)[:120] if m else "malware")
    return ScanResult("unscanned", "The virus scanner reported an error, so the file was not scanned.")


@dataclass
class Held:
    id: str
    person_id: str
    name: str
    size: int
    sha256: str
    verdict: str
    reason: str
    received_at: str
    waits: bool = False  # not scanned (no scanner here) but let through: only room in Files is missing
    told_full: bool = False  # its person has had the one line that it waits for room

    @property
    def waiting(self) -> bool:
        return self.verdict != NO_HOME and (self.waits or self.verdict == "clean")

    def public(self, owner: bool) -> dict:
        out = {k: v for k, v in asdict(self).items() if k not in ("waits", "told_full") and (k != "person_id" or owner)}
        out["state"] = "waiting_for_space" if self.waiting else "held"
        return out | {"display_name": display_name(self.name), "message": self.message}

    @property
    def message(self) -> str:
        """What its person reads: why it is held, or what it waits for."""
        name = display_name(self.name)
        if self.waiting:
            return f"Files is full. {name} waits until there is room."
        return {
            "infected": f"{name} carries a virus. It is held.",
            "name": "The name of this file is not allowed in Files. It is held.",
            "executable": f"{name} is a program from the web. OneMind does not run it. It is held.",
            "archive": f"{name} is a packed file. OneMind cannot see whether a program is in it. It is held.",
            "unscanned": f"The virus check of {name} did not finish. It is held.",
            NO_HOME: f"{name} is held. {self.reason}",
        }.get(self.verdict, f"{name} is held. {self.reason}")


@dataclass
class Left(Held):
    """A download that left quarantine: where it went in the person's Files, or no path when it was discarded."""
    left_at: str = ""
    path: str | None = None
    file_id: str | None = None  # the Files index's stable id, so another file in the same place is not taken for it


def _reason(verdict: str, detail: str) -> str:
    return {
        "infected": f"ClamAV found {detail}.",
        "name": "The file name is not allowed in Files (a slash, control character or similar), so it was renamed.",
        "executable": "It is a program or installer, which OneMind never opens or runs from a download.",
        "archive": "It is an archive, whose contents a scan cannot fully vouch for.",
        "unscanned": detail,
    }.get(verdict, detail)


def _file_key(st: os.stat_result) -> str:
    """One file as it is now: a changed or renamed file has another ctime, so it is looked at afresh."""
    return f"{st.st_ino}:{st.st_ctime_ns}"


def _candidates(name: str) -> list[str]:
    stem, dot, ext = name.rpartition(".") if "." in name.strip(".") else (name, "", "")
    return [name] + [f"{stem} ({i}){dot}{ext}" for i in range(1, 1000)]


class Downloads:
    def __init__(self, files: FilesService, settings: DownloadSettings,
                 runner: Callable[..., subprocess.CompletedProcess] = subprocess.run):
        self.files, self.gw, self.cfg, self.runner = files, files.gw, settings, runner
        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        # Who the box screen's downloads belong to: a function from the moment a file was finished to the people signed
        # in there then (routers/downloads.py wires identity/screenpeople.py in), or one person for every file, or None.
        self.screen_person: Callable[[], str | Callable[[datetime], set[str]] | None] = lambda: None
        # The screen's files nobody could be given (_file_key), and whether an Inbox line to the owners covered each.
        # The answer is about a past moment, so it is asked once and kept on disk (NOBODYS), over a restart too.
        self._nobodys: dict[str, bool] = {}
        self._owners_told_at: datetime | None = None
        self._nobodys_on_disk: dict | None = None

    # ---- the worker ----------------------------------------------------------------------------
    async def start(self) -> None:
        if self.cfg.worker:
            self._stop.clear()
            self._thread = threading.Thread(target=self._loop, name="downloads-quarantine", daemon=True)
            self._thread.start()

    async def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(10)

    def _loop(self) -> None:
        people_due = time.monotonic()
        while not self._stop.is_set():
            try:
                if time.monotonic() >= people_due:
                    people_due = time.monotonic() + self.cfg.poll_s
                    self._sweep_people()
                self._sweep_screen()
            except Exception:
                log.exception("download quarantine pass failed")
            self._stop.wait(min(self.cfg.poll_s, SCREEN_LOOK_S))

    def intake_dir(self, person_id: str) -> Path:
        """Create (as the gateway's user) and return a person's intake folder: where their browser saves."""
        name = self.files.space_dir_name(person_id)
        with self.files._system(DOWNLOADS, name) as fd:
            os.close(_ensure_dir(fd, INCOMING, 0o700))
            os.close(_ensure_dir(fd, HELD, 0o700))
        return self.files.settings.root / SYSTEM_DIR / DOWNLOADS / name / INCOMING

    def _people_dirs(self) -> list[tuple[str, str]]:
        spaces = self.files.repo.spaces()
        root = self.files.settings.root / SYSTEM_DIR / DOWNLOADS
        try:
            present = set(os.listdir(root))
        except OSError:
            return []
        return [(pid, d) for pid, d in spaces.items() if d in present]

    def sweep(self) -> int:
        """One pass over every intake folder, the screen's too; returns the files taken in or delivered."""
        return self._sweep_people() + self._sweep_screen()

    def _sweep_people(self) -> int:
        done = 0
        for person_id, dir_name in self._people_dirs():
            with self._lock, self.files._system(DOWNLOADS, dir_name) as top:
                held = _ensure_dir(top, HELD, 0o700)
                try:
                    done += self._take_in(person_id, top)
                    for rec in self._records(held):  # files that waited for space in Files
                        if rec.waiting and self._deliver(rec, held, via="scan", quiet=True):
                            done += 1
                finally:
                    os.close(held)
        return done

    def _sweep_screen(self) -> int:
        """The box screen's intake: each file goes to the person signed in there when it was finished (worklist 60, WO-98)."""
        folder = self.cfg.screen_intake
        if folder is None:
            return 0
        try:
            inc = os.open(folder, paths.O_DIR)  # never through a symbolic link
        except OSError:
            return 0  # no screen on this box, or the folder is not made yet
        try:
            with self._lock:
                self._load_nobodys()
                n = self._take_in_dir(inc, self._screen_people, min(self.cfg.settle_s, SCREEN_REST_S), "screen")
                self._tell_owners()
                return n
        finally:
            os.close(inc)

    def _screen_people(self, st: os.stat_result) -> set[str] | None:
        """The people signed in on the screen when this file was finished. That moment is its ctime: the kernel sets it at
        the last write and at Chromium's final rename, and no program can set it to another time. None: nobody can say
        yet (no accounts service), which is no answer about the file, so it is asked again."""
        who = self.screen_person()
        if callable(who):
            return who(datetime.fromtimestamp(st.st_ctime_ns / 1e9, UTC))
        return {who} if who else None

    def _take_in(self, person_id: str, top: int) -> int:
        try:
            inc = os.open(INCOMING, paths.O_DIR, dir_fd=top)
        except OSError:
            return 0
        try:
            return self._take_in_dir(inc, lambda _st: {person_id}, self.cfg.settle_s, "browser")
        finally:
            os.close(inc)

    def _take_in_dir(self, inc: int, people_of: Callable[[os.stat_result], set[str] | None], settle_s: float, source: str) -> int:
        n = 0
        present: set[str] = set()
        try:
            names = os.listdir(inc)
            for name in names:
                if name.endswith(PARTIAL) or f"{name}.part" in names:
                    continue
                try:
                    st = os.stat(name, dir_fd=inc, follow_symlinks=False)
                except FileNotFoundError:
                    continue
                if stat_mod.S_ISLNK(st.st_mode):  # never followed: removed, and the attempt is audited
                    people = people_of(st) or set()
                    os.unlink(name, dir_fd=inc)
                    self._event("download.refused", {"person_id": next(iter(people)) if len(people) == 1 else None,
                                                     "reason": "symlink", "source": source}, "warning")
                    continue
                if name.startswith("."):  # a browser's helper file, never a download
                    continue
                key = _file_key(st)
                present.add(key)
                if source == "screen" and key in self._nobodys:  # known to be nobody's: not asked again
                    continue
                if not stat_mod.S_ISREG(st.st_mode) or time.time() - max(st.st_mtime, st.st_ctime) < settle_s:
                    continue
                try:
                    people = people_of(st)
                    if people is None:
                        continue
                    if len(people) != 1:  # nothing proves one person: nobody gets it, and it stays unread
                        self._nobodys[key] = False
                        self._tell_unclaimed(name, st, people, source)
                        continue
                    n += self._process(next(iter(people)), inc, name, st, source)
                except (OSError, FilesError):  # one unreadable file never stops the others
                    log.exception("could not take in a download")
            if source == "screen":
                self._nobodys = {k: told for k, told in self._nobodys.items() if k in present}
        except OSError:
            log.exception("could not read a download intake folder")
        return n

    def _tell_owners(self) -> None:
        """One Inbox line for the owners when a file waits that no earlier line covered, at most one an hour. It names no
        file. The record goes to disk first, so a restarted hub does not say it again."""
        now, last = self.files.clock(), self._owners_told_at
        tell = not all(self._nobodys.values()) and (last is None or not timedelta(0) <= now - last < TELL_OWNERS)
        if tell:
            self._nobodys, self._owners_told_at = dict.fromkeys(self._nobodys, True), now
        self._save_nobodys()
        if tell:
            self._event("download.ownerless", {"source": "screen"})

    def _load_nobodys(self) -> None:
        if self._nobodys_on_disk is not None:
            return
        self._nobodys_on_disk = {}
        try:
            with self.files._system(DOWNLOADS) as top, os.fdopen(os.open(NOBODYS, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=top)) as f:
                got = json.load(f)
            files, at = {str(k): bool(v) for k, v in got["files"].items()}, got["owners_told_at"]
            self._nobodys, self._owners_told_at = files, datetime.fromisoformat(at) if at else None
            self._nobodys_on_disk = got
        except FileNotFoundError:
            pass
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            log.warning("unreadable record of the files nobody could be given")

    def _save_nobodys(self) -> None:
        told = self._owners_told_at
        now = {"files": self._nobodys, "owners_told_at": told.isoformat() if told else None}
        if now == (self._nobodys_on_disk or {"files": {}, "owners_told_at": None}):
            return
        try:
            with self.files._system(DOWNLOADS) as top:
                tmp = f".{NOBODYS}.{secrets.token_hex(4)}.tmp"
                fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=top)
                with os.fdopen(fd, "w") as f:
                    json.dump(now, f)
                os.rename(tmp, NOBODYS, src_dir_fd=top, dst_dir_fd=top)
        except OSError:
            log.exception("could not keep the record of the files nobody could be given")
        self._nobodys_on_disk = {**now, "files": dict(self._nobodys)}

    def _tell_unclaimed(self, name: str, st: os.stat_result, people: set[str], source: str) -> None:
        try:
            shown = paths.validate_name(name)
        except FilesError:
            shown = "?"
        self._event("download.unclaimed", {
            "name": shown, "size": st.st_size, "source": source,
            "finished_at": iso(datetime.fromtimestamp(st.st_ctime_ns / 1e9, UTC)),
            "reason": "several_people_signed_in" if people else "nobody_signed_in"}, "warning")

    def _process(self, person_id: str, inc: int, name: str, seen: os.stat_result, source: str = "browser") -> bool:
        """Copy the file into a new one the gateway owns (mode 0640: never executable, never a link
        to another file), then remove it from the intake folder; then check, scan and decide.
        False when the file is no longer the one that was looked at: the next pass looks again."""
        did = "dl_" + secrets.token_hex(12)
        src, st = paths.open_file_at(inc, name)  # no symlink, no FIFO, a regular file only
        if (st.st_ino, st.st_ctime_ns) != (seen.st_ino, seen.st_ctime_ns):
            os.close(src)
            return False
        with self.files._system(DOWNLOADS, self.files.space_dir_name(person_id), HELD) as held:
            self._take(person_id, inc, held, name, src, did, source)
        return True

    def _take(self, person_id: str, inc: int, held: int, name: str, src: int, did: str, source: str) -> None:
        try:
            dst = os.open(did + ".bin", os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o640, dir_fd=held)
            try:
                h, size, head = hashlib.sha256(), 0, b""
                while chunk := os.read(src, READ_CHUNK):
                    if len(head) < 512:
                        head += chunk[: 512 - len(head)]
                    h.update(chunk)
                    size += len(chunk)
                    view = memoryview(chunk)
                    while view:
                        view = view[os.write(dst, view):]
                os.fsync(dst)
                kind = type_problem(name, head, dst)
            finally:
                os.close(dst)
        finally:
            os.close(src)
        os.unlink(name, dir_fd=inc)
        try:
            safe = paths.validate_name(name)
        except FilesError:
            safe = None
        self._event("download.received", {"download_id": did, "person_id": person_id, "name": safe or "?",
                                          "size": size, "sha256": h.hexdigest(), "source": source})
        result = scan(self.cfg.scanner, self._host_path(person_id, did), self.cfg.scan_timeout_s, self.runner)
        if result.result == "infected":
            verdict = "infected"
        elif safe is None:
            verdict = "name"
        elif kind is not None:
            verdict = kind
        else:
            verdict = result.result
        rec = Held(id=did, person_id=person_id, name=safe or f"download-{did[3:11]}", size=size, sha256=h.hexdigest(),
                   verdict=verdict, reason=_reason(verdict, result.detail), received_at=iso(self.files.clock()) or "",
                   waits=verdict == "unscanned" and result.missing)
        self._save(held, rec)
        if rec.waiting:
            self._deliver(rec, held, via="scan")
            return
        self._tell_held(rec, result.result)

    def _tell_held(self, rec: Held, scanned: str) -> None:
        severity = "critical" if rec.verdict == "infected" else "warning"
        self._event("download.quarantined", {
            "download_id": rec.id, "person_id": rec.person_id, "name": rec.name, "display_name": display_name(rec.name),
            "size": rec.size, "sha256": rec.sha256, "verdict": rec.verdict, "reason": rec.reason, "scan": scanned,
            "severity": severity}, severity)
        # Its person hears it too, after the owners' alert: an owner who got that alert gets no second line.
        self._event("download.held", {"download_id": rec.id, "person_id": rec.person_id, "message": rec.message})

    def no_home(self, person_id: str) -> str | None:
        return no_home_reason(self.files.shares.current_role(person_id))

    def _host_path(self, person_id: str, did: str) -> Path:
        name = self.files.space_dir_name(person_id)
        return self.files.settings.root / SYSTEM_DIR / DOWNLOADS / name / HELD / f"{did}.bin"

    # ---- records -------------------------------------------------------------------------------
    @staticmethod
    def _save(held: int, rec: Held) -> None:
        tmp = f".{rec.id}.{secrets.token_hex(4)}.tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=held)
        with os.fdopen(fd, "w") as f:
            json.dump({k: v for k, v in asdict(rec).items() if v is not False}, f)
        os.rename(tmp, f"{rec.id}.json", src_dir_fd=held, dst_dir_fd=held)

    @staticmethod
    def _records(held: int, cls: type[Held] = Held) -> list:
        out = []
        for name in sorted(os.listdir(held)):
            if not name.endswith(".json") or not ID_RE.match(name[:-5]):
                continue
            try:
                fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=held)
                with os.fdopen(fd) as f:
                    out.append(cls(**json.load(f)))
            except (OSError, ValueError, TypeError):
                log.warning("unreadable quarantine record %s", name)
        return out

    def _find(self, download_id: str, folder: str = HELD, cls: type[Held] = Held) -> tuple[Held, str] | None:
        if not ID_RE.match(download_id or ""):
            return None
        for _pid, dir_name in self._people_dirs():
            with self.files._system(DOWNLOADS, dir_name) as top:
                held = _ensure_dir(top, folder, 0o700)
                try:
                    hit = [r for r in self._records(held, cls) if r.id == download_id]
                finally:
                    os.close(held)
            if hit:
                return hit[0], dir_name
        return None

    # ---- leaving quarantine --------------------------------------------------------------------
    def _deliver(self, rec: Held, held: int, *, via: str, action_id: str | None = None, quiet: bool = False) -> str | None:
        """Move the file into Home/Downloads (never over another file). Returns its path, or None
        when Files has no room (quiet: the record waits for the next pass) or the person has no Files."""
        root = Root("home", rec.person_id)
        scanned = "unscanned" if rec.waits else "clean"
        if reason := self.no_home(rec.person_id):
            if via == "approval":
                raise FilesError(409, "conflict", NO_RELEASE, reason=NO_HOME)
            rec.verdict, rec.reason = NO_HOME, reason
            self._save(held, rec)
            self._tell_held(rec, scanned)
            return None
        if rec.verdict == NO_HOME:  # they have one now, and an owner approved it: what the check said counts again
            rec.verdict = scanned
        with self.files._lock:
            try:
                self.files.check_space(root, rec.size)
            except FilesError as exc:
                if not quiet and via == "approval":
                    raise
                tell = not rec.told_full
                if tell or rec.reason != exc.message:
                    rec.reason, rec.told_full = exc.message, True
                    self._save(held, rec)  # before the line: a restarted hub does not say it again
                if tell:
                    self._event("download.waiting", {"download_id": rec.id, "person_id": rec.person_id, "message": rec.message})
                return None
            with self.files._space(root) as space:
                dest = _ensure_dir(space, DEST)
                try:
                    for final in _candidates(rec.name):
                        try:
                            os.link(f"{rec.id}.bin", final, src_dir_fd=held, dst_dir_fd=dest)
                            break
                        except FileExistsError:
                            continue
                    else:
                        raise FilesError(409, "conflict", "Downloads has too many files with this name", reason="exists")
                    os.unlink(f"{rec.id}.bin", dir_fd=held)
                    os.fsync(dest)
                finally:
                    os.close(dest)
        path = paths.join((DEST, final))
        self.files.reindex(root, (DEST, final), depth=0, known_hash="sha256:" + rec.sha256)
        self._remember(rec, path)  # before the held record goes: the hub always knows one of the two
        os.unlink(f"{rec.id}.json", dir_fd=held)
        self._event("download.delivered", {
            "download_id": rec.id, "person_id": rec.person_id, "name": final, "display_name": display_name(final),
            "root": root.id, "path": path,
            "size": rec.size, "sha256": rec.sha256, "via": via, "verdict": rec.verdict,
            "message": f"Saved to {paths.join((DEST, display_name(final)))} in your Files." + (f" {NOT_CHECKED}" if rec.verdict == "unscanned" else ""),
            **({"action_id": action_id} if action_id else {}),
        })
        return path

    def _remember(self, rec: Held, path: str | None) -> None:
        """Keep where a download went for a day; older ones of this person are forgotten here. The file already moved, so
        a failure is logged, not raised."""
        now = self.files.clock()
        try:
            row = self.files.index.rows(Root("home", rec.person_id).id, [path]).get(path) if path else None
            left_rec = Left(**{**asdict(rec), "waits": False, "told_full": False, "name": path.rsplit("/", 1)[-1] if path else rec.name},
                            left_at=now.isoformat(), path=path, file_id=row.file_id if row else None)
            with self.files._system(DOWNLOADS, self.files.space_dir_name(rec.person_id), LEFT) as left:
                for old in self._records(left, Left):
                    if not self._remembered(old, now):
                        os.unlink(f"{old.id}.json", dir_fd=left)
                self._save(left, left_rec)
        except Exception:
            log.exception("could not remember where a download went")

    @staticmethod
    def _remembered(rec: Left, now: datetime) -> bool:
        return now - datetime.fromisoformat(rec.left_at) < REMEMBER

    def _event(self, name: str, payload: dict, severity: str = "info") -> None:
        self.gw.events.publish_event("files", name, payload, severity=severity,
                                     resource={"kind": "download", "id": payload.get("download_id") or "downloads"})

    # ---- API -----------------------------------------------------------------------------------
    def list(self, p: Principal) -> list[dict]:
        out = []
        for pid, dir_name in self._people_dirs():
            if not (p.is_owner or pid == p.id):
                continue
            with self.files._system(DOWNLOADS, dir_name) as top:
                held = _ensure_dir(top, HELD, 0o700)
                try:
                    out += [r.public(p.is_owner) for r in self._records(held)]
                finally:
                    os.close(held)
        return sorted(out, key=lambda r: r["received_at"])

    def get(self, p: Principal, download_id: str) -> Held:
        found = self._find(download_id)
        if found is None or not (p.is_owner or found[0].person_id == p.id):
            raise not_found("no such held download")
        return found[0]

    def where(self, p: Principal, download_id: str) -> dict:
        """Where a download is now: held, waiting for room, in Files with its place, or gone. For its person or an owner."""
        found = self._find(download_id) or self._find(download_id, LEFT, Left)
        if found is None or not (p.is_owner or found[0].person_id == p.id):
            raise not_found("no such download")
        rec = found[0]
        out = {**rec.public(p.is_owner), "root": None, "path": None}
        if isinstance(rec, Left):
            if not self._remembered(rec, self.files.clock()):
                raise not_found("no such download")
            there = self._still_there(rec)
            whose = "your" if rec.person_id == p.id else "their"
            out.update(state="in_files" if there else "gone", path=rec.path if there else None,
                       root=Root("home", rec.person_id).id if there else None,
                       message=f"{display_name(rec.name)} is in {whose} Files, under {DEST}." if there else GONE)
        return out

    def _still_there(self, rec: Left) -> bool:
        """The same file is still in the place it was put (moved, renamed, deleted or another file there: no)."""
        if rec.path is None:
            return False
        root, parts = Root("home", rec.person_id), paths.split_path(rec.path)
        self.files.reindex(root, parts, depth=0)
        try:
            with self.files._space(root) as space, paths.dir_at(space, parts[:-1]) as d:
                if not stat_mod.S_ISREG(paths.lstat_at(d, parts[-1]).st_mode):
                    return False
        except FilesError:
            return False
        row = self.files.index.rows(root.id, [rec.path]).get(rec.path)
        return rec.file_id is None or row is None or row.file_id == rec.file_id

    def discard(self, p: Principal, download_id: str) -> dict:
        """Delete a held file for good: its owner (the person who downloaded it) or an owner."""
        with self._lock:
            rec = self.get(p, download_id)
            self._remember(rec, None)
            with self.files._system(DOWNLOADS, self.files.space_dir_name(rec.person_id), HELD) as held:
                for suffix in (".bin", ".json"):
                    try:
                        os.unlink(rec.id + suffix, dir_fd=held)
                    except FileNotFoundError:
                        pass
        self.gw.events.publish_event("files", "download.discarded", {
            "download_id": rec.id, "person_id": rec.person_id, "name": rec.name, "sha256": rec.sha256,
            "verdict": rec.verdict}, principal=p.as_dict(), resource={"kind": "download", "id": rec.id})
        return {"id": rec.id, "state": "discarded"}

    # ---- files.download.release (owner-approved) -----------------------------------------------
    def check_release(self, action) -> str | None:
        found = self._find(str(action.params.get("download_id")))
        if found is None:
            return "the download was already released or discarded"
        if found[0].verdict != action.params.get("verdict"):
            return "the download's scan result changed; ask again"
        return NO_RELEASE if self.no_home(found[0].person_id) else None

    def run_release(self, action, finish: Callable[[ExecResult], None]) -> None:
        with self._lock:
            problem = self.check_release(action)
            if problem:
                finish(ExecResult("failed", problem))
                return
            rec, dir_name = self._find(action.params["download_id"])
            try:
                with self.files._system(DOWNLOADS, dir_name, HELD) as held:
                    path = self._deliver(rec, held, via="approval", action_id=action.id)
            except FilesError as exc:
                finish(ExecResult("failed", f"the file stays in quarantine: {exc.message}"))
                return
        finish(ExecResult("succeeded", f"moved to {path} in the person's Files"))
