# Offline knowledge, documents and office: what Debian 13 gives OneMind

Area study for the native-packages research. Scope: offline reference (Kiwix/ZIM), e-books, office, PDF, notes, dictionaries, translation, offline docs, learning and typing tools, printing and scanning.
Method: every name, version, section and size below comes from the shared Debian index (trixie unless marked); licences come from each source package's `debian/copyright` on sources.debian.org. Sizes are **installed size of the listed packages only, not their dependencies** (Qt, GTK and Python pulls add more; the closure was not measured, UNVERIFIED). Not legal advice (said once; licences must be re-read by a lawyer before shipping).

## (a) Answer first

1. Debian 13 already packages almost everything an offline-first box needs here, all in `main` (free): Kiwix server and ZIM tools, Calibre, LibreOffice 25.2, Tesseract OCR, OCRmyPDF, SANE scanning, CUPS printing, Hunspell, dictd dictionaries, Apertium translation, GCompris and typing tutors.
2. Printing is already done in our image (cups, cups-filters, ipp-usb, hold-for-approval script). Scanning is the missing half: `sane-utils` and `sane-airscan` are tiny and not in the image.
3. The one thing Debian does not ship is the **content**: ZIM files (Wikipedia etc.), dictionary-of-the-world data beyond FreeDict, OCR models beyond `tesseract-ocr-*`, spoken-voice models. Content is an "offline pack", not a package.
4. Debian lacks the web-app tier people expect: LibreTranslate/Argos, Paperless-ngx, Calibre-Web, Kolibri, Collabora Online, ONLYOFFICE, Obsidian/Joplin/Logseq, Anki, KOReader. These stay Market containers (several already exist in `apps/`) or get rebuilt.
5. Biggest licence trap in this area: **AGPL** shows up in `ghostscript` (already pulled by `cups-filters`), `mupdf`, `mnemosyne`, and in the Market apps LibreTranslate and BentoPDF. Everything else we recommend is GPL, LGPL, MPL, Apache or MIT.

## (b) Add to the base image (small, universally useful)

Total for this table: **12.5 MB** installed (`q.py size`), so about 25 MB across the two A/B slots. Everything is from `main`.

| Package | Version | Component | Size MB | Licence | What it gives a OneMind box |
|---|---|---|---|---|---|
| kiwix-tools | 3.7.0-1.1 | main | 0.13 | GPL-3.0+ | `kiwix-serve`: serves any ZIM file (offline Wikipedia, manuals) as a web page on the LAN; no container needed |
| libkiwix14 | 14.0.0-1.1+b1 | main | 2.18 | GPL-3+ (mixed, see below) | the library kiwix-tools needs |
| libzim9 | 9.2.3-1.1+b1 | main | 0.91 | GPL-2+/GPL-3+ | reads the ZIM file format |
| sane-utils | 1.3.1-3+b1 | main | 0.66 | GPL-2+ with SANE exception | `scanimage` and `saned`: scanner control from the gateway |
| sane-airscan | 0.99.35-1 | main | 0.46 | GPL-2+ | driverless network scanners (eSCL/WSD), the scanning twin of the driverless printing we already ship |
| qpdf | 12.2.0-1 | main | 0.33 | Apache-2.0 | merge, split, repair, encrypt PDFs from the command line; small enough for the base |
| hunspell + hunspell-en-us | 1.7.2+really1.7.2-10+b4 / 1:2020.12.07-4 | main | 0.69 + 1.53 | MPL-1.1/GPL-2/LGPL-2.1 tri-licence | spell check for Notes, Documents and Legacy answers, offline |
| dict | 1.13.1+dfsg-1 | main | 0.14 | GPL-2+ | dictionary client; pairs with the dictionary kit's server |
| manpages | 6.9.1-1 | main | 1.63 | free (man-pages project; per-file licences, not checked, UNVERIFIED) | the Linux man pages. `man-db` is already in the image but its pages are not (UNVERIFIED: dpkg-level check needs a built image) |
| debian-reference-en | 2.127 | main | 3.85 | GPL-2+ (UNVERIFIED, not fetched) | the Debian admin handbook, readable on the box with no network |

Already in our image (direct): `cups`, `cups-client`, `cups-daemon`, `cups-filters`, `cups-ipp-utils`, `ipp-usb`, `man-db`, `poppler-utils`, `espeak-ng`. Do **not** add `tealdeer` (2.63 MB): it downloads its page cache from the internet on first use, which breaks "works offline" (UNVERIFIED, from upstream behaviour not the index).

