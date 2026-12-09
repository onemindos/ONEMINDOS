<!-- SPDX-License-Identifier: Apache-2.0 -->
# How competitors earn money, and what OneMind can charge (cross-cut)

**Read on 2026-12-07.** Built from the 14 fact-checked group files in `research-output/competitors-2026-12/groups/` (cited below as `[group-file]`), plus three fresh primary reads today: Home Assistant Green page, Nabu Casa pricing page, Synology C2 page (that last page showed no prices, so Synology prices stay UNVERIFIED). Locked decisions are not reopened: D-001 (Apache-2.0 open core; revenue listed as hardware, support plans, pro/enterprise features, OEM program, education, later optional cloud) and D-007 (Debian 13). Terms defined on first use.

## 1. The answer first

1. **The OS itself is almost never what people pay for.** Nearly every competitor gives the software away and earns on one of five things: the box (hardware), a convenience service that needs their servers (remote access, cloud backup, voice processing), support contracts, a one-time licence key for extra features, or donations/patrons. Only companies selling to businesses (Canonical, Red Hat, SUSE) charge per machine per year for the software itself.
2. **The best-proven home model is "free software, honest hardware, optional service".** Home Assistant sells a USD 199 box and an optional USD 6.50/month or USD 65/year remote-access and backup service, and its source is Apache-2.0. That is the closest match to D-001 and to our sovereignty rule, and it is the one to study hardest.
3. **People pay gladly for things that save them a bad day** (a box that arrives working, remote access they cannot easily build, offsite backup, a human who answers) **and resent paying for things they feel they already own** (their own disks, their own updates, their own data export). The clearest evidence is cheap lifetime licences (ZimaOS USD 29, Unraid USD 49 to 249, Zorin Pro USD 47.99) beating subscriptions in goodwill.
4. **Sovereignty and subscriptions can coexist only if the box keeps working when you stop paying.** Home Assistant, Unraid, Proxmox and Start9 all do this. Cloudron stops updates if you stop paying; that is the pattern to avoid.
5. **OneMind's strongest money options, in order:** (a) sell a certified, preinstalled box/kit; (b) sell support, with a per-year plan modelled on Start9 and Proxmox; (c) sell signed offline content and app "kits" (PrepperDisk shows demand); (d) an optional owner-run relay/backup service that is never required; (e) OEM and certified-hardware fees (D-001's "Manufacture with OneMind"). Do not build an app-store revenue cut yet: no competitor evidence in our files shows it pays at our size (UNVERIFIED, not researched deeply).
6. **Today the repo has none of the money machinery.** No pro/open split ADR (D-001 says write it before the first paid feature), no certified-hardware program, no support plan, no signed release (the key ceremony has not run). That is fine for alpha, but each option below has a concrete first step.

## 2. Comparison across camps

Household price points are USD unless marked. "UNVERIFIED" means I could not confirm it today.

