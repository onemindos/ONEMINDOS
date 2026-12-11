<!-- SPDX-License-Identifier: Apache-2.0 -->
# Segregated Dynamic Linking (keeping the peace between incompatible dependencies)

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=Koy71b_AjmU |
| Event and speaker | DebConf18 (from the archive link in the transcript header); speaker name not stated in the talk. He says it is his day job at a company written "Calabra" in the transcript (probably Collabora, UNCERTAIN), with the work sponsored by Valve |
| Length | 33 min |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — useful background on why GPU drivers and containers clash, but the tool is research code for games, not something we would ship soon |

## The answer first
This talk explains a hard problem: an app packed with its own libraries (a container, Flatpak, Steam runtime) still needs graphics drivers from the host, and the two sets of libraries can disagree. The speaker's tool, libcapsule, lets two incompatible copies of one library live in the same program. For OneMind it is background for the day we run GPU apps or local AI in containers on the box.

## What the talk says
- [00:37] Modern apps and games run in containers and take their libraries from a bundled "runtime". But graphics drivers (Mesa, OpenGL) must come from the host, because the runtime cannot know the hardware in advance.
- [01:20] Trouble starts when host and runtime versions of a shared library (the example is the C++ standard library) are not compatible. The result is crashes the first time graphics are drawn.
- [03:12] Goals: isolate only the one library, hide its own dependencies, no change or rebuild of the app, no speed loss, loading must be automatic. Best case needs no manual work at all.
- [06:11] The normal Unix linker keeps one single chain of libraries, so two versions cannot coexist. The glibc call dlmopen can open a library in a new, separate chain (a "namespace"). It mostly works from glibc 2.19, but some fixes were still waiting to go upstream.
- [07:59] Trick: load the libraries by full path in reverse order, so the speaker, not the linker, decides which come from the host and which from the runtime.
- [09:05] A function call between libraries only needs an address to jump to. By writing the right addresses into the call table ahead of time, the linker is never asked, so no knowledge of function signatures is needed.
- [13:00] The tool builds a small "shim" library with the same name as the real one. The shim opens the real host library in its own namespace. A group of isolated libraries is called a "capsule".
- [17:25] Known gotchas: memory handed across the boundary must be freed on the same side, and each namespace had its own copy of the C library. He fixed a thread lock-up and added a "shared" option to dlmopen, with patches going to glibc.
- [24:28] It is not a security wall. There is no memory separation; the hidden symbols can still be found by someone who knows they are there, it only prevents accidental clashes [24:56-25:06].
- [22:36] The newest C library must be the one loaded on both sides, since an older one lacks symbols that other libraries expect. glibc reviewers gave feedback on the first patches and a second set awaits review [25:26-26:08].
- [21:00] Speed cost is tiny, and calls can even be faster after setup. Future: first Steam runtime, then maybe Flatpak and Snap, and a safer way to load plug-in modules [22:04, 23:33]. The live demo of a game failed on stage [29:15].

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Know that host GPU drivers plus container libraries can break apps | Watch (our note) | k3s apps from the Market, local AI (llama.cpp) | If a Market app ships its own libraries and needs a host GPU driver, expect this class of failure |
| Prefer apps built against Debian's own libraries, not bundled runtimes | Adapt (our note) | Market kits, Debian-native-first rule | Avoids the host/runtime mismatch in the first place |
| Do not adopt libcapsule now | Not for us | Image build | Research-grade, games focus, depends on unmerged glibc patches |

## Debian packages, tools and commands named
- libcapsule (name possibly clashes with another game tool, per the speaker)
- glibc: dlopen, dlmopen, dlsym, dlinfo
- Mesa (libgl drivers), libstdc++
- chroot (used as a stand-in for a runtime)
- Flatpak, Snap, Steam runtime
- libelf (to read relocation records), prelinking (mentioned as comparison; written "railroad linking" in the transcript, UNCERTAIN)

## One line from the talk
"Yeah, naming things is hard."