## (c) Kits

A kit is a named set of packages the owner can add. Sizes are `q.py size` totals (direct packages only).

| Kit | Packages | Size MB | Licences | Delivery |
|---|---|---|---|---|
| **K1 Library** (read and reference offline) | kiwix-tools, libkiwix14, libzim9, zim-tools 3.5.0-1.2+b2, python3-libzim 3.6.0-1.1, foliate 4.~really3.3.0-1, calibre 8.5.0+ds-1+deb13u3, calibre-bin, ebook-speaker 6.2.0-6 | 87.75 (kiwix, zim and ebook-speaker tools only, without foliate and Calibre: 7.44) | GPL-3+ (kiwix, zim-tools, calibre, foliate), LGPL-2.1+ mixes, CC-BY-SA data files inside kiwix packages | Tools in the **signed tool pack** (systemd-sysext); the ZIM and book files are an **offline pack** on /data. Calibre is optional (62.7 MB, Qt) |
| **K2 Office and Notes** | libreoffice-writer, -calc, -impress, -core, -common, -gtk3, -help-en-us (all 4:25.2.3-2+deb13u9), fonts-liberation, fonts-crosextra-carlito, fonts-crosextra-caladea, hunspell, hunspell-en-us, evince 48.1-3+deb13u1, xournalpp 1.2.6-1, cherrytree 1.2.0+dfsg-1, ghostwriter 25.04.0+ds-1 | 293.34 | MPL-2.0 (LibreOffice, main licence), plus MIT/Apache/GPL-2+ parts; GPL-2+/GPL-3+ (evince, xournalpp, ghostwriter); LGPL/GPL (cherrytree) | **Signed tool pack**. A smaller **headless variant** for server-side file conversion: libreoffice-writer-nogui, -calc-nogui, -core-nogui plus the three font packages and hunspell-en-us = 169.27 MB; no screen needed |
| **K3 Scan, OCR and Print** | sane-utils, sane-airscan, simple-scan 46.0-2, ocrmypdf 16.7.0+dfsg1-3, tesseract-ocr 5.5.0-1+b1, tesseract-ocr-eng 1:4.1.0-2, unpaper 7.0.0-3+b2, img2pdf 0.6.1-1, qpdf, pdfarranger 1.11.1-3, ghostscript 10.05.1~dfsg-1+deb13u3, printer-driver-gutenprint, -brlaser, -escpr, -cups-pdf | 17.60 | MPL-2.0 (ocrmypdf), Apache-2.0 (tesseract, qpdf), GPL-2+/GPL-3+ (sane, unpaper, pdfarranger), LGPL-3+ (img2pdf), **AGPL-3+ (ghostscript)** | **Signed tool pack**; sane-utils + sane-airscan + qpdf go to the base image (table b). More OCR languages are 1 to 2 MB each (`tesseract-ocr-spa` 2.20, `-fra` 1.09, `-deu` 1.47, `-ara` 1.38, `-hin` 1.09; 162 `tesseract-ocr-*` packages exist) = offline pack |
| **K4 Learn and Language** | gcompris-qt 25.0.12-1 + gcompris-qt-data (77.09), tuxmath + tuxmath-data (13.92), tuxtype + tuxtype-data (12.03), tuxpaint 1:0.9.34-2+b1, klavaro 3.14-1, gtypist 2.9.5-4, tipp10 3.3.3-1, kwordquiz 4:25.04.0-1, mnemosyne 2.11+ds1-2, dict, dictd, dict-gcide 0.48.5+nmu4, dict-wn 1:3.0-39, dict-freedict-eng-spa 2024.11.01-2, goldendict-ng 25.06.0-2, sdcv 0.5.5-3, apertium 3.9.12-1, apertium-apy 0.13.0-1, apertium-eng-spa 0.8.1-2, apertium-spa-cat 2.2.0-3, hunspell-es | 190.27 | GPL-2+/GPL-3+ (most), CC-BY-SA mixed data (gcompris), WordNet licence (dict-wn, permissive custom), GPL-2 (apertium), **AGPL-3 (mnemosyne)** | **Signed tool pack** for apps; extra language pairs and dictionaries are an **offline pack** (39 Apertium pairs, 253 `dict-freedict-*`, 75 `hunspell-*` packages in trixie) |

