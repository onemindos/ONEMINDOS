<!-- SPDX-License-Identifier: Apache-2.0 -->
# The Challenges of Licensing in Debian

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=YrODkB3Yt8s |
| Event and speaker | A computer science professor at the University of Victoria, Canada (name not stated in the talk). The archive path in the transcript header points to DebConf10 (2010). |
| Length | 58 minutes |
| Area | legal |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — good background on why licence data is messy; no tool or Debian feature we can wire in directly |

## The answer first
This is a research talk about how hard it is to know the licence of every file in a big software system. It gives OneMind a clear warning: our "licence tracking" must work per file and per component, not from a single label. It does not hand us a tool we can install today.

## What the talk says
- [03:40] Almost nobody builds software from scratch. Anyone shipping a system must ask three things: do we honour every part's licence, can we use this part in our product, and was code copied (cloned) with its licence notices removed.
- [07:50] Dependency data (what a package needs to run) is useful but not made for licence checks. It may list more than needed and says nothing about how parts connect, for example running a program from the command line versus linking its library into your code.
- [11:20] The smallest unit to judge is the single source file. A licence can be one licence, a choice between licences ("or"), or a bundle where all apply ("and"). These can be nested.
- [14:40] Reading a file's licence by text search is hard. People fix spelling, add exceptions, or write "see the COPYING file". One file had nine licences. A file that says "this is not GPL" fools simple searches.
- [20:00] The speaker's team wrote their own detection tool because the existing tool (FOSSology) sometimes guessed wrongly. Theirs says "I don't know" instead of guessing. Common tools often miss the licence version, which matters (GPL 2 is not GPL 3).
- [22:20] In a scan of Debian, about a third of files had no licence at all. Copy-pasted headers spread mistakes, such as a licence name that does not exist.
- [27:50] Fedora states a licence for each binary package; Debian did not at the time. Comparing the two found stale or wrong entries after upstream licences changed.
- [39:30] Advice to Debian maintainers: record licences as part of packaging, ask upstream to use the standard wording, split binary packages so each has one effective licence, and write down unresolved cases. 
- [35:13] A licence mistake can normally be fixed only by the copyright owners, so upgrading a licence can mean hunting down old contributors. In the questions, an audience member added that law differs by country, so tools only give a starting point and a human must decide; the speaker agreed.
- [45:16] An audience member pointed to a proposal for a machine-readable Debian copyright file; at the time the files were free-form. The speaker also wanted the licence statement in every source file in the standard wording of the licence's author (54:32), because files get copied around.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Treat licence data per file and per package, never from one summary label | Adapt | Licence tracking, SBOM | Labels like "GPL" hide exceptions and mixed files |
| Keep a human review for any "mixed" or "unknown" package (AGPL/non-free flagging is our note) | Take | Licence gate before release | Tools give a start; the talk says final calls are human |
| Put a standard licence line (SPDX) in every file of our own code and kits | Take (our note) | Our own .deb packages and kits | The talk says files get copied, so each needs its own clear licence statement |
| Prefer packages with one clear licence per binary package | Watch | Our own .deb packages and kits | Splitting packages keeps our own licence story simple |

## Debian packages, tools and commands named
- fossology (licence scanner, named for comparison)
- ohcount and oslc (named as low-precision licence counters; spelling UNCERTAIN)
- SPDX (a standard way to state licences in files; the speaker says a spec was due that year)
- Debian machine-readable copyright format (raised by an audience member as a proposal)
- Fedora spec-file licence fields (as a comparison)

## One line from the talk
"We're more like the police." (said by the speaker, quoting a colleague, about researchers who only look for inconsistencies)
