# Audit: Files, Photos and Library (daily-use check)

Scope: own file storage, sharing, quotas, send-to, office editing, the photo library, and the offline library. Read-only audit of the repo at the research worktree. Debian facts come from the shared Debian 13 index; licences from Debian's copyright files. Not legal advice (said once).

## The answer first

**Daily-use ready: ALMOST. Score 6.5 / 10.**

- Files is the strongest part (7.5): real storage, resumable upload, versions, trash, share links, WebDAV, SMB, sync index. It lacks the "everyday comfort" layer: search box, folder download, copy, multi-select, thumbnails in the file list.
- Photos is a good backup vault (6) but a thin viewer: a day grid, full view and a pin list. No albums, no search, no delete, no sharing from Photos.
- Library is a book manager (5.5), not a reader: it adds and removes Kiwix books through owner approval, then sends you to Kiwix. Good bundle, no reading inside OneMind.
- Mac Finder access is read-only on purpose today (File Provider refuses every write).

What stops it being "yes": a person cannot **find** a file or photo, cannot **take a whole folder**, and cannot **edit a document** without an extra opt-in container. Most fixes reuse Debian tools already in the image or one package away.

Terms: **gateway** = our Python server (`core/`); **WOPI** = the protocol an office editor uses to open files from a server; **ZIM** = one Kiwix book file; **thumbnailer** = a tool that makes a small preview picture.

## Works today (traced screen -> SDK/API -> gateway -> effect)

| Feature | Status | Trace (file:line) |
|---|---|---|
| Browse spaces (Home, Shared, grants), list, stat | Works, real data | `dashboard/src/pages/Files.tsx:70-84` -> `GET /v1/files/roots,list,stat` `core/onemind_core/routers/files.py:387-397` |
| Resumable upload (tus-style), cancel, overwrite | Works | `Files.tsx:215,239`; `routers/files.py:545`; CLI `cmd/onemind/cli/files_transfer.go:158` |
| Download with Range | Works | `routers/files.py:433`, `:263` |
| Preview: image under 10 MB, text excerpt, PDF inline | Works (no server thumbnail in list) | `Files.tsx:174-182`; `files/preview.py:10-15` |
| Thumbnails and photo details (libvips, exiftool, mediainfo in a sandbox) | Works, but only used by Photos views, not the Files list | `files/media.py:1-12`; `dashboard/src/files/api.ts:158`; `apps/photos/FilesPhotos.tsx:90-97`; `Files.tsx` has no thumbnail call |
| Folder, move, rename, trash, restore | Works; person rename goes to owner approval | `routers/files.py:447-468`; `:326-333` |
| Trash and restore (Home and Shared) | Works | `Files.tsx:350`; `routers/files.py:469` |
| File history (Snapper snapshots) and restore | Works | `files/versions.py:1`; `routers/files.py:439` |
| Share links (expiry, password, owner approval) | Works | `Files.tsx:312-345`; CLI `cmd/onemind/cli/files.go:193-262`; `routers/share_links.py` |
| Storage limits per person | Works (owner) | `pages/FilesQuotas.tsx`; `routers/files.py:475-479`; CLI `files.go:110-150` |
| Folder access for apps and AI agents (grants, owner decides) | Works | `Files.tsx:439-445`; `routers/files.py:491,528` |
| Held browser downloads (virus scan before they land) | Works | `files/downloads.py:12,87` (clamdscan) |
| App passwords for Finder/Explorer/calendar (WebDAV, CalDAV, CardDAV) | Works | `files/apppasswords.py`; `files/webdav.py`; `files/pim_dav.py`; CLI `files_transfer.go:371` |
| Windows/Mac network share (SMB) | Works (Debian samba in image) | `os/rootfs/packages/debian-common.txt:33-34`; `files/smb_trash.py` |
| Change feed / sync index (stable ids, hashes, inotify watcher) | Works; the backbone for a sync client | `files/index.py:1-24`; `files/watch.py:1-14` |
| Global search over file names, plus PDF text | Works in the OS search, not in the Files window | `search/providers.py:1-8,80-110` |
| Per-file "N of M backup copies" | Works | `Files.tsx:107-117` |
| Office editing (Collabora via WOPI) | Partly: only when the owner opts in to an HTTPS engine; Collabora ships as a Market app, not in the image | `files/office.py:1-40`; `files/wopi.py`; `Files.tsx:68-69,83`; `apps/collabora-code/README.md` |
| Phone: browse, download, send-to (share sheet), details, rename, share link | Works | `mobile/src/screens/FilesScreen.tsx:1-50`; `mobile/src/files/shareQueue.ts` |
| Phone photo backup (dedupe by hash, resumable, background) | Works with real data | `mobile/src/photos/engine.ts:2-3,149-163`; `routers/photos.py:169-340` |
| Photos day grid, full view, details, "safe in a checked backup" badge | Works | `dashboard/src/pages/Photos.tsx:13-20,144`; `routers/photos.py:203-260` |
| Photos "places" pins list | Partly: a list, no map | `Photos.tsx:181`; `routers/photos.py:260-290` |
| Photos "Folder albums" (folders in Files treated as albums) | Partly: browse only | `apps/photos/FilesPhotos.tsx:68-75` |
| Mac Finder integration (File Provider) | Partly: read-only, change feed is a stub | `desktop-mac/FileProvider/FileProviderExtension.swift:4,67-92`; `FolderEnumerator.swift:3,9` |
| Offline library: add/remove Kiwix books, packs, size preview, owner approval | Works | `dashboard/src/pages/Library.tsx:1-5`; `routers/content.py` |
| Offline Knowledge bundle (Kiwix, maps, Ollama, Library Chat with citations) | Works on verified tier; Kolibri blocked by upstream CVEs | `apps/_bundles/offline-knowledge/bundle.json`; its README "What is in it" |

