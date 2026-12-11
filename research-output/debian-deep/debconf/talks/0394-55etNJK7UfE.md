<!-- SPDX-License-Identifier: Apache-2.0 -->
# debuginfod.debian.net: current status and next steps

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=55etNJK7UfE |
| Event and speaker | DebConf22 (from the recording archive name in the transcript header); speaker introduced as "Sergio", a Debian developer who runs the service (surname not stated) |
| Length | 39 min |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — a ready-made way to debug our image without installing debug packages; worth wiring into our dev tooling |

## The answer first
Debian runs a public server that hands out debugging symbols on demand, so a developer no longer installs matching "dbgsym" packages by hand. For OneMind this is a cheap way to debug crashes on the box, as long as we keep the setting off by default (it sends build IDs over the network) or run our own mirror.

## What the talk says
- [00:35] debuginfod is a client and server system started around 2019 by Red Hat people. The server hands out debug data (ELF and DWARF files, plus source in some distros). Debuggers like GDB are the clients.
- [03:05] The Debian server indexes the debug packages built for unstable, testing, experimental and stable. It mirrors the special Debian debug archive and indexes everything.
- [03:57] The client asks for a "build ID", a unique hash stamped into every compiled program. The debug file and the program share it, so there is one exact match and no version guessing. The split happens at package build time (the transcript heard "dh split"; probably dh_strip, UNCERTAIN).
- [05:21] To use it in current Debian, you set one environment variable with the server address. Debian did not manage to set it automatically for users yet.
- [06:29] Demo: without it, GDB found no symbols for the demo program. With it, GDB asked a privacy question, then fetched symbols for the program and its libraries by itself. The old way needed the debug repository, its key, and the exact version, or a hunt in snapshot.debian.org.
- [12:12] Source code is not served by Debian's server. Fedora serves it and the demo showed it working with no setup. In Debian you still fetch source by hand.
- [15:36] Why not: Debian's reproducible-build flag strips build paths, and some packages do not use it. So paths in the debug data do not match the source files. The fix tried is the "debugedit" tool, but it needs full paths first.
- [25:49] Servers can federate: a company can run a private server that falls back to Debian's, and the client keeps a local cache and downloads again only for new build IDs. [33:23] GDB can be told not to fetch debug data for shared libraries, to save bandwidth on slow links.
- [21:01] Plans: move the service under the Debian sysadmin team with a .org name, serve snapshot.debian.org debug data, index source, and run the same for Ubuntu. 

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Ship a "debug mode" that sets the debuginfod address and has gdb installed, off by default | Adapt | Image (support/dev profile), CLI | Gives crash analysis without bloating the read-only root with dbgsym packages (our note) |
| Consider our own small debuginfod server for our own .debs and images, federated to Debian's | Watch | Our .deb packages, SBOM/CI | Our builds use pinned snapshots, so exact build IDs would match; the offline field case needs a local copy (our note; the talk only shows federation to Debian's server) |
| Keep the privacy prompt default; never let a box contact the public server unasked | Take | Capability gateway, offline rules | The talk says Debian requested the prompt as a privacy measure; that build IDs reveal what software runs is our reading (our note) |

## Debian packages, tools and commands named
- debuginfod, libdebuginfod, elfutils
- gdb (with its text user interface)
- dh_strip / dbgsym packages, the debian-debug archive
- snapshot.debian.org
- sbuild, reproducible builds (file prefix map)
- debugedit
- apt source, dpkg-dev
- systemtap, perf (speaker was unsure; an audience member found testing's perf does not link it)
- find-dbgsym-packages (heard as "find dbg sim", UNCERTAIN)

## One line from the talk
"The build ID is like a one-to-one relationship there."
