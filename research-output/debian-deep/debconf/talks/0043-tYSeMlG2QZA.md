<!-- SPDX-License-Identifier: Apache-2.0 -->
# Automating "downstream" Debian package builds and updates in CI

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=tYSeMlG2QZA |
| Event and speaker | A Debian conference session; event name and year are not stated in the talk. Speaker: Matthew Vernon, introduced as a Debian member of more than 25 years and current chair of the Debian Technical Committee; he works for the Wikimedia Foundation. |
| Length | 30 minutes |
| Area | pkg |
| Transcript source | YouTube auto-captions (errors in names and terms are possible) |
| Worth for OneMind | 4 — a complete, proven recipe for the exact job a Debian-based OS has: carry our own patch on a Debian package and still get Debian's security fixes automatically |

## The answer first

Sometimes you need a Debian package with one small change of your own. The hard part is not the first build; it is staying in step when Debian later ships a security fix.
This talk shows a Git-only workflow that does it automatically: one branch follows Debian, one branch holds your changes, a nightly robot merges and rebuilds, and a human approves the move from a staging repository to production.
The single most useful thing to do: adopt this branch, version-suffix and tag convention for every Debian package we patch, built from existing Debian tools (dgit, dpkg-mergechangelogs, mk-build-deps).

## What the talk says