| Camp | Who | How they earn | Household price point | Works if you stop paying? | Source |
|---|---|---|---|---|---|
| Home-automation hub | Home Assistant (Nabu Casa, owned by non-profit Open Home Foundation) | Hardware + optional "Link" cloud subscription; profit mostly goes to the foundation | Green box 199 (EUR 179); Link 6.50/month or 65/year | Yes: Green page says no subscription required | https://www.home-assistant.io/green/ , https://www.nabucasa.com/pricing/ (both 2026-12-07) |
| Home server OS | Umbrel (Umbrel Home, Umbrel Pro) | Hardware; commercial use of umbrelOS needs a licence from Umbrel | Price UNVERIFIED (site shows "From" only) | Yes (OS free for personal use) | [home-server-os] |
| Home server OS | ZimaOS / CasaOS (IceWhale) | Hardware + 29 lifetime licence (free up to 4 disks, 3 members) | 29 once; hardware UNVERIFIED | Yes | [home-server-os], zimaspace.com/zimaos |
| Home server OS | Start9 StartOS | Hardware (Server One, router) + 200/year Premium Support (first year with hardware); business services | Support 200/year; hardware UNVERIFIED | Yes | [home-server-os], start9.com |
| Home server OS | Cloudron | Subscription licence by plan | Free = 2 apps; Pro 15 or 30 EUR/month; Max 25 or 50 EUR/month (which figure goes with monthly vs yearly is UNVERIFIED) | No: updates stop | [home-server-os], cloudron.io/pricing.html |
| Home server OS | HexOS (on TrueNAS) | One-time licence | about 199 to 299, forum only, UNVERIFIED | UNVERIFIED | [home-server-os] |
| Home server OS | YunoHost, FreedomBox | Donations; partners sell hardware | Free | Yes | [home-server-os] |
| NAS / virtualization | Unraid | One-time key, tiered by disk count; 1 year of updates included | Starter 49, Unleashed 109, Lifetime 249 | Yes (perpetual licence) | https://account.unraid.net/buy [nas-and-virtualization] |
| NAS / virtualization | Proxmox VE | Subscription per CPU socket per year, buys stable repo and support; everything usable free | Community EUR 120, Basic 370, Standard 550, Premium 1,100 per socket/year | Yes; but users complain about a "no-subscription" nag | https://www.proxmox.com/en/products/proxmox-virtual-environment/pricing [nas-and-virtualization] |
| NAS / virtualization | TrueNAS (iXsystems) | Hardware and support; software free | UNVERIFIED | Yes | [nas-and-virtualization] |
| NAS / virtualization | Synology, QNAP, UGREEN | Hardware (UGREEN AI NAS 999 to 1,559, snippet only, UNVERIFIED); Synology cloud/ActiveProtect services (prices not on page read) | See left | Yes | [nas-and-virtualization] |
| Ubuntu / Canonical | Canonical (revenue about 345M in 2025, one secondary source) | Per-machine Ubuntu Pro, support, Landscape, Core device deals, store | Workstation 25/year; server 500/year; support add-ons 300 to 3,400 per machine/year (all-in unclear) | Yes (free Ubuntu) | https://ubuntu.com/pricing/pro [ubuntu-and-canonical] |
| Ubuntu-based desktops | Zorin | Pro one-time 47.99; Education/business licences; affiliate scheme | 47.99 once | Yes | The Register 2026-04-21 [ubuntu-based-desktops] |
| Ubuntu-based desktops | elementary OS | Pay what you can (zero allowed) | 0 or any | Yes | [ubuntu-based-desktops] |
| Ubuntu-based desktops | System76 (Pop!_OS), TUXEDO, Purism | Hardware is the product; Purism also sells subscriptions/support | Hardware prices not collected | Yes | [ubuntu-based-desktops] |
| Enterprise Linux | Red Hat (RHEL), SUSE | Subscriptions; Red Hat limits public RHEL source | Not published at household level | No: binaries need subscription | [enterprise-linux], [edge-and-immutable] |
| Enterprise Linux | Debian-LTS vendors (Freexian ELTS) | Per-company support pool | ELTS EUR 6,405 per half year (2026-H1) for older releases | n/a | [enterprise-linux] |
| Arch-based | Omarchy (Omacom Foundation) | Donations and patrons, about 24M pledged | Free | Yes | https://omarchy.org [arch-and-omarchy] |
| Fedora / immutable | Fedora, Universal Blue, Vanilla, Endless | Red Hat sponsorship (Fedora); community; Endless was a hardware/education seller | Free | Yes | [fedora-and-atomic] |
| Edge / immutable | Talos (Omni under Business Source License), Kairos, Flatcar, Bottlerocket, Ubuntu Core | Fleet-manager licences, partner support, per-device deals | Free OS; Omni production use needs paid licence; device pricing sales-led | OS yes; managers no | [edge-and-immutable] |
| AI-native boxes | Olares One | Hardware; optional cloud services | 4,699 to 4,999 (page showed a 300 Black Friday saving) | Yes | shop.olares.com [ai-native-boxes], [home-server-os] |
| AI-native boxes | NVIDIA DGX Spark, Apple, Framework | Hardware margin; software is the funnel | DGX Spark 4,699 (up from 3,999 in Feb 2026) | Yes | https://forums.developer.nvidia.com/t/2-23-2026-price-change-announcement/361713 [ai-native-boxes] |
| AI-native boxes | ClawBox (OpenClaw boxes), Tiiny AI | Hardware (and plans) | ClawBox about EUR 549, UNVERIFIED; Tiiny 1,299 to 1,399 pre-orders, shipping UNVERIFIED | UNVERIFIED | [ai-native-boxes] |
| AI apps | Ollama, Open WebUI, Jan, LocalAI, AnythingLLM | Free app + paid cloud models or enterprise licences | Free self-hosted | Yes | [ai-native-boxes] |
| Big platforms | Microsoft, Apple, Google, Amazon, Samsung | Hardware bundle + subscriptions (Home Premium, Alexa+, Microsoft 365, iCloud) + ads/services | Bundled; tiers vary | Mostly degrade | [big-platforms] |
| Privacy / mobile | Tails, GrapheneOS, LineageOS, /e/OS (Murena) | Donations and grants; Murena sells phones | Free OS; phones paid, UNVERIFIED | Yes | [privacy-and-mobile] |
| Smart home | Frigate (+), Meshtastic hardware | Optional paid tier; hardware sold by others | Frigate+ 50/year; radios 20 to 100 (UNVERIFIED) | Yes | [smart-home-and-iot], [offgrid-and-tactical] |
| Off-grid | PrepperDisk, Kiwix hotspots, DigiPi | Sell a prepared box with content; Kiwix donations + shop; DigiPi image paywalled by Patreon | PrepperDisk 169 to 297; Kiwix hotspot CHF 280 to 330; DigiPi tier UNVERIFIED | Yes | [offgrid-and-tactical] |
| Tactical | TAK clients/servers, OpenTAKServer | Free; Auterion, goTenna quote-only | Free / quote | Yes | [offgrid-and-tactical], [robotics-and-drones] |
| Robotics | Viam, Formant, Foxglove, balena, Auterion | Usage billing, per-machine subscriptions, quote-only | Viam: first 5/month free, then 0.15 per GB upload, 0.25 per GB egress, robot-policy training from 200/month | Cloud: no | https://www.viam.com/pricing [robotics-and-drones] |

