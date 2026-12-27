# OneMind sync engine · design for version 1

Written December 25, 2026 by Legacy AI. Code read at `origin/main` commit `1b652841e`. "Read" means read in code, not run. Paths that start with `files/` or `routers/` are under `core/onemind_core/`.

**Why now.** Zeus, December 25: "we need to create the rust engine that give us the sync". That answers issue #1912 (our own engine, one shared Rust core) for now. Rust for the shared core is already the language rule (D-049, `docs/DECISIONS.md:459-464`). D-049 leaves new dependencies and CI changes to a separate yes, so his sentence should be written down as its own decision.

**The one promise.** The engine may be slow, may stop, may ask. It never loses a version of a file that somebody saved.

## 1. What already exists

- No sync engine: `sync-core/` is not on main, and pull request #1029 (its draft) changes no files.
- Pull request #1299 is about app records such as reminders, not files. Its hub half is on main (`core/onemind_core/sync/`, `docs/design/SYNC.md`). It helps here only as a pattern: keep both, never overwrite.
- The desktop app is Rust and pins the box's certificate (`desktop/src-tauri/src/join.rs:127-178`). `desktop-mac/core-ffi` proves a Rust library can be linked into the Mac Finder extension.
- The lab hub answers the change feed today (read with GET, both roots, revision 0). Nothing was written to it.

## 2. What the hub offers a sync client

| Need | Today | Where | Enough? |
|---|---|---|---|
| What changed since last time | `GET /v1/sync/changes`: stable ids, revision, hash, deletions kept 30 days, 410 when too old | `routers/sync.py:226-236`, `files/index.py:372-402`, `files/settings.py` | Yes, with the traps below |
| Download | `GET /v1/files/download`, resumable | `routers/files.py:433-437`, `:256-298` | Yes; the client checks the hash itself |
| Upload only what is missing | `POST /v1/sync/chunks/missing`, `PUT /v1/sync/chunks/{hash}` | `routers/sync.py:238-262` | Yes |
| Replace only the version I saw | `POST /v1/sync/commit` with `base_revision`, 412 when stale | `routers/sync.py:264-277`, `files/transfer.py:273-318` | Almost: gap 2 |
| New folder | `POST /v1/files/ops`, `mkdir` | `routers/files.py:447-452` | Yes |
| Which box is this | `GET /v1/instance`, `hub_node_id` | `routers/instance.py:90-96` | Yes |
| "Something changed" signal | `sync.root_changed` on `/v1/events` | `eventstream.py:473-480` | Yes; version 1 asks on a timer |

Traps a client must know (all read):
- `hash` is null until the hub has read the file (`routers/sync.py:78`). Null means "not known yet", never "different".
- A moved file appears only under its new path, with its old id. The client must follow ids, or the old path stays behind.
- A revision can move while the content stays the same, for example when the hash is filled in later (`files/index.py:248-268`). Compare content, then send the newest revision.

**What the hub lacks**
1. **A delete that names what it deletes.** `trash` takes only a path (`routers/files.py:107-110`, `files/service.py:581-616`). An edit made a moment earlier goes with it, and so does everything inside a folder. WO-31.
2. **A commit that cannot step on an outside edit.** The revision is checked, then the whole file is joined, then it replaces what is there with no second look (`files/transfer.py:295-306`, `:320-346`). Sync, Files and WebDAV each make their own `FilesService`, and the lock belongs to each one (`routers/sync.py:219`, `routers/files.py:339`, `files/webdav.py:138`, `files/service.py:89`), so they do not wait for each other. Samba uses no lock of ours. WO-32.
3. **A sign-in that can only sync.** Sending chunks and committing need the owner's full rights (`routers/sync.py:45-48`), and a test holds that (`core/tests/test_family_files_photos.py:160-182`). So version 1 is for the owner, with the desktop app's own sign-in.
4. **Speed.** One sign-in gets 20 requests a second (`core/onemind_core/guard.py:106-108`, `:211-218`) and a chunk averages 64 KiB, so about 1.3 MB/s at best, shared with that sign-in's screens. 2 GB takes 25 minutes or more. Safe, but slow.
5. **A way back to an old sync version.** The hub keeps ten and lists them; no route returns one. So the engine never counts "the hub kept it" as saved.
6. **A mark that the box was restored.** An old backup brings old revision numbers back; the feed notices only while its number is lower than the client's (`files/index.py:388`).
7. **A brake.** If the Files folder is empty because its disk is missing, the hub makes a new empty one (`files/service.py:146-157`) and its feed can report everything as deleted.
8. Renaming by a person waits for owner approval (`routers/files.py:453-462`), so the engine never asks for a rename: it adds the new path, then deletes the old one. The content is already on the hub, so nothing is sent twice.

