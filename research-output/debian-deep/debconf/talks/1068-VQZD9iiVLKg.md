<!-- SPDX-License-Identifier: Apache-2.0 -->
# Debbugs: 22 years of bugs

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=VQZD9iiVLKg |
| Event and speaker | The speaker presents as the main developer of Debbugs (the bug tracker's software) and says his day job is bioinformatics. His name is garbled in the transcript, so it is not stated reliably. The event is not stated in the talk (the archive link in the header points to DebConf17). |
| Length | 39 min |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 1 — about the Debian bug tracker's own software; no direct use for our OS |

## The answer first
The talk is a status report on Debbugs, the software behind Debian's bug tracker (the BTS). It gives bug statistics, new features, and a call for helpers. It gives OneMind almost nothing to build. The one useful point is how bug numbers and tags work, if we ever report bugs to Debian.

## What the talk says
- [03:07] The tracker started in 1995 and holds about 870,000 bugs. New reports arrive at a steady rate of roughly 134 a day. The speaker predicted bug 900,000 in 2018 and bug 1,000,000 around 2020.
- [05:23] Closing is slower than opening, at about 96 bugs a day. This counts bugs archived after being fixed for a while, not the moment of the fix.
- [06:28] How it works: a web front end (CGI scripts) and a mail back end that handles every command by email. Bugs sit in flat files with indexes. Web queries are fast only when an index exists for them. A mirror serves the web pages so the mail machine is not loaded.
- [08:23] Five-year side project: add a SQL database (in Perl with DBIx::Class, loaded into PostgreSQL). It would allow queries the web page cannot do, such as "bugs in stable but not in testing". Not yet wired into the web pages. [27:44] In the Q&A he says the file back end stays, because it is mature, simple and robust.
- [14:08] New: long mail lines are wrapped so reports are readable. All links now use HTTPS. Page caching uses ETags. A new "accessibility" tag exists, and a "newcomer" tag marks bugs good for a first contribution.
- [20:50] Helping: the code is public. A "local debbugs" helper downloads some bugs by rsync and runs a small local web server, so anyone can test changes to the web scripts.
- [31:48] Questions: newcomers find email-only reporting hard. The speaker would accept a small web form that turns a report into an email (with an email round trip to prove the sender is real).
- [29:11] A cleaner URL scheme (no cgi-bin part) and a JSON output are wanted; the speaker agrees but lacks time.
- [36:55] The project has few helpers (a "bus factor" worry), and the GNU project also runs a Debbugs instance.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Use `reportbug` and the BTS tags when we hit a Debian bug in our image | Take | Image build, upstream relations | (our note) Cheap way to get fixes back into Debian; keep a patch note in our own docs too. The talk only shows that the tracker uses tags such as patch and newcomer. |
| Run our own Debbugs for the box or Market | Not for us | Market, support | (our note) Heavy Perl and mail setup; use GitHub issues. |

## Debian packages, tools and commands named
- debbugs (the BTS software; local debbugs helper, debbugs-loadsql)
- bugs.debian.org, release-critical bug list
- PostgreSQL, DBIx::Class (Perl), rsync
- Apache with disk caching
- dak and britney (testing migration, named in the system diagram; spelling UNCERTAIN)
- UDD (ultimate Debian database)
- reportbug (named as the user tool that mails reports)
- gnuplot (statistics plots)

## One line from the talk
"Everything should be SSL."