## What people expect (reference products)

- **Files:** Nextcloud Files, Google Drive, Synology Drive. Daily habits: search box, thumbnails, drag a folder out as a zip, copy/duplicate, select many, "recent" and "starred", a desktop sync client, edit documents in the browser, comment/preview on a link page.
- **Photos:** Google Photos, Apple Photos, Immich. Habits: search ("beach 2023"), people and albums, map view, delete/archive, share an album, memories, video playback, RAW and HEIC viewing.
- **Library:** Kiwix reader, Calibre-Web, Kolibri. Habits: search inside the books, reading history and bookmarks, books for e-readers, one screen for the whole collection.

## Gaps

Sizes: S under a day, M a few days, L a week or more. Package = Debian 13 (trixie), checked in the index; "(in image)" = already in `os/rootfs/packages`.

| # | Gap | Why it matters daily | Size | Debian package or engine | Front-end work | Back-end work |
|---|---|---|---|---|---|---|
| 1 | No search box in Files; search is name-only (plus PDF text) | You cannot find a file by what is inside | M | recoll 1.43.0-1 (main, GPL-2.0+; python3-recoll 1.43.0-1), or xapian via python3-xapian 1.4.29-1; poppler-utils (in image) for PDF text | Search field and results list in Files, hit highlights | Index text of docs (office via libreoffice-core 4:25.2.3-2 is 117 MB: heavy; use recoll filters instead), feed the existing provider |
| 2 | No thumbnails in the Files list (only Photos uses them) | A grid of photos or PDFs is unusable as a list of names | S | libvips-tools 8.16.1 (in image) already serves `/v1/files/thumbnail`; add ffmpegthumbnailer 2.2.3-2 for video, poppler-utils for PDF first page | Call thumbnail in list rows, lazy load | Extend `media.py` `THUMB_EXT/VIDEO_EXT` to video poster and PDF page |
| 3 | No "download folder as zip" and no multi-select | Taking a trip folder or sending 40 files is one by one | M | zip 3.0-15 or Python `zipfile` stream; libarchive-tools 3.7.4-4 for 7z/tar | Checkboxes, bulk bar (trash, move, download) | New streamed archive route, size cap, quota-aware |
| 4 | No copy / duplicate operation (only move, rename, trash) | "Make a copy" is a daily action | S | Python `shutil` (reflink copy on Btrfs, which storage already uses via Snapper); coreutils `cp --reflink` | "Copy to..." menu | New `CopyOp` beside `MoveOp` at `routers/files.py:87-123`, quota check |
| 5 | Documents need an opt-in external office engine; none in the image | "Open this docx" fails on a fresh box | L | libreoffice-core 4:25.2.3-2+deb13u9 (main, MPL-2.0, 117 MB) via a Collabora-style WOPI host; Collabora CODE exists as Market app `apps/collabora-code` | Open-in-editor button already exists (`Files.tsx:68`); add first-run "Install editor" | Ship one approved office app and default the origin; decide between LibreOffice headless convert-to-pdf for preview only (S) and full editing (L) |
| 6 | Mac Finder cannot write or follow changes | Finder is where Mac users live | L | Debian cannot help (Apple API); reuse our sync index `files/index.py` revisions; alt: SMB or WebDAV (already served) | Swift: implement create/modify/delete and real change enumerator | Use `/v1/files/changes` feed (exists in index; confirm route) |
| 7 | No desktop/phone folder-sync client | Drive/Nextcloud users expect a synced folder | L | nextcloud-desktop 3.16.7-1 (main) only if we speak Nextcloud WebDAV (we serve WebDAV already); syncthing 1.29.5 (main, MPL-2.0) as a no-code peer sync option; our own client on the index feed | Settings screen "Sync a folder to this box" | Pick one: our feed, WebDAV, or Syncthing; owner approval and quota rules |
| 8 | Photos: no search, albums, delete or share | Cannot find or tidy photos | L | digikam 4:8.6.0-1 is a desktop app (tags, faces) not a library; exiv2 0.28.5 / exiftool (in image) for tags and dates; sqlite3 for an own index | Album tab, search, select and delete, share album link | New album tables, `DELETE` and album routes in `routers/photos.py`, reuse share-link code |
| 9 | Photos: no map, no face grouping, no memories | The "wow" features | L | Map: our own offline map tiles (planet tiles already on the box). Faces: python3-face-recognition and python3-dlib are NOT in Debian 13. Look at the Market app `apps/immich` or `apps/photoprism` for these | Map view of existing pins, then optional face UI | Pins route exists (`routers/photos.py:260`); faces are a separate model decision |
| 10 | Photos: HEIC/RAW/video thumbnails and playback | iPhone photos are HEIC | M | libheif1 1.23.6-2 (LGPL-3+, main), heif-thumbnailer 1.23.6-2; dcraw 9.28-8 for RAW; ffmpeg 7:7.1.5-0 (patent-encumbered codecs: H.264/HEVC, check shipping rules) | Video player in viewer | Confirm libvips has HEIF support (needs libheif1); add video poster |
| 11 | Duplicate finder and "free up space" | Phones backup dupes; disks fill | S | rdfind 1.6.0-1 (GPL-2), fdupes 1:2.3.2-1, rmlint 2.10.2-0.2; we already store sha256 in `files_index.hash` so no tool is even needed for exact dupes | "Duplicates" report, owner approves delete | One SQL query on the index, then trash op |
| 12 | OCR for scanned documents | Receipts and letters become searchable | M | ocrmypdf 16.7.0+dfsg1-3 (MPL-2.0), tesseract-ocr 5.5.0-1 (Apache-2.0), tesseract-ocr-eng 1:4.1.0-2 | "Make searchable" action | Background job on upload, writes a sidecar or new PDF; feeds gap 1 |
| 13 | Scanner and camera import | Paper to box | S-M | sane-utils 1.3.1-3, simple-scan 46.0-2 (desktop), gphoto2 2.5.28-3 | Import button on the desktop | Folder-watch target into Files |
| 14 | Library: no reading or in-book search inside OneMind | You leave the app to read | M | kiwix-tools 3.7.0-1.1 (kiwix-serve, GPL-3.0 per `apps/kiwix`; Debian licence file not fetched, UNVERIFIED) already runs as app; Xapian index is inside each ZIM | Embed reader and search box in `/library` | Proxy search to Kiwix; "bookmarks" in our DB |
| 15 | Library: Kolibri courses blocked; no e-book shelf | Learning content | M | None needed for Calibre in Debian check: not queried, UNVERIFIED | Shelf screen | Wait for fixed Kolibri image or add an e-book app |
| 16 | Photos phone UI is backup-first; Files per-file "N copies" is dashboard-only | Phone users cannot tell what is safe | S | none | Show badge in `FilesScreen` list | Same state API the dashboard uses |
| 17 | CLI has files and photos settings but no `files search`, `files copy`, `photos list` | Scripts and the AI assistant cannot use Photos | S | none | none | Add commands in `cmd/onemind/cli/photos.go` (only `settings`, 80 lines) |

