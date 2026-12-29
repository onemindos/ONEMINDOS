<!-- SPDX-License-Identifier: Apache-2.0 -->
# OneMind sync core

The part of the sync engine that decides what happens to a file when a computer and the box differ, with a proof that no decision loses a version somebody saved. It only decides: it reads no disk, uses no network and saves nothing. It also has the loss test that the engine must pass before any of it may write into a folder. Nothing in the repo uses it yet; the parts that do come in later steps ([DESIGN.md](DESIGN.md), section 7). Refs #700.

## The table (`src/compare.rs`)

For each path the engine compares three things by content: what both sides had after the last sync ("remembered"), what this computer has now ("here"), and what the box has now ("hub"). The first row that fits wins. Clocks decide nothing.

| # | When | What happens |
|---|---|---|
| 1 | One side is not known yet (unreadable, busy, no hash yet) | Wait |
| 2 | One side is a link, a device or the like | Park it: leave it alone and list it |
| 3 | Both sides are the same | Nothing to do; remember it |
| 4 | A file on one side, a folder on the other | Park it |
| 5a | Two different files, only the hub's changed | Download it over the old one |
| 5b | Two different files, only the one here changed | Upload it over the old one |
| 5c | Two different files, both changed | Keep both |
| 6 | Gone here, a file on the hub | Unchanged since the last sync: delete it on the hub. Otherwise download it |
| 7 | A file here, gone on the hub | Unchanged since the last sync: set it aside here. Otherwise upload it |
| 8 | Gone here, a folder on the hub | It was synced before: remove it on the hub once empty. Otherwise make it here |
| 9 | A folder here, gone on the hub | It was synced before: remove it here once empty. Otherwise make it on the hub |

**Keep both** first forgets what was remembered for the path, and only then renames the file here to its conflict name. The next look uploads the renamed file and downloads the hub's. If the forgetting came second, an edit on the hub back to the old content would look like "deleted here" and be removed.

**Nothing remembered means nothing is deleted.** A first sync, or a lost memory, can only add files.

## The other rules

- **Paths (`path.rs`).** `RelPath` follows the hub's rules, but refuses a bad path where the hub tidies it: no root, no empty part (`a//b`, `/a`, `a/`), no `.` or `..`, no `/`, `\`, NUL or control character in a name, no name of only spaces, no private-use character (all three Unicode ranges), at most 255 bytes a name and 4096 in all. `.onemind-sync` at the root is the engine's own folder and is refused.
- **Characters Unicode has not assigned yet** are left to the hub, because that list grows with every Unicode version. The hub answers such a path with 422 `invalid_path`. The hub client must report that as **refused** and list the file. It must never read it as "absent", which could turn into a deletion.
- **Conflict names (`conflict.rs`).** `report.docx` becomes `report (conflict, Kitchen Mac, 2026-12-25 14.03).docx`, then ` 2`, ` 3` if that name is taken. A long name loses the end of its stem, never its ending. If the ending alone leaves no room, there is no name and the caller parks the file, before it forgets anything.
- **The brake (`brake.rs`).** All deletions of a round wait for a person when, within ten minutes, they reach 100 files, or 10 files that are more than a quarter of what is remembered, or everything (from two files on), or when one is only missing from a list. A moved file does not count. Copies always go on.

## The proof (`tests/never_lost.rs`)

Random small trees of files and folders, with a random remembered state, are run through the table until nothing changes, also with the hub's file changed in the middle of "keep both". Both sides must end the same, every changed file must be on both, and a file deleted on one side and untouched on the other must be gone. Two deliberately broken versions (newest wins; forgetting left out) must fail it.

```
cd sync-core && cargo test --locked
```

A failure proptest finds is saved beside the test, in a file that ends in `.proptest-regressions`, and tried first on every later run. Commit it.

## The three interfaces (`src/world.rs`)

The engine will see the box (`Hub`), the synced folder (`Folder`) and what it remembers (`Memory`) only through these, so the same engine code runs in the loss test and on a real disk. Every changing call names what it expects to find. If something else is there, the call says so and changes nothing.

## The loss test (`tests/loss.rs`, `tests/support/`)

One pretend box and two pretend computers. People save, change, delete and move files on all three, also between any two calls of the engine and in the very last instant before it moves a file. Then a day goes by, everybody is connected, rounds run until nothing changes, and the judge compares what people did with what is there:

- **Lost:** a save that nobody who had it in front of them changed or deleted is not a normal file on every machine. Found only in the kept folder, the Trash or an old version counts as lost.
- **Returned:** a deleted file is there again, and nobody put it there. Two cases are no fault: the same content was put there twice and whoever deleted it had not heard of both, and a conflict copy that was renamed back and clashed again.
- **Apart, restless:** the machines do not end with the same files, or the rounds never come to rest.
- **Out of bounds:** a call for the engine's own folder in any spelling, a change on another box, or a change after the engine was told that it is signed out.

A path may stay different only where the design parks it: names this disk sees as one, the engine's own folder, a file against a folder, or a clash with no free name.

**There is no engine yet.** `support/rough.rs` is a rough one with switches. Each switch is one fault (the newest wins; only size and time are compared; no second look before replacing; "missing" means deleted; no brake; two copies that go together vouch for each other; a deletion that is never passed on; an unreadable folder or a missing disk taken for an empty one), and the judge must catch each. With every switch off, thousands of random stories must raise no alarm.

**To plug in an engine,** implement `support::Engine` for it and pass it on: `must_hold(&story, &|| Box::new(MyEngine::new()))`. A failure prints the shortest story that shows it.

**The named accidents** (`support/accidents.rs`) are fixed stories that take any engine: `for (name, accident) in accidents::ALL { accident(&make) }`. The rough engine passes 20 of the 22, which shows that they raise no false alarm. **No engine has passed these two yet:** "the engine's own folder in capitals" and "an older backup, ahead". The real engine has to pass all of them.

**The contract** (`support/contract.rs`) is one list of checks for each interface. The pretend box, folder and memory pass it here. The real ones must pass the same list; that is how we know the pretend world tells the truth.

**Every night** `ci-sync-core` plays 20,000 random stories on Linux. A story that fails is kept as the download `proptest-regressions`.

## Crates and licences

No dependencies. For tests only: [`proptest`](https://crates.io/crates/proptest) 1.12.0, MIT or Apache-2.0. This crate is Apache-2.0.
