<!-- SPDX-License-Identifier: Apache-2.0 -->
# Group: Enterprise Linux vendors and fleet tools

Read and written 2026-12-07. Every page in the source list was read (fetched or seen in search results) on 2026-12-07. **UNVERIFIED** = I could not confirm it from a primary source. Ties to: D-007 (Debian 13 base), the "Debian native first" rule, `research-output/02-competitors/MATRIX.md`. No locked decision is reopened. One flag is at the end.

## The answer first

- **These companies sell trust and long support, not a box for a family.** Red Hat, SUSE and Oracle earn money from companies paying per machine, per year, for 10 to 16 years of patches and a phone number. None of them ships an offline, no-account, owner-holds-the-keys box with a Market and approval-gated AI.
- **The biggest lesson is that their newest products are the same idea as ours.** Red Hat "image mode" (the OS built as a container image, [3]) and SUSE's immutable SLES 16.1 [8] both move to a read-only, image-based, roll-back-able OS. Red Hat's "sealed images" (cryptographic proof the OS files are untouched, generally available in RHEL 10.3, per Red Hat's article of 2026-11-11 [3]) is the thing our Secure Boot lane (Lane S) is building toward.
- **Closest real threat in this group: Red Hat image mode plus RHEL AI**, and SUSE (SLES 16.1 plus Rancher plus Elemental) for edge fleets. Both are enterprise-priced, subscription-gated and account-tied, so they rarely meet a home or field-team buyer.
- **Debian is not a competitor; it is our supplier.** Its security team, point releases (13.8 on 2026-11-21 [11]) and a paid 15-year tail via Freexian (to 2035-06-30 [12]) are what let us promise long life without building it ourselves.
- **The fleet tools show what "enterprise-grade" means later:** staged rollouts, delta updates, audit logs, role-based access, device health and crash data (Mender, Memfault), licence and SBOM reports (FOSSA), and a private network (Tailscale/Headscale). We can copy the patterns; for the network, Headscale is BSD-3 and already in our plan (no Tailscale, per founder decision).

Glossary (first use): **Subscription** = a yearly fee that unlocks updates and support. **LTS** = Long Term Support release. **ELTS** = Extended LTS, paid patches after the free window. **bootc** = a tool that boots a machine from a container image. **A/B update** = two OS copies; update the idle one, switch, roll back if it fails. **OTA** = over-the-air update. **MDM** = mobile/device management. **SBOM** = ingredients list of a software build. **Tailnet** = one private network in Tailscale.

## What we compared against (the repo, checked today)

`docs/leap/STATUS.md` was last generated 2026-11-21 and says its states are "not independently audited", so I claim only what exists as code directories or "done" rows. Present as code: `os/rauc` (A/B updates with health gate), `os/secureboot`, `os/gate`, `os/recovery`, `os/identity`, `cmd/onemindd` (node agent and updater), `cmd/onemind` (CLI), `cmd/onemind-meshd`, `cmd/onemind-box-recovery`, `core/` (gateway). "Done" rows: OS image on Debian 13 with RAUC and health gate (#10), TUF-verified updater (OS-UPDATER, #15), nightly security pipeline with SBOM and CVE/VEX (OS-SECPIPE, #14), gateway with owner-only approvals, ledger and audit chain (#9), scan gate and app pipeline (W2-GW, W2-PIPE). Not done per STATUS: health-gated app updates (CORE-UPDATE-6 "todo"), passkey-signed approvals in the dashboard (CORE-DASH-3 "todo"). The Secure Boot ceremony is still ahead of us (founder notes, Step 5).

---

## Profile 1. Red Hat: RHEL, image mode (bootc), RHEL AI, OpenShift

- **What it is:** The reference enterprise Linux. RHEL 10.3 and 9.9 are covered by Red Hat's developer article published 2026-11-11 (the article gives no separate release date; the exact GA date is UNVERIFIED) [3]. Image mode lets you build, ship and update the host OS as a container image; RHEL AI is a bootable AI-inference platform; OpenShift is its Kubernetes platform (4.22 GA 2026-07-09, Kubernetes 1.35 [5]).
- **Who makes it, money:** Red Hat (an IBM company). Sells subscriptions per system through direct, partners and cloud marketplaces; a free 60-day trial and no-cost developer subscriptions exist [2][3]. Price list not on the page: UNVERIFIED.
- **Base OS and how built:** Derived from Fedora via CentOS Stream. Package-based (RPM, dnf) plus image mode (OCI image `registry.redhat.io/rhel10/rhel-bootc`, [4]). Image mode: transactional updates with rollback (bootc). Sealed images: files locked to fs-verity hashes, boot chain signed with Secure Boot keys, kernel checks protected files on every read; GA in 10.3, tech preview in 10.2 [3]. The customer can use their own keys ("customer-controlled security" [3]).
- **Hardware:** Published: x86_64, aarch64, IBM Power, IBM Z [2]. Minimum RAM for x86_64 install: 1.5 GiB local media, 3 GiB network install [6]. RHEL 10 raises the x86 CPU baseline to x86-64-v3 (Haswell 2013 / AMD Excavator 2015 and newer). Red Hat's own 2024 article only said it was "exploring" this and the plan "may change" [7]; the final RHEL 10 status is confirmed only indirectly: AlmaLinux's default 10 binaries are x86-64-v3 and it adds a separate v2 build [14]. Red Hat's own final statement: UNVERIFIED. Old machines: excluded (this is why AlmaLinux made a separate v2 build [14]). Sells no hardware; certifies partner hardware (list not read: UNVERIFIED). NVIDIA/AMD GPU: supported in RHEL AI (see AI).
- **Apps and extensibility:** Containers (Podman, UBI base images), Flatpak on workstation, RPM app streams (GCC 16, Go 1.27, Rust 1.97, Node 26, .NET 11 [3]). OpenShift has an Operator catalogue (count: UNVERIFIED). No consumer app store.
- **AI:** Shipped: an MCP server for RHEL (GA in 10.3 Extensions repo, local, runs with normal user rights, analyses logs [3]); Red Hat Lightspeed alerts [2]. RHEL AI: 3.2 release notes show a platform built on Red Hat AI Inference Server, AMD ROCm support, no direct upgrade from 1.5 to 3.0 [9]. Red Hat AI 3 (announced Oct 2025) merges Inference Server, RHEL AI and OpenShift AI, using vLLM and llm-d [9]. Local, not cloud-only. RHEL AI 1.x bundled IBM Granite models (open licence) and InstructLab [9]. Latest RHEL AI version and its model licence terms in 2026: UNVERIFIED (docs page returned 403).
- **Offline and sovereignty:** Runs offline once installed, but subscription registration is needed for updates (Red Hat account). Satellite server can mirror for air-gapped sites (not read: UNVERIFIED). Telemetry: Lightspeed/insights opt-in details UNVERIFIED. Keys: customer-held in sealed images [3]; otherwise Red Hat's.
- **Security and privacy:** SELinux on by default, FIPS, crypto-policies, post-quantum algorithms in Go and OpenSSL [3]. No approval gate on AI; the MCP server is read-oriented ("analyzes logs" [3]).
- **Customization and community:** Huge ecosystem. Community upstream: Fedora, CentOS Stream. Stars for bootc, other repos: not read (UNVERIFIED).
- **Licence:** Open-source components (GPL and others). Since 2023 Red Hat publishes RHEL source only through CentOS Stream publicly; paying customers get full source through the portal; downstreams complained [15]. Binaries are under a subscription agreement.
- **Price:** Not published on the product page [2]. Free: developer-for-individuals and business-developer programs [3]. Rest UNVERIFIED.
- **What users love:** Ten-year life cycle with three phases (5 full + 5 maintenance, then extended; extended-life add-on for even minors gets 6 years, terminal .10 gets 9 [1]); certification everywhere; sealed images as a real integrity story.
- **What users complain about:** The 2023 source lockout: "Red Hat strikes a crushing blow against RHEL downstreams" and Rocky/Alma replies [15]. The x86-64-v3 cut-off [7]. Cost: UNVERIFIED with a source.
- **Latest release and date:** RHEL 10.3 / 9.9, 2026-11-11 [3]; OpenShift 4.22, 2026-07-09 [5].

## Profile 2. SUSE: SLE / SLES 16, Rancher, SUSE AI, Elemental

- **What it is:** German enterprise Linux and Kubernetes vendor. SLES 16.0 went GA 2025-11-04; SLES 16.1 was announced "here" on 2026-11-10 [8][16]. Rancher manages Kubernetes fleets; Elemental installs and manages node OSes from Rancher.
- **Who makes it, money:** SUSE (private). Subscriptions for Linux, Rancher Prime, SUSE AI Factory [16]. Prices not on page [8]: UNVERIFIED.
- **Base OS and how built:** Own distribution (openSUSE-built, not Debian/Red Hat derived). 16.1 adopts the immutable, transactional design of SUSE Linux Micro, with a "Standard Mode" for read-write [8]. New installer Agama (browser, API-driven) [8]. Secure Boot signed by SUSE (usual for SLE; page for 16.1 not read: UNVERIFIED). Elemental: OS images built as container images with the Elemental Toolkit [10].
- **Hardware:** Arm "first-class citizen", IBM Power and Z, real-time Linux built in with "zero add-on subscription fee" [8]. Minimum RAM/disk: UNVERIFIED. Does not sell hardware.
- **Apps and extensibility:** Rancher app catalogue (Helm); no consumer store. Rancher: 26.1k GitHub stars, Apache-2.0, v2.16.0 stable (date not shown) [10]. Elemental: 386 stars, Apache-2.0, Rancher plus K3s/RKE2 provisioning [10].
- **AI:** Shipped/near: MCP components in SLES 16.1 are **tech preview**; SUSE AI Factory and "Liz" assistant with OAuth2 for MCP servers announced at KubeCon NA 2026; AI-first Rancher CLI and virtual-cluster mode in **open beta** [8][16]. Local vs cloud: partner list includes AWS, Google, Azure, Oracle [8]. Models and licences: UNVERIFIED.
- **Offline and sovereignty:** Air-gapped installs are normal for SUSE (Rancher air-gap docs not read: UNVERIFIED). Requires a SUSE subscription registration for updates. Strong European "sovereign cloud" marketing: UNVERIFIED with a source.
- **Security and privacy:** Common Criteria, FIPS, live patching (guaranteed 13-month window) [8]. Details UNVERIFIED.
- **Customization and community:** openSUSE community; Rancher is large (26.1k stars [10]).
- **Licence:** Open-source components; SLES binaries need a subscription. Rancher/Elemental Apache-2.0 [10].
- **Price:** Not published [8]. Lifecycle: "planned 16-year" for Standard and Immutable modes [8].
- **What users love:** 16-year plan; Rancher is the default open fleet manager for k3s/RKE2.
- **What users complain about:** UNVERIFIED (I did not reach a forum thread). Early SLES 16 coverage noted sources disagree on dates [16].
- **Latest release and date:** SLES 16.1, 2026-11-10 [8]. SUSE page says 16.1 beta was 2026-05-28.

## Profile 3. Oracle Linux

- **What it is:** A free RHEL-compatible distribution with Oracle's own "UEK" kernel. Oracle Linux 10 GA 2025-06-26 with UEK 8.1 [17]; an Oracle kernel table lists an OL10U2 (10.2) update release (date UNVERIFIED).
- **Who makes it, money:** Oracle. Free to download, use and redistribute without a contract; money from Basic/Premier/Premier Plus support, Ksplice live patching and extended support; Premier support is bundled with Oracle Cloud and Oracle hardware [17].
- **Base OS and how built:** Rebuilt from RHEL sources, package-based (dnf). Kernel choice: UEK 8.1 (default) or Red Hat Compatible Kernel on x86_64 [17]. Image/rollback model: UNVERIFIED (no bootc product seen). Secure Boot: UNVERIFIED.
- **Hardware:** x86_64 and aarch64 [17]; aarch64 ships only UEK [17]. Minimum specs: UNVERIFIED.
- **Apps and extensibility:** Same as RHEL (RPM, containers). No store.
- **AI:** No distro AI shipped that I found: UNVERIFIED. Oracle sells AI in its cloud.
- **Offline and sovereignty:** Public yum server, no account needed [17]. Telemetry: UNVERIFIED.
- **Security and privacy:** Ksplice zero-downtime patching, post-quantum crypto listed in roundups [17].
- **Customization and community:** Small outside Oracle; Alma and Rocky pulled updates from Oracle's sources after 2023 [15].
- **Licence:** Open-source components; free binaries [17].
- **Price:** Free; support tiers paid, price UNVERIFIED.
- **What users love:** Free with no registration [17]. Oracle says Premier Support runs 10 years from release (so about June 2035, my inference); the Extended-to-June-2038 date is UNVERIFIED (oracle.com returned 403; search did not confirm).
- **What users complain about:** Mostly trust in Oracle's licensing habits: UNVERIFIED with a link. Red Hat's 2023 move was reported as aimed mainly at Oracle [15].
- **Latest release and date:** 10.2 (date UNVERIFIED) [17].

## Profile 4. Rocky Linux and AlmaLinux (RHEL clones)

- **What it is:** Free community rebuilds of RHEL. Alma 10.0 "Purple Lion" 2025-05-27 [14]; the newest Alma release is 10.3 and 9.9 on 2026-11-16 [14b]. Rocky 10.1 2025-11-25 [18]; Rocky 10.2 was announced 2026-05-28 (official news page listing seen in search; page not fetched) [18b]. No Rocky 10.3 found.
- **Who makes it, money:** Non-profits: AlmaLinux OS Foundation (US 501(c)(6), donations via GitHub Sponsors and Open Collective [14]); Rocky Enterprise Software Foundation (RESF [18]). Paid support from third parties (CIQ for Rocky, TuxCare for Alma: UNVERIFIED here).
- **Base OS and how built:** Package-based RHEL 10 rebuild. Alma aims at RHEL compatibility; Rocky tries bug-for-bug [19]. Alma has Secure Boot on Intel/AMD and ARM [14]. No image-mode product read: UNVERIFIED.
- **Hardware:** Alma: x86_64, x86_64_v2 (older CPUs, "another 10 years" of updates), aarch64, ppc64le, s390x; Raspberry Pi images "expected shortly" [14]. Rocky 10: x86-64-v3 required, v2 dropped [19]; RISC-V secondary, VisionFive2 on hold [18]. **Old-machine support: Alma wins** [14][19] (Rocky v3-only is from press coverage [19]; Rocky's own 10.1 announcement does not mention it: UNVERIFIED from a primary source).
- **Apps and extensibility:** Same as RHEL; EPEL. No store.
- **AI:** None shipped by the projects: UNVERIFIED.
- **Offline and sovereignty:** Fully offline-capable, no account, no cost; mirror anywhere. Source: sourced from CentOS Stream and UBI after 2023 [15].
- **Security and privacy:** Inherit RHEL; post-quantum in Alma 10 [14].
- **Customization and community:** Large admin communities. Star counts: UNVERIFIED.
- **Licence:** Open source (GPL and others); distro licensing pages exist but I did not read the text [14][18].
- **Price:** Free.
- **What users love:** "CentOS replacement" with 10 years of updates; Alma v2 build.
- **What users complain about:** Dependence on Red Hat's decisions: after 2023 Rocky said the restrictions "violate the spirit of open source" and Alma pulled from CentOS Stream and Oracle [15]. Divergence between the two [19].
- **Latest release and date:** Alma 10.3 / 9.9 2026-11-16 [14b]; Rocky 10.2 2026-05-28 [18b].

## Profile 5. Debian as an organisation (our supplier)

- **What it is:** The community project we build on. Debian 13 "trixie" published 2025-08-09; point release 13.8 on 2026-11-21 (128 unique security advisories; the table has 139 rows because some advisories repeat per package, re-checked 2026-12-07) [11][12].
- **Who makes it, money:** Volunteer project; SPI-held funds and donations. Paid long-term support is sold by Freexian (LTS and ELTS, a company, not Debian) [12].
- **Base OS and how built:** Package-based (apt/dpkg), no image mode of its own. We add the image layer (RAUC, own read-only image). Secure Boot via shim signed by Microsoft and Debian's own packages: well known, page not read today: UNVERIFIED.
- **Hardware:** Many architectures; amd64 confirmed for the whole ELTS period; arm64/armhf in ELTS "depend on customer requests" [12].
- **Apps and extensibility:** About 60,000 packages (UNVERIFIED today, widely quoted); Flatpak and containers on top.
- **AI:** None shipped by the project.
- **Offline and sovereignty:** Fully offline-capable, no account, no telemetry by default (popularity-contest is opt-in: UNVERIFIED today). Keys: Debian archive keys; we hold our own image keys.
- **Security and privacy:** Debian Security Team issues DSAs; handover: **security support goes to the Debian LTS team on 2028-08-10**, Debian's own support ends 2030-06-30, then Freexian ELTS to **2035-06-30** [12]. Debian 12 (bookworm): full support ended 2026-07-11 and LTS runs to 2028-06-30, per Debian's own release page [13b].
- **Customization and community:** Largest independent distro community; Ubuntu, Raspberry Pi OS and many others derive from it.
- **Licence:** DFSG-free licences (mixed; kernel GPLv2).
- **Price:** Free. ELTS is per company, any number of machines, requires an LTS subscription first; cost model 2026-H1 EUR 6,405, 2026-H2 EUR 7,035 per half year, rising to EUR 19,740 by 2029-H1 [13]. (Those figures are for older releases' ELTS; Debian 13's price: UNVERIFIED, "request a quote" [12].)
- **What users love:** Stability, no vendor, predictable releases (roughly every two years: pattern, not confirmed today).
- **What users complain about:** Older packages in stable and a slow-moving hardware story compared with Ubuntu: UNVERIFIED with a link.
- **Latest release and date:** 13.8, 2026-11-21 [11].

## Profile 6. Tailscale and Headscale (the private network people pair with Linux)

- **What it is:** Tailscale is a hosted WireGuard mesh VPN with a closed control server; Headscale is an open, self-hosted copy of that control server.
- **Who makes it, money:** Tailscale Inc. per-user plans: Personal free (up to 6 users, non-commercial), Standard USD 8, Premium USD 18 per user/month, Enterprise custom [20]. Headscale: volunteers; one maintainer is employed by Tailscale [21].
- **Base OS and how built:** Not an OS; a client for Linux, Mac, Windows, iOS, Android. Keys: the coordination server brokers keys, so the operator must be trusted; Tailscale's "Tailnet Lock" exists, Headscale has no equivalent [22].
- **Hardware:** Runs on anything that runs the client.
- **Apps and extensibility:** Tailscale SSH, ACLs, Serve/Funnel (not read). Headscale: community web UIs [22].
- **AI:** None relevant.
- **Offline and sovereignty:** Tailscale needs its account and servers to join; existing links usually survive outages [22]. Headscale: no outside account, but "a single tailnet", aimed at personal and small groups [21]. Founder decision: no Tailscale servers/apps; mesh inside OneMind (D-044).
- **Security and privacy:** WireGuard end-to-end; central control plane is the trust point [22].
- **Customization and community:** Headscale 46.6k stars, BSD-3-Clause [21]; our own repo pins headscale 0.29.8 (os/versions.lock.yaml, hashed 2026-12-02); GitHub page shows no version in capture, so "latest upstream" is UNVERIFIED [23].
- **Licence:** Tailscale client open (BSD-3, not re-verified today); server closed. Headscale BSD-3-Clause [21].
- **Price:** see above [20]. Secondary sources say the plans were reshuffled 2026-04-08 [20].
- **What users love:** Setup in minutes; free tier.
- **What users complain about:** Control-plane outages and per-seat price [22]; Headscale: no SAML, basic audit log, "does not support running behind reverse proxies or in containers" per its own README [21][22].
- **Latest release and date:** Headscale: we pin 0.29.8 (repo); upstream latest UNVERIFIED. Tailscale client version not read.

## Profile 7. Mender (update fleet tool)

- **What it is:** OTA update and fleet manager for embedded Linux; open-source core plus hosted service.
- **Who makes it, money:** Northern.tech. Hosted plans: Open Source free; Basic USD 34/month for 50 devices; Professional USD 291/month for 250 devices; Enterprise custom (phased rollouts, RBAC, mutual TLS, audit logs, on-premise, SLA) [24].
- **Base OS and how built:** A/B rootfs updates via Yocto integration; compares poorly with RAUC on verity-based integrity in a 2023 note [25].
- **Hardware:** Linux devices plus an MCU "Micro" tier (updates up to 5 MB) [24]. Specs: UNVERIFIED.
- **Apps and extensibility:** Add-ons: Configure, Monitor, Troubleshoot [24]. Device-side hooks.
- **AI:** None found.
- **Offline and sovereignty:** Open-source server can be self-hosted; hosted plan needs an account [24].
- **Security and privacy:** Signed updates; mTLS only in Enterprise [24].
- **Customization and community:** Forum at hub.mender.io; stars: UNVERIFIED.
- **Licence:** Open core (Apache-2.0 for the core: UNVERIFIED today).
- **Price:** see above; 12-month free trial for hosted [24].
- **What users love:** Easy start; delta updates in Professional [24].
- **What users complain about:** Useful features (delta, phased rollout, RBAC) are paywalled [24]; forum comparison "hawkBit vs Mender" exists [25].
- **Latest release and date:** UNVERIFIED.

## Profile 8. RAUC and hawkBit (our update engine plus an open server)

- **What it is:** RAUC = the on-device A/B updater we already use. hawkBit = Eclipse's open update server that rolls updates out to many devices.
- **Who makes it, money:** Community (RAUC mainly Pengutronix: UNVERIFIED today); hawkBit under the Eclipse Foundation. No licence fees.
- **Base OS and how built:** RAUC: signed x.509 bundles, PKCS#11 hardware-token keys, A/B or recovery layouts, GRUB/U-Boot/barebox/EFI, D-Bus API, streaming over HTTPS, encrypted bundles [26]. hawkBit: HTTP/JSON device API, management and AMQP APIs [27].
- **Hardware:** Anything with a supported bootloader.
- **Apps and extensibility:** Hooks and handlers [26]. Memfault can act as a hawkBit server for hawkBit clients [28].
- **AI:** None.
- **Offline and sovereignty:** Fully self-hosted, no account.
- **Security and privacy:** Signed bundles, hardware-token keys [26].
- **Customization and community:** RAUC 1.3k stars [26]; hawkBit 620 stars [27].
- **Licence:** RAUC LGPL-2.1; hawkBit EPL-2.0 [26][27].
- **Price:** Free.
- **What users love:** Fail-safe, bootloader-atomic updates [26].
- **What users complain about:** hawkBit is only a server: no health, crash or remote-access features; users add other tools [28]. Details with links: UNVERIFIED.
- **Latest release and date:** Pages did not show them: UNVERIFIED.

## Profile 9. Memfault (device health and crash data)

- **What it is:** Cloud service for device crash reports, metrics and OTA. Bought by Nordic Semiconductor, announced 2025-06-24 [29]; the USD 120M price is from trade press only (Nordic's own page does not state it: UNVERIFIED on a primary source).
- **Who makes it, money:** Nordic (chip maker). Pricing page now under Nordic: Developer free (up to 10 non-production devices, Nordic devices only); Pro USD 0.10 per active device per month; Enterprise custom. Embedded Linux and Android are "custom Enterprise pricing" only [30]. An older secondary source quoted a USD 3,495/month Growth tier: now UNVERIFIED.
- **Base OS and how built:** An SDK and cloud, not an OS; Linux support via an agent (details UNVERIFIED).
- **Hardware:** MCUs, embedded Linux, Android.
- **Apps and extensibility:** Implements the hawkBit device API so existing clients migrate [28].
- **AI:** Roadmap mentions "advanced AI capabilities" [29]; shipped: UNVERIFIED.
- **Offline and sovereignty:** Cloud only (self-host: UNVERIFIED).
- **Security and privacy:** Not read.
- **Customization and community:** "Interrupt" blog/community; stars not applicable.
- **Licence:** Proprietary SaaS (SDK open: UNVERIFIED).
- **Price:** see above [30].
- **What users love / complain:** UNVERIFIED (no forum evidence gathered). Industry worry noted by trade press: third-party chip support after the Nordic deal [29].
- **Latest release and date:** n/a.

## Profile 10. Fleet (device management and osquery) and FOSSA (licence tooling)

- **What it is:** Fleet = open-source device management (MDM, patching, software deployment, device verification) across Linux, Mac, Windows [31]. FOSSA = software-supply-chain tool that scans dependencies, licences, vulnerabilities, SBOMs [32].
- **Who makes it, money:** Fleet: Fleet Device Management Inc., free core "will always be free", paid tiers (prices not on page: UNVERIFIED) [31]. FOSSA: Free (5 projects, 10 developers), Business USD 20 per project per month billed annually, Enterprise custom [32].
- **Base OS and how built:** Not OSes. Fleet uses osquery agents.
- **Hardware:** n/a.
- **Apps and extensibility:** Fleet: 7.3k stars; policies, scripts [31]. FOSSA: CI integrations, snippet and binary scanning as paid add-ons [32].
- **AI:** FOSSA sells snippet scanning for AI-generated code [32]. Fleet: none found.
- **Offline and sovereignty:** Fleet can be self-hosted (stated: UNVERIFIED today). FOSSA is SaaS with enterprise deployment options [32].
- **Security and privacy:** Not read.
- **Customization and community:** Fleet 7.3k stars [31].
- **Licence:** Fleet MIT for the free version plus a commercial licence for paid features [31]. FOSSA proprietary.
- **Price:** see above.
- **What users love / complain:** UNVERIFIED.
- **Latest release and date:** UNVERIFIED (releases pages empty in capture).

---

## Comparison table

| Competitor | Base and update model | Hardware published | AI today | Offline, account | Licence | Price | Latest (date) | Threat 0-5 |
|---|---|---|---|---|---|---|---|---|
| Red Hat RHEL / image mode / RHEL AI | RPM plus bootc image; sealed images GA [3] | x86_64 (v3 baseline, UNVERIFIED final), arm64, Power, Z [2][7] | Local MCP server GA; RHEL AI 3.2 inference platform [3][9] | Subscription login for updates; customer keys possible [3] | Open parts; binaries by subscription [15] | Not published [2] | 10.3, 2026-11-11 [3] | 3 |
| SUSE SLES 16.1 / Rancher / Elemental | Immutable transactional (Micro-based) [8] | Arm first-class, Power, Z [8] | MCP tech preview; AI beta [8][16] | Subscription [8] | Rancher and Elemental Apache-2.0 [10] | Not published [8] | 16.1, 2026-11-10 [8] | 3 |
| Oracle Linux | RHEL rebuild, UEK kernel [17] | x86_64, aarch64 [17] | None found | Free, no account [17] | Free binaries [17] | Free; support tiers [17] | 10.2 (date UNVERIFIED) | 1 |
| Rocky / AlmaLinux | RHEL rebuild, package-based [14][18] | Alma adds x86-64-v2, Power, Z; Rocky v3 only [14][19] | None | Free, no account | Open source | Free | Alma 10.3 2026-11-16; Rocky 10.2 2026-05-28 | 1 |
| Debian (organisation) | Package-based; no image mode | Many; amd64 to 2035 [12] | None | Free, no account | DFSG-free | Free; ELTS paid [13] | 13.8, 2026-11-21 [11] | 0 (supplier) |
| Tailscale / Headscale | Network client plus control server | Any | None | Tailscale needs account; Headscale none [20][21] | Server closed; Headscale BSD-3 [21] | USD 0 / 8 / 18 per user [20] | we pin 0.29.8; upstream latest UNVERIFIED | 1 |
| Mender | A/B OTA plus fleet cloud [24] | Linux and MCU [24] | None | Hosted account or self-host [24] | Open core | Free / 34 / 291 per month [24] | UNVERIFIED | 1 |
| RAUC + hawkBit | Signed A/B updater plus server [26][27] | Any with bootloader | None | Self-hosted | LGPL-2.1 / EPL-2.0 | Free | UNVERIFIED | 0 (we use RAUC) |
| Memfault (Nordic) | SDK plus cloud [29] | MCU, Linux, Android | Roadmap [29] | Cloud | Proprietary | Free (Nordic only) / USD 0.10 per device [30] | n/a | 1 |
| Fleet | osquery MDM [31] | Linux/Mac/Windows | None | Self-host likely, UNVERIFIED | MIT plus commercial [31] | Free core [31] | UNVERIFIED | 1 |
| FOSSA | Scanning SaaS [32] | n/a | AI-code snippet scan add-on [32] | SaaS | Proprietary | Free / USD 20 per project / custom [32] | n/a | 0 (a tool we may buy or copy) |

## Threat ratings (0 = none, 5 = existential)

- **Red Hat: 3.** Same technical direction (image, signed, rollback, local AI), huge trust. But price, account and a company buyer keep it away from our home and field-team box.
- **SUSE: 3.** Immutable SLES 16.1 plus Rancher/Elemental is the strongest edge-fleet story in the group; enterprise-only sales.
- **Oracle Linux: 1.** Free and offline-friendly, but nothing beyond a RHEL clone.
- **Rocky/Alma: 1.** Free servers; Alma's v2 build helps old hardware, but no product layer.
- **Debian: 0.** Supplier; the risk is dependence, not competition.
- **Tailscale/Headscale: 1.** Wins the "connect my devices" job today; our own mesh engine (D-044) must match its setup ease.
- **Mender: 1.** Sells OTA and fleet to device makers; its paywalled features are our built-in ones.
- **RAUC/hawkBit: 0.** Parts we use or could use.
- **Memfault: 1.** Sets the bar for crash and health data; cloud-only.
- **Fleet / FOSSA: 1 / 0.** Different jobs; patterns only.

## Patterns worth taking

1. **Sealed image idea** (fs-verity hashes plus signed boot chain, customer-held keys) from RHEL 10.3 [3] for Lane S: prove the OS files are untouched on every read, not only at boot.
2. **Two-mode OS** (immutable by default, "Standard Mode" read-write escape) from SLES 16.1 [8]: gives power users a documented way out without breaking the image.
3. **OS as a container image built by the owner** (bootc, Elemental Toolkit [4][10]): lets users add their own parts through the same signed pipeline. Check against our D-decisions before adopting; patterns only.
4. **Support clock written down**: Red Hat's 10-year phases and extended-life rules [1], Oracle's Premier/Extended/Sustaining dates [17], SUSE's planned 16 years [8]. Publish our own table of "how long each release gets security fixes" tied to Debian's dates (2028-08-10, 2030-06-30, 2035-06-30 [12]).
5. **ELTS as a pricing model**: one company price, any number of machines, after a base subscription [13]. Model for a paid long-life tier later.
6. **Local MCP server, read-only by default** (RHEL MCP runs with normal user rights [3]): validates our gateway design; we add approval for any action.
7. **RAUC features we may not use yet**: streaming bundles, encrypted bundles, hardware-token signing keys [26]. Useful for the update-signing key procedure and the YubiKey ceremony.
8. **Mender's rollout ladder**: scheduled deployments, automatic retries, then phased rollouts, delta updates [24]. Needed once a team runs more than one box.
9. **hawkBit-compatible device API** (Memfault implements it [28]): a cheap way to let outside fleet tools talk to our updater.
10. **FOSSA/SBOM reporting** [32]: our nightly pipeline already makes SBOM and CVE/VEX; add a licence-compliance report per release for buyers.
11. **Headscale's single-tailnet scope** [21] matches a home/family box; copy the scoping, not the code (we do not use Tailscale servers).

## Where OneMind is already stronger (only where the repo has it)

- **Owner-only approval and audit chain for AI actions** (gateway v0, #9, "done"; passkey-signed approvals partly merged, dashboard card "todo"). RHEL's MCP server is read-oriented [3]; SUSE's tech-preview MCP page says tools get OS diagnostics "with human oversight" [8], so SUSE also claims a human in the loop: our edge is the owner-only, audited approval chain, not the idea. Note STATUS marks the dashboard passkey approval card (CORE-DASH-3) as todo, so this is a gateway-level lead only.
- **Health-gated A/B rollback in the base image** (#10 done; `os/gate/onemind-health-gate` exists and commits or rejects a trial slot; verified in code 2026-12-07, but not yet proven on real hardware per the ceremony and live-ring status). RHEL and SUSE rollback exist, but a post-boot health check on core services is not stated in the pages I read: UNVERIFIED either way.
- **Scan gate before an app installs** (W2-GW, W2-PIPE "done"). Enterprise Linux ships no equivalent consumer-facing gate for apps; Rancher catalogues do not do this in the pages read.
- **Sovereign by default (partly)**: no account and offline are backed by the design and code; owner-held signing keys are NOT yet true in practice because the key ceremony (Step 5) has not happened and no signed release exists. Our mesh daemon also embeds Tailscale's open tsnet library (cmd/onemind-meshd) beside Headscale, so "no Tailscale" means no Tailscale servers, not no Tailscale code. RHEL, SUSE need subscription registration for updates; Tailscale needs an account [2][8][20]. Oracle, Rocky, Alma and Debian are also account-free but sell no product layer.
- **One box for a family or field team** (dashboard, phone app, CLI, offline map, mesh/TAK): none of the group has this.
- **Price**: free and Apache-2.0 versus per-machine subscriptions.

## Where they are ahead of us (honest)

- **Proven trust and certification**: Common Criteria, FIPS, partner hardware lists, vendor SLAs. We have none yet.
- **Long support, written down and funded**: 10 to 16 years (Red Hat, SUSE, Oracle) [1][8][17]. Ours depends on Debian plus our own team.
- **Signed, customer-controlled boot chain in production**: RHEL 10.3 sealed images are GA [3]. Our Secure Boot ceremony has not happened; the first signed release is still ahead.
- **Fleet scale**: Rancher manages thousands of clusters (26.1k stars [10]); Mender and Memfault have rollout and crash tooling we lack.
- **Enterprise AI platforms**: RHEL AI/Red Hat AI 3 with vLLM and NVIDIA/AMD accelerators [9] is far deeper for serving models than our personal assistant.
- **Hardware range**: Power, Z, certified servers. Not our market.
- **Old and odd hardware**: Alma's x86-64-v2 build [14] covers machines even RHEL dropped. Our Debian 13 base is wider than RHEL 10 but we have not published our own minimum spec.

## What to watch next year

1. **RHEL image mode becoming the default** and sealed images spreading to Rocky/Alma: a free sealed, image-based EL clone would be a direct "doomsday box" rival.
2. **SLES 16.1 immutable mode and SUSE AI Factory** reaching GA from tech preview/beta [8][16].
3. **RHEL AI direction**: it is merging into Red Hat AI 3; check whether a small-box edition appears [9].
4. **Debian 12 now in LTS (to 2028-06-30) and Debian 13's LTS handover on 2028-08-10** [12][13b]: our supply timetable.
5. **Headscale releases and its single-tailnet limit** [21], and Tailscale's April 2026 pricing change [20]: affects our mesh choice.
6. **Memfault under Nordic**: whether non-Nordic hardware support keeps pace [29][30].
7. **Red Hat source policy and the RHEL clones**: another lockout would push more people to Debian-based boxes.

## Flag for the founder

No locked decision is contradicted. One note: our D-044/"no Tailscale" rule means we cannot lean on Tailscale's setup ease; the comparison above shows that ease is its main draw, so our one-QR join must match it.

## Sources (all read 2026-12-07 unless stated)

[1] https://access.redhat.com/support/policy/updates/errata (RHEL life cycle; date table was empty in capture)
[2] https://www.redhat.com/en/technologies/linux-platforms/enterprise-linux
[3] https://developers.redhat.com/articles/2026/11/11/new-for-developers-in-rhel-10-3-and-9-9
[4] https://docs.redhat.com/en/documentation/red_hat_enterprise_linux/10/html/using_image_mode_for_rhel_to_build_deploy_and_manage_operating_systems/introducing-image-mode-for-rhel (seen in search)
[5] https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/release_notes/ocp-4-22-release-notes (lifecycle dates seen in search)
[6] https://docs.redhat.com/en/documentation/Red_Hat_Enterprise_Linux/10/html/automatically_installing_rhel/system-requirements-and-supported-architectures (seen in search)
[7] https://developers.redhat.com/articles/2024/01/02/exploring-x86-64-v3-red-hat-enterprise-linux-10 (2024 article, may be outdated)
[8] https://www.suse.com/products/server/ and https://www.suse.com/c/suse-linux-16-1-public-beta/
[9] https://docs.redhat.com/en/documentation/red_hat_enterprise_linux_ai/3.2/html-single/release_notes/release_notes and https://www.redhat.com/en/about/press-releases/red-hat-brings-distributed-ai-inference-production-ai-workloads-red-hat-ai-3 (seen in search; docs page returned 403 on direct fetch)
[10] https://github.com/rancher/rancher and https://github.com/rancher/elemental
[11] https://www.debian.org/News/2026/20261121
[12] https://www.freexian.com/lts/extended/docs/debian-13-support/
[13] https://freexian.com/lts/extended/docs/cost-estimation and https://www.freexian.com/blog/extended-lts-for-debian-11/ (seen in search)
[14] https://almalinux.org/blog/2025-05-27-welcoming-almalinux-10/
[14b] https://almalinux.org/blog/ (post "AlmaLinux OS 10.3 and 9.9 are now available", 2026-11-16, read 2026-12-07)
[15] https://lwn.net/Articles/935918 and https://www.theregister.com/2023/06/23/red_hat_centos_move/ (secondary, 2023; seen in search)
[16] https://www.suse.com/c/suse-linux-enterprise-server-16-agentic-ai/ and https://cloudnativenow.com/uncategorized/suse-adds-ai-agents-hosted-control-planes-and-sles-16-1-to-open-infrastructure-platform/ (seen in search; dates conflict between sources)
[17] https://blogs.oracle.com/linux/oracle-linux-10-now-generally-available (seen in search; oracle.com/linux returned 403)
[18] https://rockylinux.org/news/rocky-linux-10-1-ga-release
[18b] https://rockylinux.org/news/rocky-linux-10-2-ga-release (listed 2026-05-28 in search; not fetched)
[13b] https://www.debian.org/releases/bookworm/ (read 2026-12-07)
[19] https://www.theregister.com/2025/06/14/rocky_alma_and_rhel_10/ and https://docs.rockylinux.org/releases/release_notes/10_0/ (seen in search)
[20] https://tailscale.com/pricing and https://tailscale.com/blog/pricing-v4 (seen in search)
[21] https://github.com/juanfont/headscale
[22] https://nhimg.org/articles/tailscales-control-plane-outages-show-why-blast-radius-matters/ and https://dev.to/selfhostingsh/headscale-vs-tailscale-self-hosted-control-plane-1h1f (secondary; seen in search)
[23] https://www.github.com/juanfont/headscale/releases (seen in search; version not confirmed)
[24] https://mender.io/pricing
[25] https://hub.mender.io/t/hawkbit-vs-mender/6804 and https://raymo200915.github.io/2023/02/21/Research-of-OTA-solutions.html (2023, secondary; seen in search)
[26] https://github.com/rauc/rauc
[27] https://github.com/eclipse-hawkbit/hawkbit
[28] https://docs.memfault.com/docs/linux/memfault-hawkbit-comparison (seen in search)
[29] https://www.nordicsemi.com/Nordic-news/2025/06/Nordic-Semiconductor-acquires-Memfault and https://www.eenewseurope.com/en/nordic-semi-buys-memfault-for-120m (seen in search)
[30] https://nrfcloud.nordicsemi.com/pricing/ (memfault.com/pricing redirects here)
[31] https://github.com/fleetdm/fleet
[32] https://fossa.com/pricing/

Fact-check 2026-12-07: 25 claims re-checked, 14 corrected.
