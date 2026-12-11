<!-- SPDX-License-Identifier: Apache-2.0 -->
# Shared Library Packaging

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=QJTHy2zQ-g0 |
| Event and speaker | Speaker: Junichi Uekawa (he introduces himself), a Debian developer who maintains audio packages, pbuilder and the Debian Library Packaging Guide. The recording's archive entry places it at DebConf5 (2005); the talk itself does not name the event. |
| Length | 38 minutes |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 1 — a 2005 tutorial for people packaging C shared libraries; we ship almost none, and the tooling has moved on |

## The answer first

This is a short tutorial and open discussion on how to package shared libraries (code that many programs load at run time) for Debian, built around the speaker's Library Packaging Guide. Its lasting lessons are simple: name library packages after the library's "soname" (its compatibility version), change that version whenever you break compatibility, and let tools, not hand edits, keep package metadata in step with the library. OneMind writes Go and Python, so this rarely touches us. The one useful thing: if we ever ship our own C or C++ library in a .deb (for example around local AI models), follow today's Debian library rules and use the standard tools instead of improvising.

## What the talk says

- [00:00] Junichi Uekawa introduces himself: audio packages, QA, pbuilder (a tool that builds packages in a clean chroot), and the Library Packaging Guide he has kept for three years. He wants this session to help finish the guide.
- [02:15] In the past, library package names were ad hoc (many just ended in "0" whatever the real version). GNOME and GTK changed their sonames so often that Debian needed a system. The soname is the name a library advertises, such as libfoo.so.1, telling programs which compatible version they need.
- [03:15] Background: gcc compiles source, the linker ld makes an executable, and at start-up the dynamic loader ld.so finds and links the shared libraries. You only find out which libraries and symbols are really used when the program runs.
- [04:56] The guide began in 2002. He collected bug reports about libraries (missing symbols, programs crashing after a library upgrade), grouped them, and added advice on how to avoid each problem.
- [06:23] Changes since then: wider use of versioned symbols (each function tagged with the interface version it belongs to, once used almost only by glibc), debug symbols in separate files, and prelinking. The guide has not caught up.
- [07:06] The core problems: keeping a stable interface (API), libraries loaded at run time with dlopen, and several versions of one library living side by side.
- [07:35] Open work: Debian Policy has no rule for naming development packages (the -dev package with headers), and debhelper does not do enough for libraries. His own helper (name garbled, UNCERTAIN) does more but is not in debhelper. Maintaining versioned-symbol scripts by hand is too much repetitive typing.
- [09:26] Tutorial: making a shared library with autoconf, automake and libtool. In configure.ac you add the libtool check; in Makefile.am you name the library (a .la file), set its version info (start at 0:0:0, giving .so.0.0.0), headers and sources.
- [12:43] Two libtool styles: "version-info" (conservative; bump the first number when the interface changes) and "release" (a new soname every release, easier for young, fast-changing libraries). An audience member notes his example used older autoconf syntax.
- [15:15] Problem raised: a new soname means a new binary package name, which must pass Debian's NEW queue (manual review by the archive admins) each time. One maintainer gave up and builds everything static. The speaker agrees this is an infrastructure cost.
- [17:01] Asked about tools that catch accidental interface changes, the room points to a tool "icheck" by an Andrew (surname heard as "asset field", probably Suffield, UNCERTAIN) that was only partly working, and an older "ABI check" tool. Asked about libtool's three version numbers, the speaker says he does not really know them and finds tracking them impractical; an audience member explains them as the interface number, a revision, and how long compatibility was kept.
- [20:26] His helper reads a library's ELF headers (the binary's built-in metadata) with objdump to derive the runtime and -dev package names, check them against debian/control, move files, and generate a "devlibs:Depends" list of -dev dependencies, like shlibs:Depends does for runtime. Its weakness: it relies on consistent naming, hence his call for a policy.
- [23:51] An X maintainer asks about unstripped debug libraries (-dbg packages in /usr/lib/debug); the speaker is working on split debug symbols, and the room notes gdb can now use them. Archive space is a concern if everyone ships them.
- [25:53] objdump versus ldd: objdump gives the soname and direct needs only; ldd gives full paths in the build environment, but neither tells you which -dev package goes with a runtime library. The room agrees Debian should finally agree on -dev naming; libc is the awkward exception (named differently on different architectures).
- [28:48] Versioned symbols have to be maintained by a hand-written script today. The room thinks libtool support, ideally upstream, would help, and that a generating script would be short (about ten lines of shell, one speaker guessed). Some upstreams said they would accept symbol versioning only under conditions the transcript garbles.
- [30:39] Other tips: GNOME solved parallel development versions with pkg-config files (.pc files that tell builds where a library is); libraries must use dgettext (translation lookup with an explicit domain) instead of gettext, because the calling program may have set its own domain.
- [32:48] Future: keep the guide, written in DocBook XML. The audience asks to make it easier to find (developers reference, new maintainers guide) and easier to translate (po format); he worries po tools reorder long documents.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep our own software as Go static binaries and Python packages; avoid creating new shared libraries in our .debs | Take | Go daemon and CLI, capability gateway | Removes all the soname and NEW-queue problems the talk describes |
| If we ship a C/C++ library (for example a local-AI runtime), follow current Debian Policy library rules: package named after the soname, a symbols file via dpkg-gensymbols (our note), automatic -dbgsym debug packages (our note) | Adapt | local AI models, our .deb packages | Today's tools solve what the speaker did by hand in 2005 |
| Prefer Debian's own packaged libraries (for example any llama.cpp libraries Debian carries; our note, verify) over bundling our own copies | Take | local AI, house rule | Debian native first; Debian then handles soname transitions for us |
| Use pkg-config .pc files if we ever expose a library to other builders | Watch | kits SDK | The talk's recommended way to find library versions |
| Use dgettext with our own text domain in any translated library code | Watch | desktop, localisation | Avoids taking the caller's translations by mistake |

