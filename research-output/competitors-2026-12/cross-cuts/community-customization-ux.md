# Community, customization and daily-use experience: what makes people switch and stay

Written 2026-12-07. Cross-cut over the 14 group files in `research-output/competitors-2026-12/groups/` (already fact-checked) plus two primary pages read today: https://omarchy.org and https://www.home-assistant.io/installation/. Facts below carry the group file they came from (short name in brackets, for example [arch]) and that file's own source and date. Anything the group files marked UNVERIFIED stays UNVERIFIED here. Our own status comes from `docs/DECISIONS.md` and the founder notes (the repo's `docs/leap/STATUS.md` is dated 2026-11-21, so it is old; I only treat its "done" rows as solid).

Group short names: [arch] arch-and-omarchy, [ubd] ubuntu-based-desktops, [ubc] ubuntu-and-canonical, [fed] fedora-and-atomic, [home] home-server-os, [nas] nas-and-virtualization, [smart] smart-home-and-iot, [ai] ai-native-boxes, [off] offgrid-and-tactical, [priv] privacy-and-mobile, [big] big-platforms, [ent] enterprise-linux, [edge] edge-and-immutable, [rob] robotics-and-drones.

## The answer first

**People switch for a feeling in the first ten minutes, and stay for control they can see and trust in the next ten months. Nobody in our market gives a non-technical household and a tinkerer both at once. That is the open lane.**

