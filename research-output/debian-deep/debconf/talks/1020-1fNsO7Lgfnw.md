<!-- SPDX-License-Identifier: Apache-2.0 -->
# Parsing Posix [S]hell

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=1fNsO7Lgfnw |
| Event and speaker | A Debian mini-conference in Hamburg, 2018 (the recording header gives May 2018; the talk says DebConf follows in August); two speakers, named in the captions only as "Ralph" and "Jan" (spelling UNCERTAIN). |
| Length | 44 min |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a good warning about how risky package install scripts are, but the tool is research work that is not ready to use |

## The answer first
Debian packages carry small shell scripts (preinst, postinst, prerm, postrm) that run as root on every install, upgrade and removal. The talk shows why checking them by machine is very hard, and presents an early parser called Morbig. For OneMind the lesson is to keep our own package scripts tiny and simple.

## What the talk says
- [00:28] A five-year research project studies Debian "maintainer scripts" (the four scripts above). They run as root, in many different machine states, so mistakes can hit every machine.
- [03:00] Example bug: a sendmail-related package failed to uninstall because its removal script deleted files of size zero with find and xargs. The author assumed a folder can never have size zero. On Btrfs it can, so one user was stuck. Ordinary install tests did not catch it. Testing alone is not enough.
- [05:28] In late 2016 there were about 32,000 maintainer scripts across more than 50,000 binary packages. Almost all are POSIX shell; about 300 say bash; a few are Perl; one is a compiled program.
- [11:19] The second speaker explains why a trustworthy parser is hard: the standard's grammar is informal and sometimes contradictory [12:12], reading words depends on parsing context [13:00], and a newline has four different meanings [18:21].
- [21:10] A quiz shows how backslash escaping changes with nesting in quotes and sub-shells: it takes six backslashes to print two in dash.
- [25:54] "alias" makes static parsing undecidable, because an alias can change how the following text is read. Luckily this does not occur in the Debian script corpus.
- [27:48] Dash and bash have hand-written C parsers (about 1,600 lines for dash). The team instead uses a parser generator (Menhir) fed with the standard's own grammar, with a lexer and parser that talk to each other. The tool, Morbig, outputs a JSON syntax tree and parses the whole Debian corpus in about nine seconds.
- [38:30] It cannot yet find bugs like the sendmail one; that needs a later step (symbolic execution) [39:01]. Asked if a better language than shell is needed for these scripts, the speaker says yes, but it is unclear what it would be [40:46].
- [42:02] Their statistics suggest a small subset of shell covers almost all scripts, and the rest are too complex to maintain and should be rewritten. A first Morbig release was planned for June [37:51].

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep our own .deb maintainer scripts minimal; prefer declarative files (systemd units, tmpfiles, sysusers) over shell | Take | Our own .deb packages | Fewer root scripts means fewer surprises, and a read-only root makes install-time scripts a poor fit anyway (our note) |
| Run shellcheck on every script we ship | Adapt | CI package gate | Cheap guard until better tools exist (our note) |
| Test package removal and upgrade on odd file systems (Btrfs) | Adapt | QEMU boot batteries | The sendmail bug shows file-system assumptions break scripts; which file systems we test is (our note) |
| Follow the Morbig results | Watch | Package quality checks | May become a lint step later |

## Debian packages, tools and commands named
- preinst, postinst, prerm, postrm, dash, bash, find, xargs, rm, alias, Menhir (parser generator), Morbig (the parser), Bison/Yacc/Lex, Btrfs, piuparts (install/remove tester), popcon (usage counts).

## One line from the talk
"Testing is not enough."