- [00:59] The problem: you run Debian in production and need a package patched or backported (a newer version rebuilt for an older release). You want CI to build it, publish it to your own apt repository, and keep it updated when Debian updates.
- [01:55] It must be self-service. Most colleagues are not Debian experts, and relying on one packaging person does not scale.
- [02:41] Context: the Wikimedia Foundation runs about 2,400 Debian systems, mostly physical, managed with Puppet. Everything is done in Git, in public, on GitLab CI.
- [04:25] A Debian source package can come in several formats, often with "quilt" patches (a stack of patch files inside the package). Cloning a maintainer's repository may give patched code, unpatched code, or only the `debian/` folder. None is reliable.
- [05:05] Solution: dgit, a tool that treats the Debian archive itself as a Git remote. `dgit clone` gives the fully patched, ready-to-build source plus a branch that follows Debian.
- [05:28] Two kinds of branch. A tracking branch (named `dgit/<suite>`) mirrors Debian. A packaging branch holds local changes. The one required edit is a changelog entry with a new version and the target suite.
- [06:02] Version naming: Debian's version plus `+wmf1` for a local change (sorts newer than Debian's), or `~wmf1` for a backport (sorts older than the real version). The number just counts up and is never reset.
- [07:02] When Debian releases a new version, the robot merges the tracking branch into the packaging branch. Both sides always edit `debian/changelog`, so a special merge helper, dpkg-mergechangelogs, is registered with Git; it understands the changelog format and merges it cleanly.
- [09:07] Naming conventions drive the automation: only branches with the agreed name are built, and the suite name at the start of the branch name says which Debian release it follows.
- [10:39] No source package is ever produced. Instead each successful build gets a Git tag named from the version using DEP-14 (Debian's standard way to turn a version into a legal tag name). That tag is how anyone finds the source for a binary; the speaker says this is how they meet their duty to provide source.
- [12:38] The basic pipeline, in containers: read the changelog to learn the target suite, pick the matching base image, install build dependencies, build binary packages only, collect everything listed in the `.changes` file as artifacts, and (if allowed to write) push the tag.
- [14:36] The update pipeline: a scheduled job (nightly is suggested) runs `dgit pull` on each tracking branch. If Debian moved, it commits, which triggers the merge job, which triggers the build and tag. Most nights nothing happens.
- [17:14] Users do not copy any YAML. They point their project's CI setting at one shared file in a central repository, so fixes reach everyone. Settings are a few variables: standard build options, a "no udeb" build profile (udebs are tiny installer-only packages they have no use for), a write token stored as a masked variable, switches for backports and extra repository components.
- [19:34] Security: only projects on an access list, pushing to protected branches, may use "trusted runners". Only builds from trusted runners are picked up for the staging apt repository. The build job signs the `.changes` file with a key held on the trusted runner, and the repository itself is signed.
- [22:39] Staging is deliberate: CI output never goes straight to production. A person tests it and then promotes it. A separate small script polls for finished trusted builds and imports them into reprepro (a tool that manages an apt repository).
- [23:23] After a colleague objected to the workflow, the jobs were split into reusable building blocks, so in-house software with no Debian origin can use a simpler rule: build whenever the changelog changes on the main branch.
- [24:12] Credits to the tools doing the real work: dgit, mk-build-deps (installs a package's build dependencies), dcmd (runs a command on every file named in a `.changes` file), dpkg-mergechangelogs. The code and beginner tutorials are public and patches are welcome.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| For any Debian package we must patch: a `dgit/trixie` tracking branch plus a packaging branch, merged by a scheduled job | Adapt | Our .deb packages, image build | Keeps our change small and visible and pulls in Debian's fixes without hand work. We use GitHub Actions, not GitLab, so we rewrite the jobs; the Debian tools are the same. (our note) |
| Fix one version suffix rule: `+onemind1` for local changes, `~onemind1` for backports | Take | All our .deb packages, SBOM, CVE gate | Anyone, and any scanner, can tell a modified package from a stock one, and apt sorts it correctly. (our note) |
| Register dpkg-mergechangelogs as the Git merge helper for `debian/changelog` | Take | Packaging repositories | Removes the one conflict that happens on every single merge. |
| Tag every successful build with the DEP-14 form of its version | Take | Release process, licence tracking | Gives an exact source for every binary we ship, which is how the speaker's team meets its duty to provide source. Linking it to our AGPL tracking and SBOM is our addition. (our note) |
| Staging apt repository first, human promotes to the release set | Take | Kits, offline packs, update channel | The talk keeps a person between staging and production on purpose. Same idea as our lab ring before live ring. (our note) |
| Sign build output only on trusted runners, fed only from protected branches | Adapt | CI runner pool, signing keys | We have self-hosted runners and owner-held keys; a build key on a restricted runner is separate from the release key ceremony. (our note) |
| Tie the nightly "pull from Debian" to our pinned snapshot bump | Adapt | snapshot.debian.org pins, reproducible build | Our image uses fixed snapshots, so the robot should open a pull request with the merged package and a new pin, not publish by itself. (our note) |
| reprepro as the tool behind our own apt repository | Watch | Kits and package hosting | A search of our OS and CI folders found no apt repository tool yet; reprepro is the Debian-native candidate the talk uses. (our note) |

## Debian packages, tools and commands named

- dgit — use the Debian archive as a Git remote (`dgit clone`, `dgit pull`) — a Debian tool.
- dpkg-mergechangelogs — merges two Debian changelogs; used as a Git merge helper — part of Debian's dpkg tooling.
- mk-build-deps — installs the build dependencies of a package — a Debian tool (in devscripts — our note).
- dcmd — runs a command over all files named in a `.changes` file — a Debian tool (in devscripts — our note).
- reprepro (heard as "rep repo") — manages an apt repository — used for the staging repository.
- quilt — patch stack format inside Debian source packages.
- DEP-14 — Debian's convention for Git branch and tag names in packaging.
- noudeb build profile — a standard switch to skip installer-only packages.
- GitLab CI — the CI system all of this runs on — not a Debian package in this context.
- Puppet — configuration management used on their fleet.
- Debian backports — newer packages rebuilt for the stable release; can be enabled for build dependencies.

## Open questions and things to verify

- The year is not stated. The examples mention the bookworm, bullseye and buster releases.
- UNCERTAIN: exact names of the shared repository, its YAML file and the CI variables (the write token was heard as "DGET CI token", likely `DGIT_CI_TOKEN`); the tag prefix; colleague names heard as "Ewan", "Yelto", "Moritz", "Giuseppe"; the example version number.
- They never build a source package. That is fine for them; (our note) check whether our SBOM, licence tooling or any mirror we publish expects `.dsc` source packages.
- The speaker says the merge is automatic only if you are lucky. The talk does not say what happens when a real conflict occurs; presumably the job fails and a person steps in. We need an alert for that.
- (our note) dgit follows Debian suites, not snapshot.debian.org timestamps. Verify how to make a dgit-based build reproducible against our pinned snapshot.
- (our note) Before building any of this, count how many Debian packages we actually patch today. If the number is zero, set the conventions now and build the robot when the first patch appears.

## One line from the talk

"I just took existing tools and sort of smooshed them together"