1. **Switching is won by a first run that ends in "it already works and it looks good".** Omarchy claims a running desktop "in as little as seven seconds on the fastest machines, and in less than two minutes on the majority of computers" and lets you try it from a Mac app, a Windows app or a browser without installing (https://omarchy.org, read 2026-12-07; the speed is the site's own claim). Home Assistant's easiest path is a box where "you connect power and your network" with no flashing (https://www.home-assistant.io/installation/, read 2026-12-07). Both remove the scary step.
2. **Staying is won by visible safety and a real community.** Home Assistant (about 92.8k GitHub stars, monthly releases, very large forum) is the model for a household that stays for years [smart]. Omarchy's weakness is exactly here: boot hangs, rolling-update breakage and public security attacks in its tracker [arch].
3. **The biggest swing factor is a creator, not a feature.** Omarchy's front page features videos by NetworkChuck, LinuxBTW and Lex Fridman, and ThePrimeagen is its "Agentic QA" lead (omarchy.org; [arch]). It reached 48.2k stars and 200,000+ ISO downloads of one release [arch]. That is reach we cannot buy with engineering.
4. **Customization splits into two kinds, and we need both:** a "taste" kind (themes, layouts, one-key restyle: Omarchy, Zorin, Pop) that makes people love it in week one, and a "control" kind (config as code, recipes, your own image: NixOS, Universal Blue, Home Assistant YAML) that keeps tinkerers for years [arch][ubd][fed][smart].
5. **Our edge is the thing none of them has:** one safe place where a family member taps "approve" and the owner holds the keys. Our weakness on this axis is plain: no public users, no forum, no docs site, no creator, no first signed release (founder notes; [ubd][home][big]).
6. **What OneMind's first-run must do:** finish in one sitting with no account, end with a printed/saved recovery kit, show one calm home screen with real data (never demo data), and offer a "Simple" and a "Tinkerer" door from the same screen. Details in the "take / adapt / avoid" tables.

Plain terms: **first run** = the first time the owner turns the box on and sets it up. **Rolling release** = packages update daily, no versions. **Governance** = who decides what ships. **Dotfiles / theme kit** = shared settings files that restyle a desktop. **Creator reach** = how many people see the project because a video channel or well-known developer shows it.

## Comparison table across camps

"First run" and "customization" are my reading of what the group files and the two fetched pages say; where the files had no data I wrote UNVERIFIED rather than guess.

| Camp (examples) | First run and "just works" | Customization depth | Docs and community | Ship speed | Creator reach | Risk to us on this axis |
|---|---|---|---|---|---|---|
| **Omarchy (Arch, MIT)** | ISO or try-in-browser/Mac/Windows app; first boot offers a default AI agent; 22 named themes, T cycles them (omarchy.org) | Deep for developers: themes, hooks, plugin marketplace, agent skills [arch] | Manual at learn.omacom.io, Discord, meetups, Foundation with about $24M pledged [arch] | 4.5 on 2026-11-05, 4.6 on 2026-12-05 [arch] | Very high (NetworkChuck, Lex Fridman, ThePrimeagen) | **High**: owns the "beautiful Linux with agents" story |
| **Other Arch spins (CachyOS, EndeavourOS, Manjaro, Garuda)** | Friendly installers; CachyOS adds a driver-failure QR screen and boot-menu recovery [arch] | Medium to deep; eye-candy (Garuda) | Forum-driven; Manjaro lost trust through outages [arch] | Fast, rolling | Medium (gaming) | Low: they teach hardware polish |
| **Ubuntu camp (Ubuntu, Pop!_OS, Mint, Zorin, elementary, MX, TUXEDO, deepin)** | Polished live installers; Pop has per-GPU download labels; Zorin has a familiar-layout switcher [ubd] | Pop theme packs, Zorin layouts; Mint conservative [ubd] | Big forums and years of hardware fixes (Mint, Zorin, Pop, MX) [ubd]; Canonical docs and Pro support [ubc] | Mint yearly, Pop tracks new kernels (Linux 7.2 announced about 2026-11-24) [ubd] | Medium to high (Mint, Pop) | **High on "modern hardware" and installer polish** |
| **Fedora and image-based desktops (Fedora, Bazzite, Bluefin, SteamOS, ChromeOS, NixOS, Vanilla OS)** | "Install once, it updates itself safely"; SteamOS is console-like; Bluefin ships a `ujust` recipe command [fed] | Universal Blue: anyone forks an image from a template; NixOS: whole system as code [fed] | Bazzite 9.5k stars; NixOS 26.05 had 2,842 contributors [fed] | Fedora 45 on 2026-11-03; rolling for Bazzite [fed] | High in gaming (Bazzite, Steam) | Medium: they own "install on any PC and it just updates" |
| **Home-server OS (umbrelOS, CasaOS/ZimaOS, Olares, StartOS, Cloudron, YunoHost, FreedomBox, HexOS)** | App-store-first, web dashboard, often phone clients; HexOS and Unraid use wizards [home][nas] | Apps and community stores; the OS itself is mostly fixed | umbrelOS 12.7k stars plus forum; CasaOS 37.8k stars but last release 2024-12-19 and an "abandoned?" thread [home] | umbrelOS 2.x betas; StartOS rc.5 on 2026-12-06 [home] | Medium (home-lab channels, UNVERIFIED names) | **High**: same household buyer, shipped apps and clients |
| **Smart home (Home Assistant, openHAB, Hubitat, Apple, Google, Samsung)** | Home Assistant Green: plug in and go; OS is read-only A/B [smart] | HA: dashboards, YAML, Node-RED, ESPHome, HACS [smart] | HA: 92.8k stars, 39.5k forks, very large forum, monthly release (2026.12 on 2026-12-02) [smart] | Monthly | High, community-driven | **High**: the standard for "family keeps it for years" |
| **AI boxes and apps (Olares, Ollama, Open WebUI, LocalAI, ClawBox, DGX Spark)** | One command or one app; model pickers; Olares needs an Olares ID [ai][home] | Model galleries, per-device models [ai] | Ollama about 189k stars, Open WebUI 160k, OpenClaw 396k [ai] | Weekly | Very high | Medium: they own "local AI is easy" |
| **Off-grid and tactical (Project NOMAD, PrepperDisk, Kiwix, OpenTAKServer, Meshtastic, MeshCore)** | One-line installers, content bundles by size; NOMAD reached about 45k stars in about 17 months [off] | Content packs, radio roles | Meshtastic 8.7k stars, MeshCore 4.2k [off] | Fast (OpenTAKServer 1.8.4 five days before 2026-12-07) [off] | Medium to high in prepper circles | **High** on the "doomsday" story |
| **NAS and virtualization (Proxmox, TrueNAS, Unraid, Synology, QNAP, UGREEN)** | Wizards (Unraid 7.3, UGREEN); Synology apps work for families [nas] | Deep on storage and VMs | Big forums, paid support, resellers [nas] | Release trains | Low to medium | Medium: they own "trusted for my data" |
| **Privacy and mobile (Qubes, Tails, GrapheneOS, /e/OS, postmarketOS, Librem)** | Hard for beginners except Tails and Murena phones [priv] | Compartments, trust levels | Years of public scrutiny; docs strong (UNVERIFIED depth) [priv] | Fixed trains with stated end-of-life dates [priv] | Medium | Low, but they own "trust" |
| **Enterprise and edge (RHEL, SUSE, Oracle, Canonical Core, Talos, Flatcar, Mender, balena)** | Made for admins, not families [ent][edge] | Deep, but through config and APIs | Excellent docs, paid support, written support clocks [ent] | Slow, planned | Low | Low: not our buyer, but they set the docs and support-clock bar |
| **Big platforms (Windows, macOS, ChromeOS, Android, iOS, Alexa, SmartThings)** | The bar for a parent: sign in and it works; a named update promise (ChromeOS: 10 years from platform release) [big] | Medium, closed | Retail, repair networks, enormous catalogues [big] | Monthly | Highest | Medium: trust by logo; we must earn "verify us yourself" [big] |

## The recurring patterns (each with who shows it and a source)

**P1. The first ten minutes decide the switch, and the winners remove one scary step.**
- Omarchy: seconds-to-minutes install claim and a try-without-installing path (omarchy.org). Home Assistant Green: power and network only (home-assistant.io/installation). Pop labels downloads by GPU ("NVIDIA 16-series and newer", "ARM") so the owner picks the right file [ubd]. CachyOS shows a QR code when a driver fails, so the failure screen is calm [arch]. Unraid 7.3 and UGREEN use wizard-first setup [nas]. HexOS runs a local-AI wizard sized to your GPU [home].
- Counter-example: Olares needs an Olares ID created in a phone client before the box activates, and has an 8 GB / 150 GB floor [home]. People tolerate that only for a $4,699 machine.

**P2. "Beautiful by default" wins attention, and a one-key restyle keeps it.**
- Omarchy: a theme restyles terminal, bar, notifications and wallpaper at once; 22 listed themes (omarchy.org). Garuda sells eye candy [arch]. Pop "Constellations" and Zorin layouts are packs [ubd]. ML4W and HyDE dotfile kits (5.1k and 9.8k stars) feed the same taste [arch].
- Our direction already matches: founder chose Spaces plus kits (D-041; customization is key), Atlas design and Sovereign colours (founder notes).

**P3. Familiarity lowers fear for non-technical people.**
- Zorin's familiar-layout switcher and Mint's conservative design [ubd]; Synology DSM and UGOS Pro "already work for families" [nas]; ChromeOS Flex pitches "turn your old laptop into something safe" [big]. The tinkerer camp (Arch, NixOS) does the opposite and loses households.

**P4. Trust is built with predictability written down.**
- Mint: yearly cadence, stated upgrade paths [ubd]. postmarketOS: June/December releases, each with a stated end-of-life [priv]. ChromeOS: 10-year promise [big]. Red Hat, SUSE, Oracle publish support clocks [ent]. Fedora CoreOS keeps a public "known broken" list [edge]. GrapheneOS labels old phones "legacy" and "not recommended" [priv]. Manjaro lost trust through outages and certificate lapses [arch].

**P5. Safe updates are now table stakes, and the quiet ones win.**
- Snapshot before every update (TUXEDO Btrfs + Snapper) [ubd]; Omarchy snapshots and boots back from the Limine menu [arch]; CachyOS recovery tool [arch]; Home Assistant's read-only A/B OS [smart]; Fedora Atomic, Bazzite, SteamOS, Vanilla Continuity [fed]; HexOS 7-day update hold with restore points; Cloudron/YunoHost "no backup, no update" [home]. The complaint side: Omarchy rolling-dependency breaks and a 7.3.6 kernel hang on Ryzen + RTX 4060 Ti [arch]; umbrelOS 2.0 upgrade left Bitcoin apps "not running" on a Pi 4 [home].

**P6. Community engines are cheap and repeatable.**
- Omarchy: plugin competitions (top ten share $10,000), meetups, Discord, patron programme, artist residencies (omarchy.org; [arch]). elementary: pay-what-you-can plus sponsor early access [ubd]. Hardware-sponsor loop (Beelink, Framework) [arch]. Universal Blue: "everyone can make a Universal Blue" template [fed]. Home Assistant: HACS marketplace, ESPHome, forum [smart].
- Governance varies: foundation (Omacom, NixOS Foundation, GNOME Foundation) vs company (Canonical, Umbrel, Eshtek) vs volunteer (Mint, MX). Neglect is the visible failure: CasaOS has 37.8k stars but its last release is 2024-12-19 [home]; CalyxOS paused in 2025 and stranded users [priv].

**P7. Creator reach beats engineering for awareness.**
- Omarchy (DHH, plus featured videos from NetworkChuck, LinuxBTW, Lex Fridman; ThePrimeagen on the team) (omarchy.org; [arch]). Project NOMAD reached about 45k stars in about 17 months with one install command and an offline-AI-in-a-box story [off]. Bazzite and SteamOS ride gaming audiences [fed]. Home Assistant rides a community of home-lab creators (names UNVERIFIED). Creator effects are not copyable by code; they come from a clear opinionated story, a one-command install and something shareable on screen.

**P8. "AI on first boot" has arrived as the new onboarding hook, and the safe version is empty.**
- Omarchy offers a default agent on first boot, and a crash notification can send the dump to the agent; 4.6 adds local-model picker filtered to hardware (omarchy.org; [arch]). Bluefin ships local-model tooling [fed]; HexOS sizes models to your GPU [home]; Home Assistant has "Assist handles commands first" then an LLM fallback [ai]. No approval gate for agent actions was described for Omarchy (UNVERIFIED beyond pages read) [arch]. Microsoft's Recall backlash shows what happens without opt-in, encryption and delete [big].

**P9. Documentation quality tracks funding and age.**
- Strong: Red Hat/SUSE (paid), Proxmox, Canonical, Arch wiki (not re-fetched today), Home Assistant [ent][nas][ubc][smart]. Growing fast: Omarchy Manual (getting started, dual-boot, unattended installs, AI setup, Windows VM) plus a ten-point "Doctrine" page (omarchy.org). Thin: HexOS docs repo has 19 stars [home]; StartOS size UNVERIFIED. No group file scored docs numerically, so treat this row as a pattern, not a ranking.

**P10. Hardware honesty (a "tested on" list) is a switching reason on its own.**
- Pop's labelled downloads [ubd], Canonical's certified list [ubc], Omarchy's per-board firmware for 33 Snapdragon laptops (the 33 figure is UNVERIFIED this pass) [arch], GrapheneOS device tiers [priv], Proxmox's opt-in newer kernel (7.3 beside 7.0 default) [nas], Mint's HWE ISO and MX "advanced hardware" ISO [ubd]. The Ubuntu camp's real edge is "works on my new laptop"; our Debian 13 base is conservative by design, so we need a published list and a newer-kernel option.

## What this means for OneMind

What we have today (founder notes and decisions; repo STATUS is dated 2026-11-21 and not a full audit): the D-016 desktop (wallpaper, windows, dock) as the only front door (D-018); Spaces and kits (D-041); a first-run wizard and passkey sign-in in review as of the old STATUS (CORE-DASH-9); recovery kit chain still needing work (#1191, #1193, #1194, #1319); simple sign-in with optional passkeys (D-034); box export/import (#1287) and config stack (#1324, #1328, #1330) needing work; Map twin, Work screens, Market kits and one-step installs, Plugins roll back, offline address lookup, passkeys on the Dell's screen all not built; first signed release and the YubiKey ceremony still ahead; no public release, forum, docs site or creator tie yet.

### TAKE (copy the idea, never code)

| # | What to take | From (source) | Our repo today | Concrete next step |
|---|---|---|---|---|
| T1 | **Try before install**: a browser or app preview of the desktop with real-looking but clearly labelled sample content | Omarchy try-in-browser/Mac/Windows (omarchy.org) | Nothing public. Note our "no demo data" rule: the preview must say "sample" and never appear inside a real box | Make a read-only public "tour" page built from a recorded real lab session; owner: site lane; no box data |
| T2 | **Plain "which download is mine" page** with hardware labels, Supported / Legacy / Not recommended tiers | Pop; GrapheneOS tiers [ubd][priv] | Pi 5 image was `todo`; "runs on almost any machine" is still a goal | Publish a tested-on page seeded only with the lab ring and Zeus's devices; fill as results arrive |
| T3 | **Calm failure screens** (QR to a help page, plain words, rescue option) | CachyOS driver QR [arch]; Fedora CoreOS known-broken list [edge] | Lane S rescue system and whole-box restore are in the plan (D-043) | Add a "what happened and what to do" screen spec to the rescue lane brief |
| T4 | **Wizard-first onboarding that creates the recovery kit in the same flow, refuse to finish until saved** | Unraid 7.3, UGREEN [nas]; matches founder call 2026-11-27 (kit download and print, refuse to finish) | Recovery kit chain needs real work; "setup saving the recovery key into your kit" is a noted follow-up | Land #1191/#1193/#1194/#1319 and make it step 3 of first run; then record a screen capture of the whole flow as a regression test |
| T5 | **One-key restyle** and named theme packs that change everything at once | Omarchy themes, Zorin layouts [arch][ubd] | Spaces and kits (D-041), Atlas design | Ship 5-8 named theme/kit packs in the first release; one picker in Settings and one key on the desktop |
| T6 | **Update promise in plain words**: "this box gets security updates until DATE" and a public changelog/known-issues page | ChromeOS, postmarketOS, Red Hat, Fedora CoreOS [big][priv][ent][edge] | Debian dates exist (2028-08-10, 2030-06-30, 2035-06-30 per [ent]); our own signed-key promise not defined | Write a one-page support-clock table per image, tied to Debian dates, no promise beyond them |
| T7 | **Snapshot before every update and a visible restore point** | TUXEDO, Omarchy, HexOS [ubd][arch][home] | restic pre-snapshot in the updater (PR #15, done) | Show it in the dashboard: "restore point made 10:42, tap to go back" (and add "hold updates 7 days") |
| T8 | **Community engines**: plugin/kit contests, meetups, patron page, sponsor-hardware loop | Omarchy, elementary, Beelink/Framework [arch][ubd] | None | After first signed release: one kit contest, a Discord or Matrix room, and an open "Compatible hardware" sponsor outreach (Beelink-class) |
| T9 | **Local-model picker that only lists models that fit this box**, one recommended | Omarchy 4.6; HexOS GPU-sized wizard [arch][home] | Model Manager vision (#371, #240), Hermes app | Make it the AI step of first run, off by default until the owner agrees |
| T10 | **One friendly command for common jobs** (`ujust` style) | Bluefin [fed] | `onemind` CLI exists; CLI groups on this branch | Add a `onemind help me` list in plain words and print the same list in the dashboard |

### ADAPT (take the idea, change it to fit our rules)

| # | Idea | Why we change it | Our repo today | Concrete next step |
|---|---|---|---|---|
| A1 | **Agent on first boot** (Omarchy) | Ours must go through the approval gateway; no vendor account required; AI never actuates without a person (founder rules, D-027, D-028, D-045/D-046) | Gateway with owner-only approvals is done (#9); Hermes app packaged | First-run AI step: "Your assistant is ready. It can look but cannot act until you approve." Show one sample approval so the owner learns the tap |
| A2 | **Share a model across your own machines** (Omarchy uses Tailscale) | D-044: own Headscale plus our own client build, no Tailscale servers | Headscale mesh PR #37 merged earlier; mesh engine decision made | Build it over our mesh, show it as one switch ("use this box's model on my laptop") |
| A3 | **Family layout switcher / familiar desktop** (Zorin) | Our desktop is Spaces; "familiar" means a household Space with big tiles, plus a Tinkerer Space with terminal/CLI/config | Spaces and kits direction (D-041); Work screens and Map twin not built | Define exactly two starter Spaces, "Home" (big tiles, approvals, files, photos, map) and "Workbench" (terminal, config, logs) and make the first-run choose one |
| A4 | **Config as code, reproducible, shareable** (NixOS, Universal Blue, Home Assistant YAML) | Tinkerers stay for this. Must stay owner-held and exportable (D-036) | Config stack #1324/#1328/#1330 needs work on top of export/import #1287 | Prioritise #1287 so "export my whole setup as a file and import it on a new box" works; this is the tinkerer's key retention feature |
| A5 | **Two-mode OS** (SUSE immutable by default plus Standard Mode escape; deepin "Solid" off switch) [ent][ubd] | Keep the signed image; the escape belongs in the rescue console, not the normal UI | Read-only A/B image done (#10); signing pending | Document a "tinkerer mode" that uses Debian-native tools (e.g. systemd-sysext or an owner-signed overlay: UNVERIFIED fit, check before promising) with a clear "this voids rollback" notice |
| A6 | **Build-your-own-box-image template** (Universal Blue) [fed] | Our trust story needs signed output from owner's key | Kits idea; Market kits not built | Spike: a documented "fork a kit" flow producing a signed kit, before offering "fork an image" |
| A7 | **Newer-kernel option for new hardware** (Mint HWE, Proxmox 7.3 opt-in, Pop) [ubd][nas] | Debian native first: use Debian backports | Debian 13 base (D-007) | Test the trixie-backports kernel on the lab ring and Beelink-class hardware; publish as an opt-in channel after signed release |
| A8 | **Opt-in "tell us how it went" without telemetry** (Ubuntu Insights consent screen) [ubc] | Our stance is no outside account and no telemetry by default | No telemetry by design | One consent screen; default "no"; if yes, data goes only to the owner's own box or an owner-chosen address |
| A9 | **Public "verify us yourself" page** (Apple PCC style) [big] | We can do it fully: reproducible builds (umbrelOS 2.1 does) [home] | Signed release pending; nightly SBOM/CVE pipeline done | After first signed release, publish how to check the signature, SBOM and audit chain on your own machine |

### AVOID

| # | Avoid | Seen in | Why | Our guardrail |
|---|---|---|---|---|
| V1 | **Account to activate a box** | Olares ID [home]; Canonical Pro tie-in [ubc]; HexOS cloud sign-in [home] | Breaks our sovereign promise | Keep "no outside account" a tested first-run property (founder rule; D-001) |
| V2 | **Free-to-paid switch that angers users** | ZimaOS 1.5.0 [home]; ZimaOS/CasaOS neglect | Community trust loss | Publish licence and what is always free before launch (UNVERIFIED that we plan paid tiers) |
| V3 | **A rolling base** | Arch family [arch] | Breakage is the top complaint; we have signed A/B | Offer channels (stable / preview) only on top of the image |
| V4 | **Stalled project with a big star count** | CasaOS (last release 2024-12-19) [home]; CalyxOS pause [priv] | Stars hide neglect | Keep a visible "last release" and bus-factor plan (keys held in 3 places, per founder notes) |
| V5 | **Demo data or sample content shown as real** | Our own rule (founder, 2026-12-02) | Trust | Every empty state is honest; the tour page is labelled sample |
| V6 | **Heavy, slow containers hurting daily feel** | Firefox snap lesson [ubc] | Daily polish suffers | Measure cold start of every Market app and show it |
| V7 | **Copying code from non-Apache-compatible licences** | Reticulum, AGPL projects (Olares) [off][home] | Licence | Pattern only, as in the repo rule |

## What a non-technical household needs versus what a tinkerer needs (one design)

| Moment | Household | Tinkerer | One shared answer |
|---|---|---|---|
| Before install | A tour and a "which box" page in plain words | Hardware list, kernel, repro-build facts | Same page, two tabs: "Simple" and "Details" |
| First run | No account, no jargon, 10 minutes, a printed recovery kit | Skip steps, unattended install, import a config file | One wizard with an "Advanced" fold; unattended file for tinkerers (Omarchy manual has an unattended-install page too) |
| First screen | Home Space: approvals, files, photos, map, one assistant | Workbench Space: terminal, logs, config, CLI | Pick at first run; switch any time with one key |
| Customize | Pick a theme/kit | Edit config, fork a kit | Same files under both; the theme picker writes the same config the tinkerer edits |
| Update | Automatic, quiet, with a restore point | Channels, hold, rollback by hand | Same engine; the UI differs |
| Something breaks | A calm screen with a QR to help and a "go back" button | Logs, `onemind` CLI, rescue console | Rescue lane (D-043) |
| Trust | "Nothing happens without my tap" | "Verify the signature and audit chain myself" | Approvals plus verify page |

## The 5 biggest risks to us on this axis

1. **Omarchy wins the story first.** Money (about $24M pledged), creators, 48.2k stars and a first-boot agent already shipped [arch]. If our public arrival is late or looks like a copy, the "beautiful Linux that runs AI" lane is gone. Mitigation: do not fight on laptops; own "a box the whole family can safely leave running", and show the approval tap in a short real recording.
2. **We have no first signed release, no public users and no docs site.** Every "trust" pattern (P4, P5, P9) depends on shipping; the YubiKey ceremony and first signed release are still ahead (founder notes; [fed][ent]). Without it, "owner holds the keys" is a claim, not a feature.
3. **The first run is unfinished.** Recovery kit chain, box export/import, config stack, Work screens, Map twin, Market kits and one-step installs are on the "needs work / not built" list (founder notes), while Home Assistant, umbrelOS and Unraid already ship wizard-first onboarding [smart][home][nas]. A rough first ten minutes loses the household for good.
4. **The Ubuntu camp's modern-hardware edge.** Pop on Linux 7.2, Mint 27 beta on 7.0, Canonical's certified lists and OEM pre-installs [ubd][ubc] make "it works on my new laptop" their story, and our Debian 13 base is deliberately conservative. Mitigation: published tested-on list plus an opt-in newer-kernel channel via Debian backports (A7).
5. **No community engine and a bus-factor story.** Forums, meetups, contests and a creator are absent, and a stalled project is punished fast (CasaOS; CalyxOS) [home][priv]. We are a founder plus agents, while competitors hire (Omarchy foundation, Canonical about 600-1,300 staff, headcount UNVERIFIED) [arch][ubc]. Mitigation: pick one community home (a Matrix or Discord room), a visible public changelog on a fixed cadence, and a first creator relationship before launch (see below).

## Next steps in order (smallest first)

1. Write down the two starter Spaces ("Home", "Workbench") and the first-run step list (T4, A1, A3); put them in the dashboard first-run brief. Owner: UI lane.
2. Finish the recovery kit chain so first run can refuse to complete without it (#1191, #1193, #1194, #1319).
3. Land box export/import (#1287); it is the tinkerer's retention feature and the household's "I can move to a new box" feature.
4. Create a "tested on" page seeded from the lab ring and Zeus's own devices (T2, P10).
5. Define the support-clock table and update-promise page (T6) from Debian dates.
6. After the first signed release: public "verify us yourself" page (A9), one kit contest, a community room (T8), and a short real-screen demo video for creators (see creator note).

**Creator note (founder decision, not mine):** Omarchy's effect came from a recognisable founder plus an opinionated story plus a one-command install (omarchy.org; [arch][off]). Our version is "the box your family can control with AI that asks first". The group files did not research which creators cover sovereign/home-server topics (names UNVERIFIED); that is a gap for a later pass.

## Gaps in this cross-cut (UNVERIFIED, for a later pass)

- Documentation quality is described, not scored; no group file measured it. Next pass: read the docs of Home Assistant, umbrelOS, Omarchy and Fedora Atomic side by side.
- Community sizes mix GitHub stars (not users) with forum claims; forum sizes were mostly UNVERIFIED [home][ubd]. Stars measure attention, not installs.
- Creator reach for the home-server and prepper camps was not researched; only Omarchy was confirmed from its own page (omarchy.org, 2026-12-07; the page is promotional).
- Home Assistant's real onboarding steps were on a separate "Onboarding" page that I did not read; I only have the installation page claims.
- Omarchy's "seven seconds / two minutes" install time is the site's own claim, not independently measured.
- The STATUS file is dated 2026-11-21; items I mark "in review" or "not built" may have changed since. Re-check before repeating them to anyone outside the team.
