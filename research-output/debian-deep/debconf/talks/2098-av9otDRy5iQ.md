<!-- SPDX-License-Identifier: Apache-2.0 -->
# Custom Debian Distributions

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=av9otDRy5iQ |
| Event and speaker | DebConf8 (2008, per the archive link in the transcript header). Speaker announced as "Andras Stielder" (UNCERTAIN, name is a caption error) |
| Length | 46 min |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a 2008 pitch for Debian "meta packages" per work field; the idea is useful, the tooling is old |

## The answer first
The talk argues that Debian should not fork to serve a special audience. Instead it should ship small "task" lists of packages per work field, built inside Debian. For OneMind this is a reminder to describe each box role (hub, worker, leaf) as a Debian meta package, not as a custom installer. The tools shown date from 2008 and are dated (our note).

## What the talk says
- [01:49] Debian has about 22,000 packages. Real machines use around 1,000. Users need a short, field-specific list, not the whole pool.
- [04:09] Goal: do not derive from Debian. Add small adaptations inside Debian so it fits a purpose (school, medical practice, science). A "Custom Debian Distribution" (CDD) is a subset of Debian, not a separate distro.
- [11:16] Debian is the missing link between upstream authors and users. Packagers improve upstream build systems, and a themed list makes niche software findable.
- [17:09] The core unit is a "task file": a name, a short and long description, and lists of depends, recommends and suggests. A tool (cdd-dev, name partly UNCERTAIN) checks the packages really exist and builds a Debian control file for a meta package (an empty package that only pulls in others).
- [25:35] Rule of thumb: depends become recommends, so the user can remove the meta package. Anything outside the free "main" archive becomes suggests, so the meta package can live in Debian main.
- [26:52] The same task file also drives an installer task list, so a school lab server can pick its job at install time.
- [27:37] Web pages are generated from task files: a bug overview coloured by severity, translation status of package descriptions, new-upstream-version watch, and QA views.
- [35:51] "Prospective packages" list items that have an ITP bug (intent to package) or an unofficial repo. Pages show green for in Debian, yellow for unofficial, red for to-do. A Debian bug-tracker developer in the audience said to reuse the central bug tracker rather than build new overviews [42:42].
- [36:44] A prospective package can carry the URL of an unofficial package or outside repository. It goes in the suggests list, and the user adds one extra source line to install it. This is a pattern for optional add-ons that Debian itself does not carry.
- [44:50] Q and A: the installer should be one switch in the build process, not a fork.

## What OneMind should do with it
| Action | Verdict | Which part of our OS | Why |
|---|---|---|---|
| Model each role (hub, worker, leaf) as a Debian meta package with depends, recommends, suggests | Adapt | Own .deb packages, image build | Matches house rule: use Debian's own mechanism, keep the image list readable |
| Keep non-free firmware and add-ons in suggests or a separate package | Adapt | Hardware support, kits | Keeps the main package clean for the DFSG and licence tracking |
| Generate status pages from the package lists | Watch | CI, SBOM, licence tracking | Idea is sound; build it from our SBOM, not from the old tools |
| Use the old cdd-dev tool itself | Not for us | Image build | A 2008 tool; plain debian/control meta packages are enough for us (our note) |

## Debian packages, tools and commands named
- cdd-dev (name UNCERTAIN)
- Debian Edu, Debian Med, Debian Junior, Debian Science (the example CDDs)
- debian/control fields: Depends, Recommends, Suggests
- Synaptic, apt-get, WNPP/ITP bugs, Debian Description Translation project, Debian QA pages

## One line from the talk
"make it brain-dead easy to install a computer for a specific purpose"