Not in Debian 13 (checked): localsearch, meilisearch, unoconv, paperless-ngx, python3-face-recognition, python3-dlib, libgphoto2-6 (the gphoto2 tool is there).

Licence notes: recoll GPL-2.0+; tesseract Apache-2.0; ocrmypdf MPL-2.0 (some bundled parts CC-BY-SA, Expat); syncthing MPL-2.0; libheif LGPL-3+ (plugins vary, GPL-3+ parts exist); plocate GPL-2+; rdfind GPL-2. Not fetched, so UNVERIFIED: samba (GPL-3+), libvips (LGPL-2.1+), fdupes (MIT), tracker (GPL-2+), libreoffice (MPL-2.0 expected). No AGPL package found among those checked. Flag H.264/HEVC patents if we ship ffmpeg decoders in a product.

## The five most valuable fixes (PR-sized tasks for Codex agents)

Each follows the repo rules: one issue per PR, tests in the same PR, change fragment, DCO sign-off, no demo data, Debian-native first.

### 1. Files search (gap 1) - size M
- **Goal:** type in the Files window and find files by name and by text inside documents.
- **Files:** `core/onemind_core/search/providers.py` (extend the files provider; PDF text already there), new `core/onemind_core/files/textindex.py` (recoll or python3-xapian behind a sandbox like `media.py`), `os/rootfs/packages/debian-common.txt` (add recoll tooling, justify size), `dashboard/src/pages/Files.tsx` (search field), `cmd/onemind/cli/files.go` (`files search`).
- **Done when:** a docx, txt and PDF containing a unique word are found; hits obey the same who-may-list rules as `GET /v1/files/list`; the index follows the existing revision cursor.
- **Test:** Python unit test with files in two roots and two people (no leakage); dashboard test for the search field; CLI test.

