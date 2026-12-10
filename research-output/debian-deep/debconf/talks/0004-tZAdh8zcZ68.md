<!-- SPDX-License-Identifier: Apache-2.0 -->
# New Directions in Rust packaging - workshop

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=tZAdh8zcZ68 |
| Event and speaker | A discussion session ("BoF") at a Debian conference; the event name and year are not stated in the talk. The host is not named. People named in the room: Jonas (heard as "Yonas", author of the dh-rust fork), Fabian (Rust toolchain and debcargo), Peter, Ollie (moderator), Nikos. |
| Length | 46 minutes |
| Area | pkg |
| Transcript source | YouTube auto-captions (errors in names and terms are possible) |
| Worth for OneMind | 1 — an insiders' debate about how Debian itself packages Rust libraries; almost nothing changes what we build |

## The answer first

This is not a talk. It is a working argument between the two groups that package Rust code inside Debian. The host proposes a new, more automatic way to handle version mismatches between Rust libraries; the Rust team is polite but not convinced. Nothing is decided.

For OneMind the useful part is small: it confirms that Rust in Debian is a moving target during the "forky" cycle (the release after Debian 13), so we should keep building our own Rust code (the desktop app) with our own locked dependency list and not lean on Debian's Rust library packages.

## What the talk says

- [00:10] The host says up front that this is a meeting for people who already do Rust packaging, not an introduction. He has used both Debian workflows: the Rust team's one (built around the tool debcargo) and Jonas's one (built around dh-rust), and prefers the second.
- [02:10] The pain point he wants to fix is "transitions": when a Rust library (a "crate") gets a new incompatible version, many other packages must be hand-patched so their stated version needs match what Debian has.
- [03:08] His proposal, part one: for library packages, stop running cargo (Rust's build tool) during the package build. A Rust library package in Debian only ships source code anyway, so building the package would be pure file shuffling. Real testing would move to autopkgtest (Debian's after-install test system).
- [03:54] A Rust team member explains what happens today. If the crate has no test-only dependencies, the build compiles it and runs its tests with default features. If it has test-only dependencies, the build only checks that the crate compiles and does nothing with the result. Test-only dependencies are kept out of the build needs because they would create many loops between packages.
- [06:09] A participant (not named at this point; probably Peter, UNCERTAIN) objects: relying only on autopkgtest has a migration trap. A package that never built on a weak architecture (riscv64 is the example) does not block the move into "testing", but a new package whose tests fail there may block. The room disagrees on whether this was changed recently; the host says they may need to ask the release team. UNCERTAIN which side is right.
- [08:39] A Rust team member (probably Fabian; the captions do not label speakers, UNCERTAIN) warns that removing the build-time check would leave quite a few crates with no test coverage at all, because autopkgtest does not work for every crate.
- [09:17] Jonas adds that build-time tests already cover only the default feature set, not the optional features. He also claims the Rust team tests unoptimised builds; a Rust team member disputes this and says the build runs in release mode. Not settled in the room.
- [11:06] Proposal, part two: rewrite each crate's dependency file (Cargo.toml) automatically at install time, using a dpkg trigger (a hook dpkg runs after packages are installed). Each library would ship a small file saying where its real incompatible breaks are; the hook would loosen the version needs of everything that uses it. The base64 crate split (0.13 versus 0.2x) is the worked example.
- [13:56] Objections: files on disk would differ from what the package shipped, so nobody could tell what came from where; it is more complex than editing one version number in a patch; and newcomers from the Rust world understand a simple patch but not this.
- [19:31] A deeper objection: today Debian assumes an upstream version break may matter and checks. The proposal flips this to assuming it works. Then nobody checks until something visibly breaks. The host agrees the archive would be more broken, and says packages could opt to stay strict.
- [23:59] The Rust team's own answer to the same pain: teach debcargo to generate those routine patches itself from a short declarative setting, since it already understands Cargo.toml.
- [25:58] A participant who maintains a downstream distribution (probably Peter; UNCERTAIN) calls the proposal a step back: he wants dependency facts in normal Debian package metadata where build tools and automatic rebuild tools can see them, not in a Rust-only side file.
- [30:36] Outcome: the host may write the idea up and try it in dh-rust. The Rust team is fine with that as long as packages stay compatible, and would consider carrying the small metadata file if it does nothing for their own tooling, after a team discussion.
- [33:50] A Rust team member (probably Fabian; UNCERTAIN) on package metadata size: after criticism and an agreement with the archive administrators (FTP masters), the team now mostly ships one library package per crate. Next step, proposed for the start of the forky cycle: drop the "fully versioned provides" (extra virtual names), which removes about a quarter of the generated ones. Making "collapse features" the default is planned but nobody has done the switch-over yet.
- [41:31] Nikos describes the hard case: packages that are mainly another language but contain some Rust. He patches Cargo.toml and the Debian control file by hand, in a loop, until it builds. The Rust team points to a new helper that reads a Cargo.toml and prints the build dependencies; nested crates and test or build-script dependencies are not supported yet.
- [44:10] A licence snag ends the session: the Rust team's tooling is MIT-licensed like most Rust tooling, the fork moved to GPL, so the fork's patches would need relicensing or a team decision before they could be taken. The team member stresses they have not said they would reject them.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep building the desktop app's Rust code from our own locked crate list (Cargo.lock, `--locked`), not from Debian's `librust-*-dev` packages | Take (we already do this) | Desktop app build, CI | Debian's Rust library packaging is being reworked and is argued over; our lock file is stable and reproducible. (our note) |
| Do not package our own Rust code with debcargo or dh-rust | Not for us | Our .deb packages | Both tools assume every crate is already a Debian package. We ship one application, not hundreds of libraries. (our note) |
| If we ever put a Rust binary into the image as a .deb, record the crates it was built from in the SBOM | Adapt | SBOM, CVE scan gate | Rust code is linked statically, so the package list alone hides what is inside. The talk shows Debian itself struggles to track this. (our note) |
| Watch the forky changes: dropped versioned provides, "collapse features" default, the dependency-printing helper in debcargo | Watch | Future base upgrade (Debian 14) | They change package names and metadata that any Rust-related build dependency of ours would use |
| Note the licence lesson: mixing MIT tooling with GPL patches blocks code flow | Watch | Licence tracking | Same class of problem our licence gate exists for; a reminder to check licences before adopting a fork. (our note) |

