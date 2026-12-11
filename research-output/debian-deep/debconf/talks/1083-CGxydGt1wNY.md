<!-- SPDX-License-Identifier: Apache-2.0 -->
# Scibian, a distro for industrial R&D and engineering

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=CGxydGt1wNY |
| Event and speaker | DebConf17; a Debian contributor who works at EDF (French electricity company), name heard as "Mehdi Dogui" (UNCERTAIN spelling) |
| Length | 43 min |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — a clear case study of a long-lived Debian derivative: what to keep stock and what to add |

## The answer first
A large company runs its own light Debian derivative (Scibian) on about 1,500 workstations and 4,000 cluster nodes. They keep Debian's kernel and packages untouched and add an overlay repository on top. For OneMind this is a working model for "Debian first, small overlay" and for rules on third-party add-on packages.

## What the talk says
- [00:45] EDF has used an internal Debian-based distro since 2003. They are now publishing it so other industries can share the work.
- [06:10] It is not a fork. They use Debian stable (or old stable), Debian's own kernel, and no rebuilt kernel modules. They add customisations only (directory login, printers, newer drivers; the directory server name was garbled in the transcript, so "directory login" is UNCERTAIN).
- [08:07] Why Debian: one OS everywhere (workstation, server, cluster) gives full binary compatibility, so engineers do not re-port code. Debian also has the widest science package set ([09:00]) and a modular installer ([10:26]).
- [12:37] Why a derivative: longer support than Debian gives (they still support Squeeze, about eight years in total), their own security team, and newer hardware drivers (InfiniBand, OmniPath, NVIDIA) that stable does not ship.
- [16:39] Their own repository is not bound by Debian's backports rules, so they can pick any useful newer version of a package.
- [18:41] When the base release ends support, an app uploaded for one Scibian release is also built as a compatibility package for the other releases, so engineers upload once.
- [19:44] Business apps are uploaded by engineers under strict rules: no maintainer scripts, no services, files only under /opt. The build system checks the rules, publishes passing packages and removes failing ones, and makes each package available for every Scibian release.
- [29:13] They also give a standard recipe for installing a cluster and a Puppet-based deployment code base (Puppet-HPC) that keeps shared code public and private data separate (the data layer was heard as "Yara", probably Hiera, UNCERTAIN).
- [25:37] At the time of the talk the Scibian package repository was not yet published (planned for autumn). Hardware makers often have not heard of Debian ([23:51]) and ship their driver stacks as tarballs; the speaker wants repositories instead ([34:54]).
- [37:09] Q&A: they will not diverge from Debian's kernel, to keep one binary stack; vendor stacks are back-ported to it. Skipping a Debian release made app porting harder. Prebuilt packages performed about the same as local builds. They use Slurm for job scheduling.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep the Debian kernel and packages unchanged and put our changes in a small overlay repository | Take | Image build, our own .deb packages | Proven for thousands of machines over many years; matches our Debian-native-first rule |
| Copy the add-on package rules: files under one folder, no maintainer scripts, no services, automatic rule check on upload | Adapt | Signed add-on kits, Market, CVE and licence gates | Makes third-party kits safe to install and easy to roll back (our note: kits run in k3s, so the rules suit packs more than apps) |
| Plan upgrades release by release rather than skipping one | Take | Release plan, A/B updates | Their skip of one release was painful |
| Cluster-style deployment with Puppet | Not for us | Fleet roles | We use images and RAUC, not config management |

## Debian packages, tools and commands named
- Debian stable and old stable, Debian LTS, the Debian kernel
- Puppet (Puppet-HPC); Hiera UNCERTAIN (heard as "Yara")
- Slurm
- OFED (InfiniBand software stack)
- Lustre, GPFS (storage stacks they port)
- debian/rules ("packaging helpers" said to be easy; debhelper itself is not named, our note)

## One line from the talk
"We don't fork Debian."
