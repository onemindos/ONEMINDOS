<!-- SPDX-License-Identifier: Apache-2.0 -->
# Automatic packaging

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=FMZLoVvocMA |
| Event and speaker | DebConf15 (named in the archive link of the transcript header); the speaker is not stated in the talk |
| Length | 46 minutes |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — useful background on tools that turn upstream metadata into .deb files; little for the image itself |

## The answer first
This is a discussion session, not a talk with slides. Debian teams compare tools that generate Debian source packages from language registries (Ruby gems, Perl CPAN, Go, Haskell, npm and others).
For OneMind it matters only when we build our own .deb packages: a generator plus a small set of hand-written changes is the pattern to copy.

## What the talk says
- [00:10] The host keeps a wiki page of "auto-packaging" tools (the names are garbled in the transcript; they include dh-make-perl, gem2deb, pypi2deb-style tools, npm2deb, cabal-debian and a Go helper). Each team built its own tool, mostly without looking at the others.
- [01:08] The idea: read the metadata from the upstream language package manager and fill in the Debian control files. Result: a nearly ready source package, the same shape for every package, with the know-how kept in one central tool instead of in every package.
- [02:44] Upsides named: faster packaging of simple packages, an easy path for sysadmins who are not Debian developers, easy local backports, and maybe one common way to ship software inside a company through a local repository.
- [04:02] Downsides named: one more layer to learn, and fewer people who understand the low-level packaging tools.
- [15:33] The Ruby helper installs a test runner as its own binary package. Automatic package testing (autopkgtest) can then run upstream tests without a hand-written test file. The speakers listed the languages autopkgtest handles by itself (heard as Ruby, Perl, Node and DKMS, garbled, UNCERTAIN) and were unsure how Perl does it. For Ruby, a few thousand packages were allow-listed until the helpers started adding the test header.
- [18:53] Copyright files: where upstream metadata states copyright and licence, the tool can write a usable file. For the Debian part, one speaker states that copyright is held by the people named in the Debian changelog, so nobody must edit the file. License checks from devscripts and a Perl "license reconcile" tool were mentioned.
- [30:55] A tool called "deptry" (UNCERTAIN spelling) stores only the hand changes to generated files, not the generated output. It also picks the right generator. The author wants a new maintainer. Another approach (a 3-way merge of a fresh generated tree) was described at [37:18].
- [28:23] fpm, a tool from outside Debian, turns a directory into a .deb with one command and is popular (it also runs on macOS), but the speaker calls its packages poor: no dependency generation and almost no config-file handling.
- [13:56] A Haskell maintainer maps upstream names to Debian package names using an extra field in the binary package control data (field name garbled, UNCERTAIN), instead of guessing with apt-file.
- [41:15] On the long tail: one speaker wants more packages in Debian (reproducible builds, CI, sources kept safe). A warning: adding a package is now easier than maintaining one, so people add and vanish. At [42:37] the local repository advice was apt-ftparchive plus GPG, or reprepro.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep generated packaging files out of git; store only our hand edits, or regenerate each build | Adapt | Our own .deb packages and kits | Less drift, easier updates; matches the "generate, then patch" pattern |
| Use reprepro or apt-ftparchive (signed with GPG) for our own package repository (our note) | Watch | Image build, signed update chain | Talk confirms both work; our pinned snapshot setup may already cover this |
| Do not add packages we cannot maintain (our note) | Take | Market and kit catalogue | Warning that adding is cheaper than maintaining fits our small team |
| Ruby, Perl, Haskell packaging tool details | Not for us | n/a | (our note) We ship Python, Go and k3s apps, not Debian-archive language libraries |

## Debian packages, tools and commands named
- dh-make-perl, gem2deb, npm2deb, cabal-debian, dh-make-golang (names partly garbled), dh-make, dh-elpa, mh_make (Maven)
- debhelper (dh), cdbs, autopkgtest, autodep8 (UNCERTAIN: heard as "AutoDepH")
- devscripts (licensecheck), license-reconcile, apt-file, apt-ftparchive, reprepro, gpg
- fpm (non-Debian tool, judged to make poor packages), cme (config editor), meld (UNCERTAIN, the transcript says only "graphical diff/merge tool"), deptry (UNCERTAIN)

## One line from the talk
"because we actually have a way to scale"