## Debian packages, tools and commands named

- debcargo — the Rust team's tool that turns a crate into a Debian source package; in Debian (per the talk it also has a config file per package).
- dh-rust — Jonas's fork of the debhelper add-on for Rust builds; used in Debian packages (the captions wrongly call it a fork of debcargo; UNCERTAIN).
- cargo — Rust's build tool and dependency manager; in Debian.
- Cargo.toml — the file where a crate lists its dependencies (heard as "cargo tunnel" and similar).
- autopkgtest — Debian's test system that runs tests against installed packages; in Debian.
- britney — the program that decides when a package moves into "testing"; Debian infrastructure.
- dpkg triggers — hooks dpkg runs after installs; part of dpkg.
- quilt — the patch-stack tool used for Debian patches; in Debian.
- `librust-<name>-dev` packages — Debian packages that carry Rust library source code.
- debcargo's dependency helper (heard as "cargo dependencies") — prints build dependencies from a Cargo.toml; exact command name UNCERTAIN.
- Crates mentioned as examples: base64, nix, and one heard as "web" with very many features (probably web-sys; UNCERTAIN).

## Open questions and things to verify

- Does a new package whose autopkgtest fails on one architecture block migration to testing? The room disagreed. Check with the release team documentation before relying on either answer.
- Was the dpkg-trigger scheme ever written up or tried? The host only says a write-up may follow.
- Did the Rust team drop the fully versioned provides and flip "collapse features" in forky? Planned, not done at the time.
- The event and year are not stated. Mentions of the "forky cycle" and a recent freeze place it shortly after the Debian 13 freeze (our note).
- Names are from auto-captions: "Yonas" is very likely Jonas; "Ollie", "Peter" and "Nikos" are as heard. UNCERTAIN.
- The exact name and current feature set of the debcargo helper for non-debcargo packages should be checked in the debcargo documentation.

## One line from the talk

"This is not a talk."