## 3. Version 1 does, and does not

**Does:** keep one new folder on a Mac or Linux computer the same as one space on the hub (My files, or Shared), both ways, at home, for the owner. Files and folders. It resumes after a break, survives a crash, keeps both versions of a clash, and shows what is waiting, held or skipped.

**Does not:** Windows; phones; Finder or Explorer integration; choosing subfolders; syncing while away; Desktop, Documents or a photo library; several people; links, permissions, tags or modified times (a skipped thing is listed, never silently dropped). It never updates or removes a program, and it never talks to anything but the paired box.

## 4. The rules that protect files

1. **Compare by content, three ways:** what this computer has, what the hub has, what both had last time. Time and size may only save a re-read, never decide a winner. Clocks decide nothing.
2. **An edit beats a delete,** in both directions.
3. **Both edited: keep both.** The hub's version keeps the name. This computer's version becomes `name (conflict, <device>, <date and time>).ext`, a normal file that syncs everywhere.
4. **Nothing remembered means nothing can be deleted.** A first sync, a lost or damaged memory, another folder or another box can only add files and keep both.
5. **"Missing" is not "deleted".** Only a deletion the hub states, or a complete scan of a folder that is certainly the right one, counts. A folder that could not be read, a busy file or a null hash means wait.
6. **Mass-delete brake, both directions.** All deletions stop, and copying goes on, when within 10 minutes they reach 100 files, or 10 files that are more than a quarter of everything, or all files. A file whose content now sits at another path does not count (a move). The person sees the exact list and answers "delete these" or "bring them back"; the answer covers that list only.
7. **Copies first, deletions last,** and each step looks again right before it acts. If the thing changed since it was looked at, the step is dropped and planned again.
8. **The engine has no code that erases a person's bytes.** On the computer a replaced or deleted file moves to `.onemind-sync/kept/` inside the folder. On the hub it goes to the Trash (30 days). Version 1 never empties `kept/`; it shows its size.
9. **Never leave the folder, never follow a link.** Every step walks from an open handle of the root, one name at a time, links refused. Other disks mounted inside are skipped. `.onemind-sync` never syncs.
10. **The folder must prove it is itself.** It holds a marker made at setup. No marker, another marker or an empty mount: stop, delete nothing.
11. **Crash-safe.** A download is written aside, checked against its hash and put in place in one step. What the engine remembers is saved in one transaction, after the fact, never before. A crash at any point leads to the same end.
12. **A revoked sign-in stops everything at once.** On 401 or 403: no upload, no delete, no local change, until the person signs in again. The files stay where they are. Another box answering (certificate or box id) is the same stop.
13. **Names that would collide on this computer** (capitals only, or two spellings of one accent) are parked and listed. The second never overwrites the first.
14. **When in doubt, stop and say so.** No setting switches rules 2 to 12 off.

## 5. The crate

`sync-core/`, Apache-2.0, `#![forbid(unsafe_code)]`, toolchain 1.99.1 like the desktop app, its own `Cargo.lock` and its own GitHub check on Linux and Mac machines.

| Part | What | Order |
|---|---|---|
| `path`, `compare`, `conflict`, `brake` | Pure rules, no files, no network, no dependencies | WO-30 |
| `world` | Three small interfaces: `Hub`, `Folder`, `Memory` | WO-33 |
| `tests/support` | A pretend hub, folder and people, and the loss checker | WO-33 |
| `engine` | One round: read, compare, brake, copy, delete, remember | WO-34 |
| `memory` | The remembered state in SQLite | WO-35 |
| `chunk`, `hub_http` | The real hub over the app's pinned connection | WO-36 |
| `folder_real` | The real disk | WO-37 |

The engine sees only the three interfaces. So the same engine code runs in the loss test and on a real disk. It is plain, blocking code on its own thread, which also suits Swift and Kotlin later.