## Debian packages, tools and commands named

- pbuilder — builds packages in a clean chroot; in Debian (the speaker maintains it).
- debhelper — the standard packaging helper; in Debian.
- gcc, gas (as), ld, ld.so — compiler, assembler, linker, dynamic loader; in Debian (binutils, libc).
- autoconf, automake, libtool — build-system tools used in the tutorial; in Debian.
- objdump, ldd — inspect binaries and their library needs; in Debian (binutils, libc-bin).
- dpkg-shlibdeps and shlibs:Depends — compute runtime library dependencies; in Debian.
- icheck — interface and ABI change checker by Andrew Suffield; named in the room, existence in Debian not stated.
- The speaker's library helper (heard as "DSHLips"/"DHLibs", exact name UNCERTAIN) — derives package names and devlibs:Depends; his own tool, not in debhelper.
- gdb — debugger able to use split debug symbols; in Debian.
- pkg-config — library location metadata; in Debian.
- gettext and dgettext — translation lookup; in Debian.
- glibc (libc6) — C library; in Debian, with architecture-specific package names.
- DocBook XML, po format — formats for the guide and translations.

## Open questions and things to verify

- The year comes from the recording's archive path; the speaker mentions the coming "etch" cycle, which fits 2005.
- The name of the speaker's helper tool is UNCERTAIN in the transcript; it was described as not in debhelper.
- (our note) Since 2005 Debian added dpkg symbols files, automatic -dbgsym packages and debuginfod, so most hand work in this talk is now automated. The Library Packaging Guide may be outdated; Debian Policy chapter 8 is the current reference.
- (our note) Before packaging any AI runtime library ourselves, check whether Debian 13 already ships it and with what soname policy.

## One line from the talk

"Version symbols wasn't very much used at the beginning."
