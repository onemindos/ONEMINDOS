<!-- SPDX-License-Identifier: Apache-2.0 -->
# Skills exchange: triaging large numbers of failures

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=51ejJCV0fcc |
| Event and speaker | DebConf25 skills-exchange session (BoF style); two Debian developers show their own tools (names not clearly stated in the talk; first speaker appears to be called Antonio) |
| Length | 31 min |
| Area | test |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a handy method for sorting many build or test failures, but it is Debian-archive work, not OS-image work |

## The answer first
This talk shows how Debian developers sort hundreds of failed builds and failed package tests quickly. The tools match log text to known error patterns and file bug reports in bulk. OneMind can borrow the idea for its own CI logs, but nothing here changes what we build.

## What the talk says
- [00:14] The first speaker uses a set of scripts called "collab QA tools" (prefix cqa, kept by a developer called Lucas; surname not stated in the talk). They work on any pile of logs: build logs, autopkgtest (Debian's package test runner) logs and others.
- [01:27] He added autopkgtest support and a new script that automates a loop he had described in a blog post years ago.
- [02:17] Demo: uploading a package to "experimental" triggers tests of everything that depends on it, as a rehearsal of what would happen in unstable. He had downloaded the failed logs (31 of them, per [09:13]).
- [04:35] The tool holds a big list of regular expressions (text patterns) that find the real cause in a long log. Adding a new pattern for a new language is easy.
- [05:14] It pulls existing bug lists, so a failure can be tied to a bug already filed. [09:45] It remembers which logs were handled between sessions, so you can stop and come back later.
- [09:13] Result: most of the 31 failures had one root cause, a newer CMake refusing very old minimum-version settings. One template, many bug reports.
- [12:26] The second speaker (Paul, UNCERTAIN) shows personal scripts that read Britney's "excuses" file (the report on why packages cannot move to testing) and draft bug mails. He still presses send by hand every time.
- [19:31] For autopkgtest logs the tool picks the last error near the bottom; for build logs, usually the first. When many failures share one cause (for example a Ruby transition), the first bug's template is checked by hand and the rest are sent with little review.
- [25:05] Another participant shows a log scanner from the same tool set that groups failures by category (build dependency, compiler error, unknown). Compiler-error matches are reliable enough to file in bulk; "unknown" ones need a human look.
- [28:25] Each new pattern can be tested against a stored set of old build logs, like a regression test suite.
- [29:19] Possible next step: move these tools back into the Debian archive (they were removed earlier); the devscripts package already has a tool to list build-failure bugs.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Group our CI and QEMU boot-test failures by a short list of error patterns before a human reads them | Adapt | Testing (T1-T5 batteries, CI) | Same idea: one root cause often explains many red runs |
| Keep a folder of old failing logs as a regression set for the pattern list | Adapt | Testing | Lets us add a pattern and prove it does not break older matches |
| Use the Debian tools themselves on our logs | Watch | Testing | Built for Debian package logs; our logs are different (our note) |
| Archive-wide bug filing and migration excuses | Not for us | none | We are not a Debian package maintainer for most of this |

## Debian packages, tools and commands named
- collab-qa-tools (cqa scripts, e.g. a log scanner and an annotate script)
- autopkgtest
- britney (migration tool) and its excuses file
- devscripts (a tool for listing build-failure bugs, name not clear in transcript, UNCERTAIN)
- Debian bug tracking system (BTS) and UDD (Ultimate Debian Database)
- CMake (cause of the demo failures)

## One line from the talk
"it's really easy to add new regular expressions"