Notes on the kits:
- K4 is the education and junior blend, rebuilt from parts. Debian's own Jr. metapackages exist (`junior-art`, `junior-math`, `junior-typing`, `junior-writing`, `junior-games-adventure`, all 1.32) and `education-language`, `education-main-server` (2.13.3+deb13u1). The umbrella `junior` and `education` metapackages are not in the trixie index, so we list members ourselves.
- Do not put `calibre` in the base: 62.7 MB plus Qt. Calibre-Web (Market app, GPL-3.0, class L2) already serves books to browsers; native Calibre is the library manager and converter.
- Heavy GUI apps (LibreOffice, GCompris) only matter on the Dell desktop; a headless box needs the `-nogui` variant or the browser editor (Collabora via WOPI, decision F6).

## (d) Coming in Debian 14 (forky) or backports

| Package | trixie | Newer | Where | Why it matters |
|---|---|---|---|---|
| libreoffice | 4:25.2.3-2+deb13u9 | 4:26.8.3.1-3~bpo13+1 | trixie-backports (forky has 4:26.8.3.1-3+b2) | a full major release newer; backports carries the whole suite (198 `libreoffice*` packages in the index, including the `-nogui` parts), so the headless pack can move to it as one set |
| calibre | 8.5.0+ds-1+deb13u3 | 8.16.2+ds+~0.10.5-3~bpo13+1; forky 9.19.0+ds+~1.1.3-3 | backports, forky | e-book formats and DRM-free fixes move fast |
| goldendict-ng | 25.06.0-2 | 26.11.0-1~bpo13+1 | backports, forky | newer dictionary viewer |
| xournalpp | 1.2.6-1 | 1.3.1-1~bpo13+1; forky 1.3.8-1 | backports, forky | note-taking and PDF markup |
| kiwix / libkiwix14 / libzim | 2.4.1-1.1 / 14.0.0 / 9.2.3 | 2.4.1-2 / 14.2.1-0.1 / libzim9a 9.7.0-0.4 | forky only | newer ZIM format reader; note the library package is renamed `libzim9a` |
| ocrmypdf | 16.7.0+dfsg1-3 | 17.10.0+dfsg1-1 | forky | newer OCR pipeline |
| sane-utils / simple-scan | 1.3.1-3 / 46.0-2 | 1.4.0-1.1 / 50.0-2 | forky | SANE 1.4 backends: more scanners |
| zathura | 0.5.11-1 | 2026.10.23-1 | forky | PDF viewer |
| pandoc | 3.1.11.1+ds-2 | 3.11-1 | forky | document converter |
| cups | 2.4.10-3+deb13u2 | 2.4.20-3 | forky | newer printing server; security fixes still land in trixie |
| tesseract-ocr | 5.5.0-1+b1 | 5.5.4-1 | forky | OCR engine patch releases |

Rule of thumb: stay on trixie packages in the signed image; use backports only through a tool pack, not the base, so a rollback is one file.

## (e) Not in Debian 13 (people expect these)

| Expected | In Debian 13? | Native alternative | Our path |
|---|---|---|---|
| kiwix-serve as its own package | no (it is a binary inside `kiwix-tools`) | `kiwix-tools` | use as is |
| ZIM content (Wikipedia, Wiktionary, Stack Exchange) | no | none | offline pack, downloaded once from Kiwix, verified by hash |
| LibreTranslate, Argos Translate | no | `apertium` + `apertium-apy` (HTTP API; 39 language pairs, rule-based, lower quality) | Market app `libretranslate` (AGPL-3.0, L2) for neural quality; Argos model licences UNVERIFIED |
| Paperless-ngx | no | `paperwork-gtk` / `paperwork-shell` 2.2.5-3 (desktop scanner archive) | Market app `paperless-ngx` (GPL-3.0, L2) in a container |
| Calibre-Web, Komga, Kavita | no | native `calibre` | Market app `calibre-web` for browser reading |
| Kolibri (offline school), Khan Academy | no | `gcompris-qt`, `tuxmath` | Market app `kolibri` (MIT, L1) + content pack |
| Collabora Online, ONLYOFFICE, Nextcloud | no | LibreOffice desktop/headless | separate Collabora build behind WOPI (decision F6, docs/learning/f6-documents-office-engine.md) |
| Obsidian, Joplin, Logseq, Typora, MarkText | no | `cherrytree`, `gnote`, `zim`, `ghostwriter`, `apostrophe`, `xournalpp` | Market app `memos`/`trilium`/`wiki-js` for server notes; Flatpak only if the owner chooses and it works offline |
| Anki | no | `mnemosyne` (AGPL-3), `kwordquiz`, `granule` | Flatpak or container if Anki sync is wanted |
| KOReader, Typst, tldr (the original client) | no (`tldr-py` and `tealdeer` exist as tldr clients) | `foliate`, `zathura`, LaTeX, `pandoc`; `tealdeer` or `tldr-py` for tldr, both need a page cache | rebuild source if needed |
| `kiwix-serve` UI polish, ZIM updater that works fully offline | partial | `kiwix-zim-updater` 3.3-1 (GPL-2+, needs internet to check) | our own pack manager feeds ZIMs from signed offline packs |
| Piper-style neural voices for reading aloud | no | `espeak-ng` (already in image), `festival`, `flite` | model licence review is the speech area's job |

