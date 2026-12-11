<!-- SPDX-License-Identifier: Apache-2.0 -->
# Let's get ready to Go

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=YNBYU7e8xOI |
| Event and speaker | DebConf15 (from the archive link and the demo). Speaker not named; says they are a Debian developer since 2005, DebConf8 and DebConf15 organiser, Google SRE since 2012 |
| Length | 38 |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — mostly a beginner Go language tour; the useful part is the short Q&A on static linking and unversioned libraries |

## The answer first
This is an introduction to the Go language for Python programmers, with a live demo.
Only the last five minutes cover Debian: `golang` is installable, `dh-golang` builds Go packages, and a Go packaging team exists.
The Q&A raises the real problem for a distribution: Go programs are statically linked (each binary carries its own copy of every library), so a library security fix means rebuilding every program.
For OneMind, with a Go daemon and CLI plus k3s and NATS written in Go: plan to rebuild and re-scan Go binaries on every security fix, and do not assume Debian's normal security updates cover them.

## What the talk says
- [00:00] The talk was first given in Bucharest as "an introduction to Go" and renamed for a catchier title.
- [02:02] History: Go was created in 2007 by Robert Griesemer, Rob Pike and Ken Thompson, aiming to be a modern C.
- [03:17] Go is compiled, not interpreted. It does not replace Python; quick prototypes still suit a scripting language.
- [04:04] Search tip: search for "golang", because "go" alone finds nothing useful.
- [04:51] Features: concurrency (doing many things at once), garbage collection (automatic memory cleanup), Unicode, short variable declarations that infer the type.
- [05:26] The compiler catches many mistakes, such as a declared but unused variable. A large standard library comes built in. The Go Playground runs code in a web page and makes shareable links.
- [09:18] Quirks: types are written after the name; a capital first letter makes a function public; no classes, but methods on any type and interfaces matched automatically.
- [14:06] Errors are returned as a second value and checked after every call, unlike try/except in Python. It feels odd at first but is simple.
- [16:08] Goroutines are very cheap threads started with the `go` keyword; channels pass data between them instead of shared memory.
- [17:52] Live demo: building a program with `go build`, a random-number example (forgot to seed it, then seeded with time in nanoseconds), five goroutines finishing in random order, and the channel example from tour.golang.org. Note: math/rand is for casual use; crypto/rand is for security.
- [32:57] Go in Debian: install `golang` for the full toolchain. `dh-golang` builds Go packages; 53 packages used it as of May (the talk's count). The pkg-go team keeps a packaging guide and a shared git area and invites helpers.
- [34:29] Q&A: Go binaries are statically linked; an audience member says this makes Go unsuitable for distributions' security support. The speaker agrees and has no better answer.
- [35:02] Q&A: many Go libraries have no version numbers, so Debian puts git commit hashes in package versions and cannot tell whether a version is good. Many projects vendor (copy dependencies into their own tree).
- [37:09] A comment: Go 1.5 adds shared libraries, so static linking is no longer the only option.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Treat every Go binary we ship (our daemon/CLI, k3s, NATS, Headscale) as needing a rebuild when a Go library or Go itself has a security fix | Take | update pipeline, CVE gate (Trivy) | Static linking means Debian's library update does not fix them; Debian's own release notes limit security support for Go packages (our note) |
| Make Trivy scan the Go binaries themselves, not just the .deb list | Adapt | CI gate, SBOM | Trivy can read Go build info embedded in binaries, so bundled library versions show up (our note, verify our config) |
| Package our Go daemon/CLI as a .deb with `dh-golang` and `debhelper` | Watch | own packages | Debian native first; but vendored modules may be simpler for us than packaging every dependency (our note) |
| Pin Go module versions in go.mod/go.sum and record them in the SBOM | Take | build, SBOM | The talk's "unversioned library" problem is what Go modules later solved; our repo already has go.mod and go.sum |
| Use crypto/rand, never math/rand, for anything secret in our Go code | Take | Go daemon, capability gateway tokens | The demo's own warning; cheap to check in code review |
| Learning Go language basics from this talk | Not for us | — | Dated (2015); the official Go tour is better |

## Debian packages, tools and commands named
- golang — Go compiler and tools meta-package — talk says `apt-get install golang` works in Debian
- dh-golang — debhelper add-on to build Go packages — in Debian (53 reverse build-dependencies in May, per the talk)
- go build — Go's build command — part of golang
- pkg-go team — Debian Go packaging team with a guide and shared git — in Debian
- Go Playground, tour.golang.org, golang.org/pkg — web resources, not packages
- math/rand, crypto/rand, fmt, strings, time, os — Go standard library packages used in the demo
- goroutines and channels — Go's built-in concurrency features, not packages
- vendoring — copying dependencies into a project's own tree; mentioned in Q&A as common for Go
- Go 1.5 shared libraries — mentioned by an audience member as newly available

## Open questions and things to verify
- The talk is from 2015. Go modules, Debian's `Built-Using`/`Static-Built-Using` fields and rebuild tooling have changed the picture since (our note, verify).
- Go 1.5 shared libraries: in practice Debian still builds Go statically today (our note, verify).
- The "53 reverse build dependencies" count is from May of that year; it is now far larger.
- "Robert Grismer" in the transcript is clearly Robert Griesemer.
- Whether we should ship k3s/NATS from Debian packages or upstream binaries is a separate decision; the talk does not cover it.
- Speaker name is not said in the recording.
- Does our Go daemon build record Go version and module list (go version -m) in the SBOM today? To verify in CI (our note).
- When Go itself has a security release, who triggers our rebuild? The nightly Debian check may not notice it (our note).
- Are k3s and NATS taken from Debian packages or upstream releases in our image? Affects who patches them (our note).
- The "pkg-go" team name and guide address are only partly audible; UNCERTAIN.
- Static binaries also make offline packs simpler (no shared library mismatches); a trade-off worth writing down (our note).

## One line from the talk
"Basically, Debian is ready to go."
