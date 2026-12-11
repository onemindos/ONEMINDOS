<!-- SPDX-License-Identifier: Apache-2.0 -->
# Exploring Kubernetes in Debian: A Call to Support

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=ogSM_c7ajnM |
| Event and speaker | DebConf24 (from the archive link); speaker introduced as Arthur, Debian contributor since 2019, Debian Maintainer, engineer at AWS |
| Length | 19 |
| Area | cont |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — confirms Kubernetes tooling in Debian is thin and vendored, so our upstream k3s with pinned checksums stays the right call |

## The answer first
The talk is a call for help: a one-person Debian Kubernetes team was formed to package Kubernetes tools without bundled ("vendored") Go code.
At the time only about five packages had moved to the team; kubectl in Debian still bundled its dependencies, and there was no plan for security support in stable.
For OneMind this confirms our house-rule exception: Debian has no native k3s, so we fetch upstream k3s, check its hash, and must track its security fixes ourselves.
Most useful thing: keep k3s pinned by checksum and add it to our CVE and SBOM process as a non-Debian component with its own update watch.

## What the talk says
- [00:39] The speaker introduces himself: Debian contributor since 2019, Debian Maintainer that year, working at AWS.
- [01:30] Agenda: the Kubernetes ecosystem, its release cycle, other Kubernetes distributions, what Debian has, and the new Debian Kubernetes team.
- [02:01] Kubernetes runs containers across a cluster of machines. Google created it, based on its internal Borg system; most code is Apache 2.0. It is one huge repository ("monorepo") with many dependencies copied into a vendor folder.
- [02:52] A control plane (the managing part) runs pods (groups of containers) on worker nodes; each node runs pieces like kubelet and kube-proxy. All these parts would need packaging for a full cluster in Debian.
- [03:23] Kubernetes releases about every four months, with several versions supported at once and ongoing patch releases for bugs and CVEs (published security flaws).
- [04:26] Smaller distributions exist: Canonical's MicroK8s and Rancher's k3s strip Kubernetes down to run on one machine or with fewer resources.
- [04:53] In Debian, the "kubernetes" source package mainly gives kubernetes-client (kubectl, the cluster command line tool), but it was built with vendored dependencies, not Debian's own libraries.
- [05:34] Go packaging pain: upstreams vendor a lot, so Debian must strip that and package every dependency first; upstreams retag versions and break Go import paths; one repository can hold several libraries with different tags, which is hard with git-buildpackage (gbp). Repacking is constant.
- [07:18] Many parallel Kubernetes releases make CVE fixes and backports hard. He came to DebConf partly to meet the Go team.
- [07:41] He created the Debian Kubernetes team. Top-level tools go there; shared Go libraries stay with the Go team. A key goal is to stop vendoring, because vendored code makes security updates hard.
- [09:42] He migrated existing packages such as kubectx and kubetail (UNCERTAIN name) to the team after asking their maintainers and filing a Salsa transfer request. At the time the team had only five packages.
- [11:01] Team setup on Salsa mirrors the Go team, with a tracker, mailing list, IRC, wiki and a docs site. Salsa issues list each wanted package with its dependencies and what Debian already has.
- [12:34] Demo of a docs page per package: upstream and Debian versions (gathered by scripts), install and usage notes, and links to bug reports.
- [14:08] A contributing guide forked from the Go team; dh-make-golang is used, but not its Salsa repo creation step, as that would create repos under the Go team.
- [15:35] Plans: un-vendor kubectl that year, then tools like Kompose, Kustomize, k9s and Helm (names partly UNCERTAIN). He asks users to request tools via Salsa issues.
- [16:49] Q&A: asked how security support in stable will work for these fast-moving projects, he has no answer yet; it depends on volunteers and sponsors. On autopkgtests, roughly 80 percent run fine; tools like kind (Kubernetes in Docker) are hard to test because they need Docker.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep fetching upstream k3s with a pinned sha256 and air-gap images | Take | k3s, image build | We already do this; Debian has no k3s package and its Kubernetes packaging was very early |
| Treat k3s as a non-Debian component in SBOM, Trivy scans and update watch | Take | Security gate, SBOM | Debian security support does not cover it; we own its CVE fixes (our note) |
| Track k3s upstream releases and patch releases on a schedule | Adapt | Updates (RAUC bundles) | Kubernetes ships often with several supported versions; we must follow their patch stream |
| Do not use Debian's kubernetes-client for anything security-relevant without checking its version | Watch | Admin tools | It was vendored and behind upstream at the time of the talk (our note: check trixie status) |
| Watch the Debian Kubernetes team for packaged CLIs such as Helm or k9s | Watch | Market tooling, CLI | If they land un-vendored in Debian, the house rule says prefer them |
| Package kind or other Kubernetes CLIs ourselves | Not for us | — | No need; k3s ships its own kubectl (our note) |

## Debian packages, tools and commands named
- kubernetes (source) / kubernetes-client — gives kubectl — in Debian, vendored at the time
- kubectl — Kubernetes command line tool — via kubernetes-client
- kubelet, kube-proxy — node components of Kubernetes — talk says they would need packaging
- k3s — Rancher's small Kubernetes — mentioned as a distribution, not as a Debian package
- MicroK8s — Canonical's small Kubernetes — not described as in Debian
- kubectx — switch cluster contexts — in Debian, moved to the team
- kubetail — tail logs of many pods — in Debian, moved (UNCERTAIN name)
- kubecolor — coloured kubectl output — in Debian, needs updating (UNCERTAIN name)
- kind — Kubernetes in Docker — named as an example of a tool whose autopkgtests are hard (whether it is packaged is not stated)
- helm, kustomize, kompose, k9s — Kubernetes tools — planned, not yet in the team
- dh-make-golang — start a Go package — in Debian
- git-buildpackage (gbp) — Debian packaging with git — in Debian
- autopkgtest — Debian package tests — in Debian

## Open questions and things to verify
- How far the Debian Kubernetes team got after 2024 (kubectl un-vendored? Helm packaged?) is not in the talk; check trixie (our note).
- Security support for these packages in stable had no answer at the time.
- Several tool names (kubetail, kubecolor, Kompose, k9s) were heard unclearly and are UNCERTAIN.
- The "about five packages" and "about 80 percent of autopkgtests pass" figures are the speaker's rough numbers.
- Whether a k3s package for Debian was ever planned by the team was not mentioned (our note: worth a quick check before each major release).
- How Debian would handle several Kubernetes versions supported at once inside one stable release was left open.

## One line from the talk
"I'm the only one in the team, so come join me."