## (f) Name traps

| Name | Looks like | Really is |
|---|---|---|
| `zim` 0.76.3-1 | the ZIM file tool | Zim Desktop Wiki, a note-taking app. The ZIM format tools are `zim-tools`, `libzim9`, `python3-libzim` |
| `kiwix` | the server | the Qt desktop reader. The server is in `kiwix-tools` |
| `translate` 1.1.3 | translation engine | a tiny English-German word lookup |
| `translate-shell` | offline translator | **contrib**, and it calls Google Translate online: breaks sovereignty |
| `crow-translate` | offline translator | a GUI that calls online engines by default (UNVERIFIED which engines work offline) |
| `ebook2cw` / `ebook2epub` / `ebook2odt` | e-book readers | `ebook2cw` is a Morse-audio converter; `ebook2epub` and `ebook2odt` are LibreOffice-family (writerperfect) file converters |
| `libreoffice-dmaths`, `libreoffice-canzeley-client`, `-grammalecte` | core parts | niche add-ons (formula editor, German law office, French grammar) |
| `cuneiform` | modern OCR | **non-free** old OCR; use Tesseract |
| `printer-driver-all` 0.20210903 | one driver | a metapackage pulling every driver (hplip, gutenprint...) |
| `hplip` | free HP drivers | free part only; HP's extra plug-in is downloaded from HP at runtime (UNVERIFIED, general knowledge) |
| `pdfcrack`, `pdfresurrect` | everyday PDF tools | forensic tools |
| `mimic` | speech | an eBPF network tool (speech area name trap) |
| `piper` 0.8-1 | the Piper speech engine | a GTK app to configure gaming devices (mouse tool); Piper voices are not a Debian package |

## (g) Licence flags for this area

| Item | Licence (from debian/copyright) | Flag | What to do |
|---|---|---|---|
| ghostscript 10.05.1 | AGPL-3 / AGPL-3+ (with font exception) | **AGPL**, and already in our image through `cups-filters` | run only as a separate process from CUPS; never modify; ship the Debian source offer; do not link it into the gateway |
| mupdf, mupdf-tools 1.25.1 | AGPL-3 text in `debian/copyright` | **AGPL** | skip; use `poppler-utils` (GPL-2/3, already in) and `qpdf` (Apache-2.0) |
| mnemosyne 2.11 | AGPL-3 (name extra) and LGPL-3 | AGPL | optional; prefer `kwordquiz` if you want to avoid it |
| Market apps `libretranslate`, `bentopdf` | AGPL-3.0 (from `apps/*/onemind.app.yaml`) | AGPL, class L2 | already gated; only talk to them over HTTP, no code mixing |
| `collabora-code` (Market) | MPL-2.0, class **blocked** in our manifest | blocked until the F6 build is reviewed | follow decision F6 |
| `translate-shell` | contrib | needs non-free things at the edge, and online only | do not ship |
| `cuneiform`, `ebook-dev-alp` | non-free | not free software | never ship |
| LibreOffice 25.2 | MPL-2.0 main licence with MIT, Apache-2.0, GPL-2+ parts | permissive-ish, patent notes in some codecs | keep notices in the pack |
| gcompris-qt data | mostly CC-BY-SA-3.0/4.0, CC-BY-2.0, public domain | share-alike on artwork | keep attribution file with the kit |
| tuxmath data | CC-BY-SA-3.0, SIL-OFL-1.1 | share-alike | same |
| dict-wn (WordNet 3.0) | "WordNet3.0" custom permissive licence | needs the notice kept | keep notice |
| dict-gcide, FreeDict, tealdeer, hunspell-* dictionary data | not fetched | UNVERIFIED | check per package before the pack ships |
| ZIM content | Wikipedia text is CC BY-SA; each ZIM has its own licence | share-alike and attribution; some ZIMs carry restricted media | the pack manifest records each ZIM's licence |
| Tesseract language data | Apache-2.0 (`tesseract-lang`) | none | fine |
| Patent-encumbered codecs | none direct in this area; embedded MP3/H.264 video inside ZIMs possible | UNVERIFIED | prefer ZIMs without video |