## 3. Recurring patterns

**P1. Free OS, paid box.** Home Assistant (Green 199), Umbrel, ZimaOS, Start9, Olares, NVIDIA, Framework, PrepperDisk, Purism, System76. The OS is the reason to buy; the margin is in the hardware. In 2026 hardware costs rose (DGX Spark 3,999 to 4,699; Framework Desktop 1,999 to about 3,449) so a cheap box on old machines is a stronger story [ai-native-boxes]. Source: https://www.home-assistant.io/green/ (2026-12-07).

**P2. The paid service is the thing that needs a server the maker runs.** Home Assistant Link (remote access, offsite backup, voice processing, Alexa/Google bridge: https://www.nabucasa.com/pricing/), Olares cloud services, Synology C2/ActiveProtect, Viam usage billing, Tailscale per-user plans (USD 0 / 8 / 18 per user per month [edge-and-immutable]). Users pay because building the same service (a public address behind a home router, offsite storage) is hard. Our relay plan (CORE-NET-7, `todo` in STATUS.md) is this same service.

**P3. Support contracts are the standard second income.** Start9 USD 200/year; Proxmox EUR 120 to 1,100 per socket per year; Ubuntu Pro USD 25 to 3,400 per machine per year; SUSE and Red Hat subscription-gated; Kairos, Flatcar, XCP-ng, Harvester paid support (amounts UNVERIFIED). Proxmox shows the software can stay fully usable free while the subscription buys the tested update channel and help.

**P4. One-time licence keys win goodwill.** Unraid 49 / 109 / 249; ZimaOS 29 lifetime; Zorin Pro 47.99; HexOS about 199 to 299 (UNVERIFIED). Buyers see an upfront price and a thing they keep. Limits are by disks or features, not by time.

**P5. Donations and patrons carry the idealistic projects but need a big sponsor.** Omarchy about 24M pledged by named patrons [arch-and-omarchy]; Kiwix and FreedomBox donations; elementary pay-what-you-can; Fedora via Red Hat. Small projects (Tails, YunoHost) stay small. Not a plan for a company with staff.

**P6. Open-source with a commercial wall (licence drift).** Umbrel (commercial use needs licence), Talos Omni (Business Source License 1.1, production use paid, converts to MPL-2.0 on 2030-11-20: https://github.com/siderolabs/omni/blob/main/LICENSE), Open WebUI (licence change, UNVERIFIED details), Red Hat (RHEL source restricted since 2023), LM Studio (free for work since July 2025, app proprietary). This clashes with D-001's guardrail and can anger the community; it is also a source of opening for us (we can say "Apache-2.0, and the keys stay yours").

**P7. Pricing that holds data hostage is the main resentment.** Cloudron stops updates if you stop paying; Proxmox "no-subscription" nag; Canonical's consumer-facing Pro nag in Desktop (UNVERIFIED, no source read); Chromebook "Automatic Updates until" end dates; Ring/Alexa+/Home Premium subscription fatigue [big-platforms]. Users pay gladly when the thing works without the payment and the payment buys something extra.

**P8. App-store cut is rare in this segment.** Canonical's Snap Store is free for publishers and earns from Core device stores and dedicated enterprise stores (UNVERIFIED detail) [ubuntu-and-canonical]. No home-server competitor in our files shows a store commission. Android/Apple stores do, but they are the large platforms. Treat this as UNVERIFIED for the household segment and low priority.

**P9. Content kits sell.** PrepperDisk USD 169 to 297 for a Pi box with curated offline content; Kiwix hotspots CHF 280 to 330 and content bundles by size (Preppers 200 GB, Medical 64 GB) [offgrid-and-tactical]. Matches our unbuilt "Market kits and one-step image installs".

**P10. Enterprise money is huge, but it is a different customer.** Canonical about USD 345M revenue in 2025 (via Phoronix, one secondary source, UNVERIFIED at filing). Red Hat, SUSE, Auterion, Viam are priced by quote. These show the ceiling of "support + certification" but they sell to IT departments, not families.

## 4. What users resent paying for and what they pay for gladly

| Resent (evidence) | Pay gladly (evidence) |
|---|---|
| Paying again for what they own: update stops when subscription lapses (Cloudron) | One-time licence with a clear limit (Unraid, ZimaOS, Zorin Pro) |
| Nag screens in free tiers (Proxmox "no-subscription" popup in forum threads [nas-and-virtualization]) | Remote access and offsite backup that "just works" (Link 6.50/month or 65/year) |
| Subscription stacking for the home (Google Home Premium, Alexa+, Microsoft 365, iCloud [big-platforms]) | A box that arrives working (Green 199; Olares at 4,699 is still bought by people wanting local AI) |
| Hardware price spikes without new value (DGX Spark +700; Framework Desktop price near-doubling) | Content with a clear size and purpose (PrepperDisk, Kiwix) |
| Licence changes after adoption (Open WebUI UNVERIFIED, Talos Omni, Umbrel commercial licence) | A human who answers for a fixed price (Start9 200/year) |

Caveat: the "resent" column rests on forum threads and press in our group files, not on surveys; label it directional.

## 5. What this means for OneMind

Today's repo facts (from `docs/leap/STATUS.md` and `docs/DECISIONS.md`): Apache-2.0 open core (D-001); signed update tooling exists but the YubiKey ceremony has not run, so no release is signed yet; backup agent, USB/other-box/S3 destinations and the emergency kit are built or in review (CORE-BACKUP-2 done, -4 and -6 in review); the relay (CORE-NET-7) is `todo`; Market batches exist with a scan gate; no support or certified-hardware program, and no ADR for what counts as "pro".

### TAKE

| What | Who proves it | Repo today | Next step |
|---|---|---|---|
| **A certified, preinstalled box with an honest price** | Home Assistant Green 199 | Hardware plan phased (D-011); Dell AIO daily hub; box is not for sale | Write a one-page "Reference Box" spec (hardware, price band, what is tested) in `docs/`, and price it against Green (199), PrepperDisk (169 to 297), Olares (4,699) |
| **Optional paid service that the box never needs** | Home Assistant Link 65/year | Relay in design (CORE-NET-7 todo); D-001 mentions later optional cloud | Make the relay the first candidate paid service; write one sentence in the relay spec: "Box works fully without it; LAN and own-Headscale paths stay free" |
| **Support plan by the year, first year with the box** | Start9 200/year; Proxmox per-socket tiers | None | Draft a three-tier support table (community / family / business) in a private note for Zeus; do not publish prices until a decision |
| **Content/app kits sold as signed offline packs** | PrepperDisk, Kiwix | "Market kits" listed as not built; kit file import exists (#1404) | Build one pilot kit (offline map region + Kiwix medical bundle), signed, with the size shown up front |
| **Honest nag policy: none** | Proxmox nag is a complaint | n/a | Add to the pro/open ADR: "no nag screens, no degraded features for non-payers" |

### ADAPT

| What | Why adapt | Next step |
|---|---|---|
| **One-time licence key (Unraid / ZimaOS style)** | Fits "no outside account", but a licence check must work offline and never lock data. Our signing keys are owner-held; a licence must not add a OneMind-held key (D-019 rule) | Design it as a signed, offline-verifiable token that unlocks extras (never base features); put it in the pro/open ADR |
| **Certified hardware / OEM program ("Manufacture with OneMind", D-001)** | Canonical certifies hardware and System76/TUXEDO/Purism prove the hardware path, but certification costs lab time | Start with a free public "tested hardware" list from the R530 and Dell runs, using the existing hardware-scoring rule in DECISIONS (doc-only until measured) |
| **Education / Circle (D-001)** | elementary and Zorin sell Education licences | Defer; list as year-2 revenue |
| **Per-machine enterprise pricing** | Canonical's USD 25 to 3,400 range shows the ceiling | Only adapt for the business tier, and only after the family tier works |
| **Donations / sponsors** | Omarchy's 24M shows a sponsor can fund an OS, but depended on a famous founder | Open GitHub Sponsors after the first signed release, as a side stream |

### AVOID

| What | Evidence | Why |
|---|---|---|
| **Updates stop if you stop paying** | Cloudron | Breaks the sovereignty promise and the "doomsday-ready" claim |
| **Licence drift (Business Source License, commercial wall, field-of-use licences)** | Talos Omni, Umbrel, Open WebUI | D-001 is Apache-2.0; changing it later would burn trust. Keep revenue in brand, Market trust, signed updates and hardware, as D-001 says |
| **Required cloud sign-in** | HexOS cloud sign-in, Windows, Google/Amazon | Violates "no outside account" |
| **Per-user fees for local features** | Tailscale per-user plans; Microsoft/Google subscription stacking | Households resent; our own mesh avoids this (D-044) |
| **A store commission now** | No home competitor shows it | Premature; also Market is meant to be trust, not toll |

## 6. The five biggest risks to us on this axis

1. **We could be undercut by "free and good enough".** Home Assistant is Apache-2.0, has about 92.8k stars, sells the 199 box and now ships local voice and local LLM (Ollama); Ollama + Open WebUI on any PC gives local AI for nothing [smart-home-and-iot], [ai-native-boxes]. If our box costs far more than Green without a clear extra, buyers will pick Green. Mitigation: price the box with a visible reason (A/B rollback, recovery kit, offline map, mesh/TAK).
2. **Hardware cost and supply swings.** Memory shortage drove 2026 price jumps (DGX Spark +700; Framework Desktop near-doubling). A box maker takes inventory and price risk we have not modelled. Mitigation: sell a "kit" (certified list + image) before selling inventory; keep OEM partners carrying stock.
3. **Trust gap: no signed release yet.** The pitch "owner holds the keys" cannot be sold, and no offline licence or signed pack can ship, until the Step 5 key ceremony runs. Every paid idea depends on it [ubuntu-and-canonical, edge-and-immutable files both flag this].
4. **Pro/open line undecided.** D-001 says to write the ADR before the first paid feature; today none exists. If we choose late and badly, we repeat Umbrel/Open WebUI-style licence drift and lose the community. Also a founder-sized team cannot support a 24/7 plan at Canonical's scale (Canonical about USD 345M and hundreds of staff vs one founder plus agents).
5. **The service we want to sell (relay, remote access) conflicts with our own message.** Home Assistant earns on exactly that, but our sovereignty stance (no outside account, own Headscale, no Tailscale servers per D-044) means customers can self-host it free, so the paid service must sell convenience and uptime, not exclusivity. If it becomes required or throttled, we become Cloudron.

## 7. Gaps (UNVERIFIED, to research next if Zeus wants)

Umbrel Home/Pro current prices; Start9 hardware prices; TrueNAS, Synology, QNAP support and cloud prices; HexOS current price; Murena phone prices; Meshtastic and goTenna prices; Red Hat and SUSE edge prices; Canonical's all-in Pro figure; Frigate+ and Tailscale numbers from primary pages (taken from group files); store-commission evidence for household segment; any survey on willingness to pay for self-hosted software.

## 8. Sources

Fresh primary reads, 2026-12-07: https://www.home-assistant.io/green/ ; https://www.nabucasa.com/pricing/ ; https://www.synology.com/en-global/dsm/feature/c2 (no prices on page). All other figures come from the group files, which cite: https://account.unraid.net/buy ; https://www.proxmox.com/en/products/proxmox-virtual-environment/pricing ; https://ubuntu.com/pricing/pro ; https://www.cloudron.io/pricing.html ; https://www.viam.com/pricing ; https://www.theregister.com/2026/04/21/zorin_os_181_released/ ; https://forums.developer.nvidia.com/t/2-23-2026-price-change-announcement/361713 ; https://github.com/siderolabs/omni/blob/main/LICENSE ; https://shop.olares.com/products/olares-one ; https://omarchy.org ; https://www.phoronix.com/news/ubuntu-canonical-did-345m-2025 ; vendor pages for Start9, IceWhale, Umbrel, Kiwix.
