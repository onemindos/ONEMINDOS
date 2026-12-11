<!-- SPDX-License-Identifier: Apache-2.0 -->
# Finding solutions for reproducible builds BoF

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=QkXDYRco3uE |
| Event and speaker | DebConf14, 2014 (from the archive link in the transcript header). A BoF (open group discussion), no single speaker. People named in the discussion include Lunar (who drives the work), Guillem (dpkg maintainer), dkg, Drew Fisher and Lucas (archive rebuilds). |
| Length | 88 |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — the origin story of today's reproducible-builds tools; we already apply the core ideas, but it explains why they exist |

## The answer first
This is the 2014 meeting where Debian people decided how to make package builds byte-for-byte repeatable.
Out of it came ideas we now use every day: a fixed timestamp for the whole build, a fixed build folder,
a cleanup tool that strips random bits from files, and a ".buildinfo" record of what was installed during the build.
For OneMind, the single most useful thing: for our own .deb packages, ship a buildinfo-style record next to each
build, and diff two builds with a real tool when our reproducibility check fails.

## What the talk says
- [00:00] The group discusses a fixed build path (the folder where a package is built). The proposal is a folder named after the source package and its full Debian version, so debug info points to the same place on every machine. They note Fedora already has predictable build paths.
- [04:30] Lunar has a patch for dpkg-buildpackage (the tool that builds a .deb) that refuses to build outside that folder, or uses proot (a fake-root tool) to pretend it is there. Others warn proot uses ptrace (process tracing), which is slow and missing on some CPU types. A matching patch for sbuild (Debian's clean-room build tool) exists.
- [07:00] They agree patches should go into the Debian bug tracker in public, so the dpkg maintainer sees broad support, not just one person.
- [08:45] A low-risk patch: sort the files inside the .deb archive so order never changes.
- [09:10] Timestamps: tar (the archive tool) can force one modification time on all files. They agree the time should come from the last entry of debian/changelog (the package's history file), not from the signing time, and be passed as an environment variable that debian/rules may read. (This is the seed of what became SOURCE_DATE_EPOCH — our note on the name, the talk does not use it.)
- [14:40] The ar tool (which wraps a .deb) has a deterministic mode that zeroes owner, group and time. Making it the default system-wide could break build systems that track library members by time, so they lean towards only using it when making .debs.
- [19:20] Javadoc and other tools stamp dates into files. Fixing each tool's flags is painful, so they propose a debhelper step, "dh strip non-determinism", that cleans files after the build (for example zip and jar files), with a hook so language helpers can opt out. This became the strip-nondeterminism tool (our note).
- [22:25] Big open question: where to record the build environment (all installed packages and versions). A package called dh-buildinfo already does this inside the .deb.
- [27:20] Long-term idea: an upload lists hashes of the .debs, a build server rebuilds, and the archive only accepts it if the results match. The group says: first make builds reproducible, gate the archive later.
- [30:10] They suggest snapshot.debian.org (the archive of every past package version) as the way to recreate an old build environment.
- [33:50] Decision: a separate file, named like source_version_arch.buildinfo, referenced from the signed .changes file (the upload manifest), kept by the archive. Architecture-independent ("all") packages get their own file. It is per source package per architecture, not per .deb.
- [47:20] Debate on signing the buildinfo and on sponsored uploads. They settle on treating .changes as a one-time transaction and .buildinfo as the lasting record; the format must be extensible so new fields can be added later.
- [58:15] What to record: packages and versions, host and build architecture. Kernel version, user name, locale and environment variables are discussed; some are privacy risks. Start small and add fields when real failures show they matter.
- [70:20] Rule of thumb they agree on: when effort is equal, make the tool deterministic; when time is short, clean up afterwards and push the fix upstream later. A cleanup tool also serves as a list of upstreams to fix.
- [51:00] One speaker describes a benefit seen in practice: once a heavy build is reproducible, a trusted machine can do the slow build and a person on a poor connection only has to upload a signature over the result hashes, not gigabytes of binaries. This is the argument for binary-less uploads (transcript says "tall brother", likely a misheard project name, UNCERTAIN).
- [35:00] The buildinfo file is kept out of the .deb itself, because someone reproducing a package should not have to download the .deb to learn how it was built, and changing the .deb to hold it would alter the thing being checked.
- [71:00] Task split: Lunar submits patches, volunteers start the cleanup helper, someone contacts the dh-buildinfo author, an archive-wide rebuild follows, then continuous testing and a progress page. They hope to reach roughly 60 percent reproducible packages first.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Fix all timestamps from one source value (SOURCE_DATE_EPOCH) (our note) | Take — we already do this | Image build (rootfs, CLI .debs) | Our repro check pins it from the snapshot date; release packages use the commit time. Keep it. |
| Build twice and compare hashes (our note) | Take — we already do this | CI, image build | Our rootfs repro check already builds twice with no cache and compares tar and ext4 hashes. |
| Add diffoscope to the repro check failure path (our note) | Adapt | CI | Today we print a file-list diff; diffoscope (Debian package) shows exactly which bytes differ inside files. |
| Run strip-nondeterminism / dh_strip_nondeterminism on our own .debs (our note) | Take | Our .deb packages, kits | Native Debian answer for stray dates in zip, jar, gzip and similar files; debhelper's dh sequence runs it in current releases (our note, verify for trixie). |
| Publish a buildinfo-style record per OneMind build (our note) | Adapt | SBOM, release, TUF metadata | Debian's .buildinfo lists every package used; ours could pair with the SBOM so anyone can rebuild an image from snapshot.debian.org. |
| Use sbuild (or a clean chroot) to build our .debs (our note) | Watch | Package CI | A clean, recorded environment is the basis of a matching rebuild; check what our package CI uses first. |
| Gate releases on "rebuild matches" | Watch | Release ceremony | The talk defers this for Debian; for us it is a later goal once two independent builders exist. |

## Debian packages, tools and commands named
- dpkg / dpkg-buildpackage — builds .deb files; in Debian (talk discusses patching it; the part that packs the .deb itself is mentioned without a name).
- sbuild — clean-room package builder; in Debian.
- proot — fake-root and path tool using ptrace; talk mentions using it, does not discuss packaging.
- tar (--mtime option) — archive tool; standard.
- ar (deterministic D / U modes) — archive tool from binutils; standard.
- debhelper (dh) — packaging helper; in Debian.
- "dh strip non-determinism" — proposed new helper; later became strip-nondeterminism (our note).
- dh-buildinfo — records the build environment inside the .deb; talk says it is an existing package.
- .buildinfo / .changes / .dsc — Debian file types; .buildinfo is proposed here.
- snapshot.debian.org — archive of every past package; named as the way to recreate environments.
- Javadoc, Maven, gettext, k3b, OCaml — upstream tools with timestamp problems, mentioned in passing (some names UNCERTAIN).

## Open questions and things to verify
- This is from 2014. Much has changed: .buildinfo files are now standard in Debian, SOURCE_DATE_EPOCH is a cross-distro standard, and strip-nondeterminism is in Debian. Verify current details against the reproducible-builds.org docs before quoting the talk.
- The build-path idea: Debian later moved towards making builds path-independent rather than forcing one path (our note, verify).
- Whether debian/rules may rely on the timestamp variable was agreed in the room; the exact final name is not stated in the talk.
- Several names are unclear in the audio: "Lenore" is likely Lunar (UNCERTAIN); "Nembo" and the OCaml/k3b remarks near the end are UNCERTAIN.
- Does our package CI build our .debs in a clean, recorded environment? Not checked here.
- The privacy point (user name, kernel version leaking into build records) matters for us too: check what our SBOM and build logs expose before publishing them.

## One line from the talk
"Given equivalent effort, prefer the thing which produces deterministic behavior."