## (h) How it plugs into OneMind

| Part | Existing OneMind piece | What it needs |
|---|---|---|
| Kiwix | Market app `kiwix` (GPL-3.0, 3.8.2, container, `library-sync`) and dashboard `library` screen; Legacy runtime library | Debian-native-first says run `kiwix-serve` from `kiwix-tools` as a systemd unit pointing at /data/library; the container stays as the "newer version" option (say why in the PR: Debian has 3.7.0, the app 3.8.2). Screen: Library page with ZIM list, size before download, "verify hash" and "add from USB". Legacy gets a read-only search tool over ZIMs (AI is read-only here). |
| LibreOffice | Documents decision F6, Files screen, WOPI host (#675) | headless pack on the gateway for open/convert/preview; Collabora separately for browser editing. Screen: "Open with" in Files, a conversion queue, an owner setting "Office provider". |
| Scanning | CUPS stack in `os/rootfs` and the print-hold flow; Files and Photos screens | gateway endpoint `scan` that calls `scanimage`; a "Scan to Files" control with a human click per scan (physical device), result lands in Files as PDF with OCR text layer (ocrmypdf), indexed for Search and Legacy. Network scanners found by `sane-airscan`; nothing auto-added (same rule as printers: owner adds). |
| PDF tools | `poppler-utils` already in | qpdf, pdfarranger in the tool pack; Files "merge, split, rotate" menu. |
| Dictionaries and spelling | Notes, Documents, search | `dictd` served on localhost; Hunspell for text fields; Legacy can call both as read-only tools. |
| Translation | Legacy and Chat | `apertium-apy` as local translation service on localhost (offline, 39 pairs); LibreTranslate as optional Market app. Screen: a "Translate" tool with a language-pack manager (size shown before install). |
| Learning, junior and typing | Spaces and kits (desktop), Teen/junior mode in the UI work | kit installs per user profile; the junior profile (D-017 era) can enable K4 apps only; screen: Learning kit card in Market kits. |
| Manuals | Tips and Troubleshoot screens | `manpages`, `debian-reference-en` and OneMind's own docs searchable offline; a "Help" search box. |
| Delivery | `systemd-sysext` already enabled, signed images only (Containerfile; audit row 79) | tool packs are signed sysext images; no change to the read-only root. Offline packs go to /data and are covered by snapshots. |

## (i) Five ordered next steps

1. Add the table (b) packages to the Debian package lists (about 12.5 MB) and extend the Containerfile checks, then confirm in a built image that `man`, `scanimage -L`, and `kiwix-serve --help` work. Requirement tie: offline-first base (D-007).
2. Wire scanning end to end: `scan` gateway route with approval, a "Scan to Files" button, OCR via `ocrmypdf` (K3 pack). Test on the lab ring with one network scanner. This closes the printing/scanning pair.
3. Decide Kiwix path in the open: native `kiwix-serve` systemd unit versus the Market container, record the choice, then build the ZIM offline pack with hashes and per-file licence list.
4. Build the K2 headless office pack (169.27 MB, signed sysext) for conversion and preview, then run the F6 WOPI one-user and four-user trial with Collabora; keep the Debian licence manifest with it.
5. Ship K4 as the first signed "Learn" kit with a junior profile switch, and add `apertium-apy` as the offline translator; before shipping, check the UNVERIFIED licences (dict-gcide, FreeDict, hunspell data, Argos models) and resolve the ghostscript and mupdf AGPL handling in writing.

Checked against the Debian 13 index: 150 packages checked, 6 corrected.
