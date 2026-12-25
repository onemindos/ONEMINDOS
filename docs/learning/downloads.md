<!-- SPDX-License-Identifier: Apache-2.0 -->
# How a download reaches your Files

Build step: WO-98, issue #693. Code: `core/onemind_core/files/downloads.py` and `core/onemind_core/identity/screenpeople.py`.

1. **The browser saves.** On the box's screen Chromium writes a file as `name.crdownload` and gives it its real name when it is complete. The folder, `/data/onemind/screen-downloads`, is outside Files, so nothing there shows up in Files or in an app.
2. **The hub looks,** about once a second. It skips unfinished files and names that start with a dot (helper files), and takes a file that has not changed for one second.
3. **Whose is it?** The file system keeps the moment a file was finished (its *ctime*, the time of its last change, which the final rename sets). The hub keeps the start and the end of every sign-in at the screen. The file goes to the person whose session was open at that moment, also when they have signed out since. People are counted, not sign-ins: somebody signed in twice is still one person. If nobody was signed in then, or more than one person, nothing proves whose it is. Then nobody gets it: it stays in the folder, unread, and the audit log says so once (`files.download.unclaimed`). The owners get one Inbox line without the file's name, at most one an hour. No owner gets the file. The hub remembers which files these are, over a restart too, so it does not ask or say it again.
4. **The check.** The hub moves the file into quarantine, a folder only the hub can read. It looks at the first bytes and the name: a program, a packed file or a name Files refuses is held. Then it asks the virus scanner, ClamAV, if the box has one.

| The virus check | A document | A program or a packed file |
|---|---|---|
| clean | goes to Files | held |
| found something | held | held |
| the scanner is there but failed | held | held |
| there is no scanner on this box | goes to Files, marked "Not checked for viruses." | held |

5. **It arrives** in the person's Files, under Downloads, never over another file. A held file leaves only when an owner approves it. Somebody whose role has no Files of their own (a guest) gets nothing delivered: the file stays held, the owners get their alert, and a release is refused until that person has Files.
6. **The person hears about it.** Each step has one line in their Inbox: the file arrived, it is held and why, or Files is full and it waits (once per download). The line leads to `/files/downloads/{id}`, and that page asks the hub with the reader's own rights. The owners get their alert for a held file; an owner who downloaded it gets that alert and no second line. Names are shown by `core/onemind_core/files/displayname.py`: a mark that turns the reading direction appears as `[mark]`, and a long name is shortened in the middle. The record and the audit log keep the real name.
   On the dashboard and the box's screen the same step shows as a message: "Open" goes to the file, "Show" to its folder with the file marked, and "What now?" to its card on Held downloads. The page asks the hub for the place and the words, so a message never points at a file it only read about. More than three files within ten seconds make one message (`dashboard/src/data/useDownloadToasts.ts`).
7. **Where is it now?** `GET /v1/files/downloads/{id}` or `onemind files downloads show ID` answers: held, waiting for room, in Files with its place, or gone. The hub remembers this for one day after the file left quarantine.

**Why a file nobody checked is let through.** ClamAV is not in the image: its manual asks for about 3 GB of memory. Without it every document waited for an owner who knew no more about the file than its reader. Nothing on the box runs a document, but a Windows computer that opens it from Files could be harmed. That is why the words "Not checked for viruses." stay with it, and why it is never called clean.