### 2. Thumbnails in the Files list, plus video and PDF posters (gap 2, 10) - size S/M
- **Goal:** the list and grid show a small picture for images, HEIC, video and PDFs.
- **Files:** `core/onemind_core/files/media.py` (extend ext sets, add video/PDF verbs), `os/rootfs/packages/debian-common.txt` (ffmpegthumbnailer, libheif1 if missing), `dashboard/src/pages/Files.tsx` and `apps/photos/media.tsx`, `desktop` unaffected.
- **Done when:** a HEIC and an MP4 and a PDF each show a thumbnail; unsupported types still show an icon; sandbox limits unchanged.
- **Test:** media sandbox test with a tiny fixture per type; dashboard test that rows lazy-load and fall back.

### 3. Copy, multi-select, download folder as zip (gaps 3, 4) - size M
- **Goal:** select many files, copy them, or download a folder as one zip.
- **Files:** `core/onemind_core/routers/files.py` (`CopyOp`, new streamed `GET /v1/files/archive`), `files/service.py`, `files/transfer.py`, `dashboard/src/pages/Files.tsx`, `mobile/src/screens/FilesScreen.tsx` (copy only), regenerate the spec with `make -C sdk gen`.
- **Done when:** copy respects quota and writes an index entry; a zip streams without loading memory, is capped, and refuses paths outside the person's roots.
- **Test:** unit tests for quota refusal and path escape (`../`); zip content check; dashboard bulk-bar test.

### 4. Photos delete, albums and album share (gap 8) - size L (split in two PRs)
- **Goal:** PR A: delete (to trash with undo) and search by date/place. PR B: named albums and a share link for an album.
- **Files:** `core/onemind_core/photos/*`, `core/onemind_core/routers/photos.py`, `dashboard/src/pages/Photos.tsx`, `mobile/src/photos/PhotoAlbumsScreen.tsx`, reuse `routers/share_links.py`.
- **Done when:** a deleted photo moves to trash and returns on restore; an album link opens for a person without an account and respects expiry.
- **Test:** repository tests with two people (isolation), restore test, share expiry test.

### 5. Documents that open on a fresh box (gap 5) - size M first, L for full editing
- **Goal:** step 1: office files (docx, xlsx, odt) get a preview via LibreOffice headless convert-to-PDF in a sandbox; step 2: the owner enables one approved editor from a single button.
- **Files:** `core/onemind_core/files/office.py`, `files/preview.py`, a new sandboxed unit like `onemind-media`, `Files.tsx` (Documents tab), `apps/collabora-code` (default origin), packages (`libreoffice-core` is 117 MB: decide with the founder).
- **Done when:** a fresh box previews a docx without any opt-in; editing still needs owner approval; offline works.
- **Test:** conversion of a fixture docx inside the sandbox; WOPI token tests already in `wopi.py` suite; dashboard test of the button.

Then the next wave: Mac Finder write support (gap 6), a sync client (gap 7), OCR (12), duplicates (11) which is nearly free from the existing hashes.

## Open questions for the founder

1. **Image size.** LibreOffice is about 117 MB installed. Do we put it in the image (previews work offline everywhere) or keep it in a Market app (smaller image, one extra install)?
2. **Sync.** Do we write our own sync client on the index feed, speak WebDAV to Nextcloud's client, or offer Syncthing? One answer shapes gaps 6 and 7.
3. **Photos ambition.** Are faces, memories and map built by us, or do we make Immich/PhotoPrism the "advanced Photos" Market app and keep built-in Photos simple (backup, albums, search)?
4. **Video.** Are we comfortable shipping H.264/HEVC decoding (patent-encumbered) in a product we sell?
5. **Search privacy.** Should the AI assistant be allowed to search file contents, and under which owner approval?
6. **Finder.** Read-only Finder is safe but unusual. Is "SMB or WebDAV for writes" acceptable for the Mac in the first release?
7. **Library reading.** Embed the Kiwix reader in OneMind, or keep Kiwix as its own window?