**Third-party crates** (checked on crates.io and GitHub on December 25, 2026; none archived; each release at least two weeks old, the repo's rule):

| Crate | For | Licence |
|---|---|---|
| `proptest` 1.12.0 (tests only) | Random stories | MIT or Apache-2.0 |
| `rusqlite` 0.43.0, `bundled` | State | MIT; SQLite itself is public domain |
| `rustix` 1.1.6, `fs` | Handle-based file calls, one-step swap | Apache-2.0 or MIT |
| `unicode-normalization` 0.1.26 | Two spellings of one name | MIT or Apache-2.0, and Unicode-3.0 |
| `sha2` 0.10.9, `reqwest` 0.13.5, `tokio` 1.54.1, `serde_json` 1.0.154 | Same versions as the desktop app | MIT, or MIT or Apache-2.0 |
| `serde` | See WO-36: the desktop's 1.0.229 was withdrawn from crates.io | MIT or Apache-2.0 |
| `tempfile` 3.27.0 (tests only) | Throwaway folders | MIT or Apache-2.0 |

Not used: a ready-made chunker. The hub cuts with its own table (`files/transfer.py:68-92`), so a library would cut elsewhere and share nothing; ours is about 30 lines. Issue #700 named one; this replaces that line.

## 6. The loss test

**What counts as a loss.** Every save in the test has content of its own. A save may disappear only if somebody who had it in front of them then changed or deleted it. Every other save must be a normal file on every machine at the end, under its name or as a conflict copy. Found only in `kept/`, the Trash or the hub's old versions counts as lost.

**It also fails when** the machines do not end the same, a deleted file comes back, anything changes after a revoked sign-in, or a step touches a path outside the folder.

**It must be able to fail.** Broken engines (newest time wins; time and size only; no second look; "missing" means deleted) run first, and each must be caught.

| Level | What runs | Where | Opens |
|---|---|---|---|
| 1 | Random stories and named accidents, all pretend, a crash at every step | GitHub, every pull request; longer every night | WO-37 may be merged (first code that writes files) |
| 2 | The same on real disks in throwaway folders, and the real gateway; the process killed at random | GitHub, Linux and Mac | A run on lab machines |
| 3 | Two real computers and a lab box, made-up files, 24 hours: 2 GB copy, network pulled, power cut, disk unplugged, box restored from an older backup | The lab | A person's own folder, after Zeus's yes |

**Pass mark at every level: zero lost, zero returned, all the same.** One loss closes the gate until the story that caused it is a permanent test.

**Known limits, written down and shown:** an app that keeps an old file open and goes on writing after it was replaced writes into the copy in `kept/`; a program that saves several files as one unit (a photo library, a running database) can be copied between two of its saves. Such folders are not offered.

## 7. Order of work

| Order | What | Needs | Can run beside |
|---|---|---|---|
| WO-30 | The crate, the compare, the brake, the proof (Rust) | nothing | WO-31 |
| WO-31 | Hub: delete only what the client saw (Python) | nothing | WO-30 |
| WO-32 | Hub: a commit never steps on an outside edit (Python) | WO-31, same files | WO-30, WO-33 |
| WO-33 | The loss test (Rust) | WO-30 | WO-31, WO-32 |
| WO-34 | The engine's round, passes level 1 (Rust) | WO-33 | WO-35, WO-36 |
| WO-35 | What the engine remembers (Rust) | WO-33 | WO-34, WO-36 |
| WO-36 | Talking to the real hub (Rust) | WO-31, WO-32, WO-33 | WO-34, WO-35 |
| WO-37 | The real folder, throwaway folders only (Rust) | WO-34 | WO-35, WO-36 |

Tonight: WO-30 and WO-31, two agents. Three at most later. The Rust orders share `Cargo.toml`, `Cargo.lock` and `lib.rs`: the second to merge takes main's versions and adds its own lines.

**Written once these are in,** because each leans on their final code: the runner that joins the parts and passes level 2; the lab kit for level 3; the switch, status and held list in the desktop app and `onemind sync status`; a sign-in that can only sync, then family members; bringing back an old version; a restore mark on the hub; instant watching; choosing subfolders; Finder (#708), Android (#711), Windows.
