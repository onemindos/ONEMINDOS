<!-- SPDX-License-Identifier: Apache-2.0 -->
# Big platforms as competitors for the home (Microsoft, Apple, Google, Amazon, Samsung)

**Group:** big-platforms · **Read on:** 2026-12-07 · **Status:** draft for founder review
**Ties to the build:** D-007 (Debian base), D-001 (open core), sovereign positioning (works offline, no outside account, owner holds the keys), D-027/D-028 (AI never actuates without approval), D-036 (open data export).

> ### Answer first (for Zeus)
> These five are not selling an operating system. They sell a **door into their cloud**: the OS, the app store, the AI, the storage and the smart home all hang off one account that they own. A household gets a lot for little money, but it rents everything and cannot run it with the internet off.
> - **Where we cannot win:** polish, hardware choice, app count, and big-company AI models. Do not try.
> - **Where we can win:** things they will not do because it hurts their business: works fully offline, no account, you hold the keys, open licence, open data export, AI that asks permission, runs on any old PC.
> - **Biggest threats (0 to 5):** Apple 4, Google 4, Microsoft 3, Amazon 3, Samsung 2. Apple and Google own the phone and the family, so they win the household by default. The risk is not that they copy us, it is that "good enough and already in my pocket" is hard to beat.
> - **Biggest opening this year:** trust damage. Windows forces an online account and pushed AI nobody asked for; Ring face-recognition and a police-linked partnership drew backlash; Android is tightening who may install apps. People are actively looking for a way out.
>
> **Evidence note.** Most facts below come from the vendor's own page where the fetch worked, otherwise from news coverage found by web search on 2026-12-07. Where only a secondary or opinion source was found, the line says UNVERIFIED. Prices change often; re-check before quoting outside the team. Licences are stated per product. We copy patterns, never code.

**Terms used once:** *A/B image* = two copies of the OS on disk, boot the new one, fall back to the old if it fails. *Secure Boot* = firmware only starts software signed by a trusted key. *NPU* = a chip block for AI maths; *TOPS* = its speed rating. *Sideloading* = installing an app from outside the official store. *Matter* = the open smart-home standard.

---

## 1. Microsoft: Windows 11 (+ Copilot, Recall, Windows on ARM)

- **What it is:** The default PC operating system. Windows 11 is the current line (newest is 26H2, available 2026-09-29; 26H1 on 2026-02-10 is only for new devices; 25H2 was 2025-09-30: [Microsoft Learn release page](https://learn.microsoft.com/en-us/windows/release-health/windows11-release-information), read 2026-12-07); Copilot is the built-in AI assistant; Recall is an opt-in "photographic memory" of your screen on Copilot+ PCs.
- **Who makes it and how they earn:** Microsoft. Windows licences sold through PC makers, Microsoft 365 subscriptions, ads/services in the OS, cloud (Azure). Microsoft 365 Personal/Family rose to $10 and $13 a month in Jan 2025 when Copilot was bundled ([TechSpot](https://techspot.com/news/106397-microsoft-365-personal-family-plans-now-include-ai.html), read 2026-12-07). A $19.99/month Premium tier exists ([Thurrott](https://www.thurrott.com/cloud/microsoft-365/327639/microsoft-365-premium)).
- **Base OS and build:** Closed-source Windows NT kernel. Package/installer based, not an A/B image: monthly cumulative updates, in-place; rollback is limited to "uninstall update" and recovery media. Secure Boot and TPM 2.0 are required for Windows 11 ([Microsoft specs](https://www.microsoft.com/en/windows/windows-11-specifications), read 2026-12-07). Signed by Microsoft keys; the owner cannot replace them.
- **Hardware:** Minimum: 2-core 1 GHz 64-bit CPU, 4 GB RAM, 64 GB storage, UEFI Secure Boot, TPM 2.0, DirectX 12 GPU ([same page](https://www.microsoft.com/en/windows/windows-11-specifications)). Copilot+ PC adds an NPU of 40+ TOPS, 16 GB RAM, 256 GB SSD (Ryzen AI 300/400, Core Ultra 200V/300V, Snapdragon X). Old machines: the TPM/CPU rule left many pre-2018 PCs unsupported; Windows 10 free updates ended 2025-10-14; a consumer ESU (extra updates) ran to 2026-10-13 for $30, or free via Microsoft Account backup sync or 1,000 Rewards points (news coverage only; Microsoft's own support page was not reachable on 2026-12-07, so UNVERIFIED at the primary; [Tom's Hardware](https://www.tomshardware.com/software/operating-systems/microsoft-will-charge-windows-10-users-usd30-per-year-for-security-updates)). ARM: Windows on ARM runs on Snapdragon X; x86 apps via emulation. NVIDIA: first-class drivers.
- **Apps and extensibility:** Microsoft Store plus the open-ended win32 world (the largest desktop app catalogue anywhere; exact count UNVERIFIED). WSL runs Linux inside Windows. Developer experience is the strongest of the five (Visual Studio, WinUI, PowerToys).
- **AI (shipped vs announced):** Shipped: Copilot app and cloud chat, Copilot+ PC features (Recall, Click to Do, live captions) on NPU PCs, Windows ML for developers. Announced but not delivered: the "agentic OS" vision; reporting says the agentic features never reached even Insiders and Microsoft paused new Copilot buttons in Jan-Feb 2026 and is reworking Recall ([Windows Central via search, 2026-02](https://www.windowscentral.com/microsoft/windows-11/user-reactions-show-microsofts-ai-problem-on-windows-11-isnt-technical-its-trust); single-source, UNVERIFIED by Microsoft). Models are mostly cloud (OpenAI-derived, proprietary); a few small on-device models.
- **Offline and sovereignty:** Runs offline after setup, but setup now pushes a Microsoft Account: Microsoft removed the BypassNRO and local-only setup commands in 2025 ([The Register](https://www.theregister.com/2025/10/07/windows_11_local_account_loophole/)); later 2026 reports say more tricks were patched ([Windows Latest](https://www.windowslatest.com/2026/10/13/one-click-let-you-escape-microsofts-forced-sign-in-on-windows-11/); sources disagree on how complete, UNVERIFIED). Domain-join and custom ISO routes remain. Telemetry is on at a basic level; the owner does not hold the platform keys.
- **Security and privacy:** Strong hardware security (TPM, Secure Boot, BitLocker, Windows Hello), huge attack surface and malware target. Recall drew a privacy storm in 2024; it was redone as opt-in with encryption and Windows Hello ([Pureinfotech](https://pureinfotech.com/microsoft-windows-11-ai-brakes-copilot-recall/)). A US university IT office still advises users not to enable it ([UPenn ISC](https://isc.upenn.edu/node/864)).
- **Customization and community:** Huge, but mostly third-party tweaks; Microsoft keeps removing registry workarounds. Core is closed; some pieces open on GitHub (WSL, Terminal, PowerToys; star counts not checked, UNVERIFIED).
- **Licence:** Proprietary (EULA). Some tools MIT.
- **Price:** Bundled in new PCs; retail licence amounts UNVERIFIED (not checked today); free upgrade path from Windows 10 existed.
- **What users love:** Compatibility with everything, games, drivers, enterprise tooling, WSL.
- **What users complain about:** Forced account sign-in and ads ([Windows Central](https://www.windowscentral.com/microsoft/windows-11/microsoft-triples-down-and-blocks-even-more-microsoft-account-bypasses-on-windows-11-an-online-account-is-non-negotiable)); "AI everywhere" and loss of trust ([TechRadar](https://www.techradar.com/computing/windows/ill-believe-it-when-i-see-it-windows-11-users-are-cynical-about-microsofts-promises-to-fix-the-os-and-stop-pushing-ai)); hardware cut-off pushing e-waste.
- **Latest release and date:** Windows 11 26H2, general availability 2026-09-29, updates for Home/Pro until 2028-10-10 ([Microsoft Learn](https://learn.microsoft.com/en-us/windows/release-health/windows11-release-information), read 2026-12-07). 25H2 (2025-09-30) is still supported to 2027-10-12.

## 2. Apple: macOS, iOS, iCloud, Home, Apple Intelligence, Private Cloud Compute

- **What it is:** Apple's closed family of devices and software (macOS Tahoe 26, iOS/iPadOS, HomePod/Apple TV, Apple Home) tied together by an Apple Account and iCloud.
- **Who makes it and how they earn:** Apple. Sells hardware at high margin; services (iCloud+, App Store cut, Apple One, AppleCare) add recurring income. iCloud+ example US prices: 50 GB $0.99, 200 GB $2.99, 2 TB $9.99 per month ([Apple support US page](https://support.apple.com/en-us/108047), read 2026-12-07; also 6 TB $29.99 and 12 TB $59.99).
- **Base OS and build:** Darwin (XNU kernel; partly open-source), proprietary layers. macOS uses a sealed signed system volume with signed, snapshot-based updates (can roll back an update in practice but not user-chosen; details UNVERIFIED today). Secure Boot is owner-limited by design on Apple silicon; Apple holds the keys.
- **Hardware:** Apple-only. macOS 26 Tahoe is the last release for Intel Macs; macOS 27 ("Golden Gate") supports Apple-silicon Macs only (2020 or later), confirmed on [Apple's macOS page](https://www.apple.com/macos/macos-sequoia/), read 2026-12-07 ([Engadget](https://www.engadget.com/2189939/reminder-macos-27-won-t-work-on-intel-macs/), [TidBITS](https://tidbits.com/2026/07/20/the-real-system-requirements-for-%ef%a3%bfos-27/); secondary, Apple's page not fetched). Intel Macs do not get Apple Intelligence. No NVIDIA support; no generic PC install (Hackintosh ends with Intel).
- **Apps and extensibility:** App Store (curated, 30% cut, notarisation); the EU forces alternative stores on iOS only. Homebrew and Unix tools on macOS. Developer tooling is excellent but requires Apple hardware and a paid developer account for distribution.
- **AI (shipped vs announced):** Shipped: on-device Apple Intelligence (writing tools, summaries) and a Foundation Models framework that lets third-party apps use the on-device model offline at no cost ([Apple newsroom](https://www.apple.com/jo/newsroom/2025/09/apples-foundation-models-framework-unlocks-new-intelligent-app-experiences/)). The big Siri rebuild was delayed repeatedly through 2025-26 ([TechSpot](https://www.techspot.com/news/111303-apple-delays-siri-ai-upgrades-again-technical-challenges.html)). At WWDC 2026-06 Apple announced a Gemini-derived Siri model running on Private Cloud Compute, partly in Google Cloud on NVIDIA hardware ([Simon Willison](https://simonwillison.net/2026/jun/8/wwdc); Apple's own security blog confirms Apple used Gemini technology for its models and extended PCC to Google Cloud systems with NVIDIA GPUs, rolled out gradually: [Apple security blog](https://security.apple.com/blog/expanding-pcc), read 2026-12-07). Models are closed.
- **Offline and sovereignty:** Devices work offline, but an Apple Account is required to use the App Store, iCloud and most features; Apple Home needs a home hub (HomePod/Apple TV) for automations and remote access. Keys are Apple's. Advanced Data Protection gives end-to-end iCloud encryption as an opt-in (not re-checked today).
- **Security and privacy:** The best consumer privacy reputation: on-device first, Secure Enclave, and Private Cloud Compute (cloud AI on Apple-built servers with published images; researchers got a research mode and bounty access in 2026: [Apple](https://security.apple.com/blog/expanding-pcc), [academic audit](https://arxiv.org/html/2605.24239)). Still "trust us, with receipts", not owner-held.
- **Customization and community:** Limited by design; very large developer community; Darwin and WebKit open, rest closed. Star counts not meaningful.
- **Licence:** Proprietary; some components Apache/APSL.
- **Price:** Hardware-bundled; no OS fee. iCloud as above.
- **What users love:** Polish, device-to-device handoff, privacy brand, long hardware life and resale.
- **What users complain about:** Siri lagging for years ([AppleInsider](https://appleinsider.com/articles/25/06/10/apples-ai-rollout-leaves-siri-behind-long-time-fans-are-asking-questions)); Foundation Models quality regression in iOS 26.4 per developer forum ([Apple forums](https://developer.apple.com/forums/thread/820819)); Intel Macs cut off; walled garden and repair/upgrade lock-in.
- **Latest release and date:** macOS Tahoe 26 (2025-09); macOS 27 shown 2026-06 (shipping date UNVERIFIED).

## 3. Google: ChromeOS, Android, Google Home, Gemini, Workspace / Google One

- **What it is:** The other family-wide platform: Android on phones/TVs/cars, ChromeOS on laptops (merging with Android), Google Home/Nest for the house, Gemini as the AI, Google One/Workspace for storage and office tools.
- **Who makes it and how they earn:** Google (Alphabet). Mostly ads and data; plus subscriptions. Google Home Premium: Standard $10/month ($100/year), Advanced $20/month ($200/year), included in Google AI Pro/Ultra ([Google blog](https://blog.google/products/google-nest/googe-home-premium-google-ai-pro-subscription/), [TechRadar](https://www.techradar.com/home/smart-home/google-home-premium-is-here-to-replace-nest-aware-heres-how-much-it-costs-and-who-gets-it)). Google's own blog says Home Premium is included with AI Pro (Standard plan; Advanced is a $10/month upgrade) and Ultra (Advanced). AI Pro is $19.99/month with 5 TB storage per April 2026 reports ([Android Authority](https://www.androidauthority.com/google-ai-pro-plan-5tb-3654227/), secondary); the cheaper tiers' prices conflict across sources, UNVERIFIED.
- **Base OS and build:** Android = Linux kernel plus Google's userland; AOSP is open source; Google reportedly moved to two source drops a year in 2026 (heise, secondary; AOSP's own page shows 26Q2 and 26Q4 labels but states no policy, so UNVERIFIED as a stated change) and keeps key parts (Play Services) closed ([heise](https://heise.de/-11132493)). ChromeOS = Gentoo-derived, A/B image with verified boot and automatic rollback; the nearest cousin to our design. Google confirmed ChromeOS is being rebuilt on Android's core technology, first results due 2026 ([9to5Google](https://9to5google.com/2025/07/14/google-confirms-chromeos-android-merging-single-platform/)); a launch under a "Googlebook" name is rumoured, UNVERIFIED.
- **Hardware:** Chromebooks: Google certifies hardware and promises 10 years of updates from platform release ([Google](https://blog.google/products-and-platforms/products/education/automatic-update-extension-chromebook/)). ChromeOS Flex installs on old PCs (requirements not fetched today, UNVERIFIED). Android runs on ARM, with phone-grade GPUs; no NVIDIA desktop story. Nest/Google TV hardware sold directly.
- **Apps and extensibility:** Google Play (millions of apps; exact count UNVERIFIED). Sideloading is being narrowed: Google's developer verification requirements; per Google's 2026-03-19 post, the advanced flow for power users (developer mode, a one-day wait, biometric or PIN check, then "Install Anyway") and limited-distribution accounts arrive in August 2026, with requirements taking effect after that (no exact date given; the "global through 2027" timing is from secondary press, UNVERIFIED) ([Android Developers Blog](https://android-developers.googleblog.com/2026/03/android-developer-verification.html), [Android Authority](https://www.androidauthority.com/android-developer-verification-rollout-sideloading-flow-3653395)); F-Droid warned it is incompatible with its model. ChromeOS also runs Linux containers (Crostini) and Android apps.
- **AI (shipped vs announced):** Shipped: Gemini on Android and in Workspace; Gemini for Home on speakers and cameras (subscription for the best features); small on-device Gemini Nano on some phones. Announced: Android-PC merge with Gemini built in. Models: Gemini closed; Gemma open-weight models exist (licence terms not rechecked, UNVERIFIED).
- **Offline and sovereignty:** Phones work offline; Google account is needed for Play, Gemini, Home. Google Home is cloud-first (local control through Matter exists but account-tied). Telemetry is extensive. Keys and update signing are Google's.
- **Security and privacy:** Strong platform security (verified boot, Titan chips, Play Protect), but the business model is data; users must trust Google's controls.
- **Customization and community:** Android has a huge custom ROM scene (LineageOS, GrapheneOS) that is now squeezed by fewer AOSP drops and verification rules; ChromeOS is locked-down by comparison.
- **Licence:** AOSP Apache-2.0 (plus GPL kernel); Gemini, Play Services, ChromeOS branded builds proprietary. Chromium OS source is open (BSD-style).
- **Price:** Chromebooks and Android free with the device; Home Premium and One as above.
- **What users love:** Cheap hardware, simple secure laptops (Chromebooks), Android's openness compared with iOS, Google search/Photos/Maps.
- **What users complain about:** Sideloading restrictions (see Android blog thread above); AOSP source drops halved; ChromeOS/Flex uncertainty in the merge ([Computerworld](https://www.computerworld.com/article/4023608/android-chromeos-merger.html)); privacy and product-killing history (general reputation, no single source).
- **Latest release and date:** Android 17 is in AOSP; newest source tag listed is `android-17.0.0_r2` ([AOSP build numbers](https://source.android.com/docs/setup/about/build-numbers), read 2026-12-07). The earlier "android17-release branch" wording was not on that page. ChromeOS version number not checked, UNVERIFIED.

## 4. Amazon: Alexa+, Echo, Ring, eero, Fire TV

- **What it is:** The smart-home speaker, doorbell/camera and Wi-Fi company. Alexa+ is the new LLM-powered Alexa; Ring is cameras; eero is mesh Wi-Fi.
- **Who makes it and how they earn:** Amazon. Devices are sold near cost to drive Prime, shopping and ads; Ring adds subscriptions. Alexa+ is free with Prime, $19.99/month without ([About Amazon](https://www.aboutamazon.com/md/news/devices/alexa-plus-available-free-prime-members-us), [TechCrunch](https://techcrunch.com/2026/02/04/alexa-amazons-ai-assistant-is-now-available-to-everyone-in-the-u-s/), 2026-02-04); a free text-chat tier exists. A report says Fire TV owners get Alexa+ free without Prime from Aug 2026 (single source, UNVERIFIED).
- **Base OS and build:** Echo/Fire OS is Android-based (Fire OS) or an Amazon Linux build; closed signed firmware, over-the-air only; user cannot roll back (details UNVERIFIED; not documented publicly in sources found). eero runs closed firmware.
- **Hardware:** Amazon sells all of it: Echo, Echo Show, Fire TV, Ring, eero. No generic PC story; devices are discontinued on Amazon's schedule.
- **Apps and extensibility:** Alexa Skills (third-party voice apps), Alexa Smart Home API, Matter support; no on-device plugin sandbox the owner controls. Developer experience is cloud-API based.
- **AI (shipped vs announced):** Alexa+ shipped to all US customers in 2026-02, after a year-long roll-out. Cloud only. An opinion piece argues local voice processing was disabled on Echo devices (UNVERIFIED; no Amazon statement found: [Digital Trends](https://www.digitaltrends.com/home/amazons-alexa-assistant-needs-more-restraints-and-it-must-set-an-example/)). Models are closed (Amazon Nova and partners, UNVERIFIED which today).
- **Offline and sovereignty:** Essentially none: an Amazon account is required; the speaker does little without internet; Ring footage lives in Amazon's cloud. Keys are Amazon's.
- **Security and privacy:** Convenience-first. In 2026 Ring's "Search Party" lost-pet feature and "Familiar Faces" face recognition drew criticism from the ACLU and EFF, and a planned Flock integration was cancelled after backlash ([Android Authority](https://www.androidauthority.com/ring-flock-partnership-canceled-3640666/), [ACLU](https://www.aclu.org/news/privacy-technology/doorbell-camera-video-search), [Axios](https://axios.com/2026/02/17/doorbell-cams-and-surveillance-tech-face-growing-public-backlash)). Sources conflict on whether Familiar Faces processing is on-device or cloud; Amazon says cloud.
- **Customization and community:** Large user base, but no way to change the OS; community mostly in Home Assistant forums working around Alexa.
- **Licence:** Proprietary; Fire OS includes AOSP parts (Apache-2.0).
- **Price:** Alexa+ as above; Ring subscription prices not checked, UNVERIFIED; eero plans UNVERIFIED.
- **What users love:** Cheap, easy voice control, big device ecosystem, Echo Show screens ([Consumer Reports](https://www.consumerreports.org/electronics/digital-assistants/amazon-alexa-plus-ai-assistant-review-a1667486499/), paywalled).
- **What users complain about:** Alexa+ bugs: slow responses, alarms and controls failing ([9to5Mac](https://9to5mac.com/2026/03/09/if-alexa-is-this-bad-maybe-we-shouldnt-be-too-impatient-for-new-siri/), [TechRadar](https://www.techradar.com/ai-platforms-assistants/were-definitely-beta-testing-this-technology-is-alexa-really-bad-or-are-our-expectations-for-free-services-too-high)); Ring privacy.
- **Latest release and date:** Alexa+ US general availability 2026-02-04. eero coverage: my search returned nothing on eero, so eero facts are UNVERIFIED.

## 5. Samsung: One UI, Galaxy AI, SmartThings, Knox

- **What it is:** The biggest Android phone maker, plus TVs, appliances and the SmartThings hub that links them. One UI is the Android skin; Knox is its security layer.
- **Who makes it and how they earn:** Samsung Electronics. Hardware sales; Galaxy AI was free "until end of 2025" at launch and Samsung's later pricing is UNVERIFIED. SmartThings is free, used to sell Samsung appliances.
- **Base OS and build:** Android on a Linux kernel (One UI 8.5 on Android 16); Tizen on TVs/appliances. A/B updates on phones (Android standard); Samsung's own Knox boot checks; the bootloader is lockable and owner-unlocking is restricted by region (details not rechecked, UNVERIFIED).
- **Hardware:** Samsung-only for the full experience; SmartThings hubs and Matter devices from others work. Phone update promise: up to 7 years on recent flagships (not re-verified today, UNVERIFIED). ARM only.
- **Apps and extensibility:** Google Play plus Galaxy Store; SmartThings Edge drivers (Lua) run locally on hubs for Zigbee/Z-Wave/LAN, with Matter ([Samsung developer blog](https://developer.samsung.com/smartthings/blog/en/2021/10/29/smartthings-edge-provides-reliable-faster-smart-home-experiences)). Developer experience is moderate.
- **AI (shipped vs announced):** Shipped: Galaxy AI features, a rebuilt conversational Bixby in One UI 8.5 with Perplexity web search, and a "multi-agent" model letting users choose Gemini, Bixby or Perplexity ([Samsung Newsroom](https://news.samsung.com/us/samsung-introduces-the-new-bixby-in-one-ui-8-5/), [9to5Google](https://9to5google.com/2026/02/19/samsung-bixby-reboot/)). Beta started on S25 in six countries. Mostly cloud with some on-device; models are partner-owned and closed.
- **Offline and sovereignty:** Phone works offline; Samsung Account and Google account are expected; SmartThings app is cloud-based even though Edge routines can run locally.
- **Security and privacy:** Knox is a real hardware-backed security layer (Knox Vault details not fetched, UNVERIFIED); Knox Matrix talks about on-device data ([Samsung Newsroom DE](https://news.samsung.com/de/intuitiv-proaktiv-anpassungsfahig-wie-das-neue-samsung-ai-os-den-alltag-vereinfacht)). Keys are Samsung's.
- **Customization and community:** Good Lock modules and an active SmartThings forum; custom ROMs are possible but tied to bootloader policy (UNVERIFIED).
- **Licence:** Proprietary on top of Android (Apache-2.0 base and GPL kernel).
- **Price:** Hardware-bundled; SmartThings free.
- **What users love:** Hardware quality, wide device range, SmartThings reaching many brands.
- **What users complain about:** Cloud outages that break the app and some routines ([SmartThings community, Oct 2025](https://community.smartthings.com/t/is-smartthings-having-issues-20th-21st-oct-2025/306081), [Zigbee/Z-Wave thread](https://community.smartthings.com/t/all-z-wave-devices-just-stopped-working/307198)); platform transitions that broke older hubs; bloat.
- **Latest release and date:** One UI 8.5: shipped on the Galaxy S26 (Unpacked 2026-02-25) and rolled out to older Galaxy phones from 2026-05-06 ([Samsung Newsroom](https://news.samsung.com/global/samsungs-one-ui-8.5-official-rollout-starts-may-6), via search, read 2026-12-07). The Android 16 base for 8.5 was not confirmed today, UNVERIFIED.

---

## 6. Comparison table

| | Windows 11 | Apple | Google | Amazon | Samsung |
|---|---|---|---|---|---|
| Base | Closed NT, in-place updates | Darwin, sealed volume | Linux (Android / ChromeOS A/B) | Fire OS/Linux, closed | Android + Tizen |
| Updates / rollback | Monthly, weak rollback | Signed, Apple-timed | ChromeOS A/B with rollback; Android A/B | OTA only | Android A/B |
| Min hardware | 4 GB, TPM 2.0, Secure Boot | Apple silicon (macOS 27) | Certified Chromebook; Flex on old PCs | Amazon devices only | Samsung devices |
| Old machines | Cut off pre-TPM PCs | Intel cut off | Flex helps, merge unclear | n/a | up to ~7 years phones (UNVERIFIED) |
| App store | Store + win32 | App Store | Play (squeezed sideloading) | Skills | Play + Galaxy Store |
| AI today | Copilot cloud, Copilot+ NPU | On-device + PCC, Siri delayed | Gemini cloud, Nano on-device | Alexa+ cloud | Bixby + Perplexity + Gemini |
| Works offline | Yes, after setup | Mostly | Partly | Barely | Mostly |
| Account needed | Microsoft Account pushed | Apple Account | Google Account | Amazon Account | Samsung and Google |
| Owner holds keys | No | No | No | No | No |
| Licence | Proprietary | Proprietary | AOSP Apache-2.0 + closed parts | Proprietary | Proprietary |
| Price | In PC; M365 $10-13/mo | In device; iCloud $0.99-9.99 | Free + Home $10-20/mo, AI Pro $19.99 | Alexa+ free w/ Prime, else $19.99 | In device |
| Threat 0-5 | 3 | 4 | 4 | 3 | 2 |

---

## 7. Patterns worth taking

1. **Chromebook update promise in plain words.** Google promises 10 years of updates counted from the platform's release date (not from purchase), for Chromebooks released 2021 or later ([Google](https://blog.google/products-and-platforms/products/education/automatic-update-extension-chromebook/)). We should publish an "updates until" date per box and per supported old-PC model.
2. **Apple's Private Cloud Compute transparency.** Publish the software image, give researchers a lab and a bounty ([Apple](https://security.apple.com/blog/expanding-pcc)). Our plugin scan gate, signed releases and audit chain could be shown the same way: "verify us yourself".
3. **Apple's on-device model offered to every app for free** (Foundation Models framework). Our gateway could expose one local model to every plugin through the capability gateway with approval rules.
4. **Recall's fix path.** Opt-in, encrypted, unlocked by a biometric, and delete-able ([Pureinfotech](https://pureinfotech.com/microsoft-windows-11-ai-brakes-copilot-recall/)). Any OneMind "memory" feature should start with those four rules.
5. **SmartThings Edge: move automations from the cloud to the hub** ([Samsung](https://developer.samsung.com/smartthings/blog/en/2021/10/29/smartthings-edge-provides-reliable-faster-smart-home-experiences)). Same promise for us: automations run on the box even when the internet is down.
6. **Samsung's "pick your AI agent" model** (Gemini, Bixby, Perplexity side by side). A model manager where the owner chooses, which fits our Model Manager vision.
7. **Matter everywhere.** All five now speak it; supporting Matter is table stakes for devices ([Apple Matter page](https://developer.apple.com/homekit/matter/)).
8. **Bundle the family plan.** Google folds Home Premium into AI Pro, Microsoft folds Copilot into 365. Families expect one simple plan; our Market kits could be offered as one household bundle.
9. **ChromeOS Flex as the "old PC" doorway.** Their message is "turn your old laptop into something safe". Our image should say the same, with a tested list of old machines.

## 8. Where OneMind is already stronger (checked against the repo)

Checked against `docs/leap/STATUS.md` (generated 2026-11-21, states are declarations not audited) and the `cmd/` and `core/` folders. "Designed" means decided in `docs/DECISIONS.md`, not necessarily shipped.

| Strength | Evidence in repo | Against whom |
|---|---|---|
| Owner holds the keys; signed A/B image with health-gated rollback | OS image + RAUC + TUF-verified updater done (OS-UPDATER #15, image BM0/BM1 #10); key ceremony is decision D-010/D-031 (ceremony itself not yet run) | All five; beats Windows in-place updates |
| Apps pass a scan gate before install; AI gets agent identities and approvals | W2-GW #24 and W2-PIPE #25 merged, but STATUS.md says acceptance not met: 4 of 9 seed apps fail their own scan; gateway in `core/`; D-027/D-028 | All; Alexa/Copilot actions are not owner-approved the same way (their own models; UNVERIFIED in detail) |
| Backups with the owner's own three keys and an emergency kit | CORE-BACKUP-2 done (restic, #32) | Apple/Google cloud backups are account-bound |
| Full local operation, no account (DOWNGRADED: designed, not proven) | Design from D-001/D-007; E2E golden path in a VM passed 2026-11-12 (#54), but STATUS.md lists local accounts (UMB-ACCT-1 Kanidm offline first boot), offline update mirror (CORE-UPDATE-7) and offline map (UMB-PHOTO-7) as todo | Do not claim over Windows local-account setups until built |
| Open licence and open data export | D-001 Apache-2.0 open core; D-036 export standard (designed; not all built) | Everyone |
| Mesh/radio and TAK on one box | `cmd/onemind-meshd` and `internal/cot` code exist, but STATUS.md (2026-11-21) shows no mesh or TAK row as done, TAK is listed parked there, and TAK bridge #1260 still "needs real work" (founder note): treat as in progress, not shipped | None of the five even attempt this (our own judgement, not sourced) |
| Runs on almost any machine (Debian base) | D-007 | Windows 11 and macOS 27 hardware cut-offs |

Not claimed: offline map is in the repo's plan but listed as not fully built in the founder note; do not advertise as shipped.

## 9. Where they are ahead of us (honest)

- **Polish and device handoff.** Apple's phone, laptop, watch and speaker work together on day one. We have a phone app and desktop in progress; passkeys on the box screen, Spaces and the Map twin are still not built (founder status note).
- **Sheer app catalogue.** Windows, Android and iOS have millions of apps; our Market is small and we treat app gates as informational for now.
- **Hardware reach and support.** Certified devices, retail shelves, repair networks, 7-10 year update promises. We have no shipped box yet; the first signed release is pending.
- **AI quality.** Their cloud models (Gemini, Copilot, Alexa+) are far stronger than what runs on a home box. Apple already ships a free on-device model API. Our local AI is bounded by the box.
- **Cameras, voice and TV.** Ring, Echo, Nest and Samsung appliances are cheap and everywhere. We need Matter plus partner devices, not our own hardware.
- **Security staff.** Each has hundreds of security engineers and bounty programs; we have a small team and an unfinished release-signing ceremony.
- **Trust by default.** A parent will trust the logo on the box in the shop. We must earn it with the "verify us yourself" patterns above.

## 10. Threat ratings (0 = ignore, 5 = existential)

| Competitor | Rating | Reason in one line |
|---|---|---|
| Apple | 4 | Owns the most loyal family devices, sells privacy, and its offline on-device AI plus PCC claims overlap our pitch; it will win anyone who already owns an iPhone. |
| Google | 4 | Android, ChromeOS-Android merge, Gemini, Home and One reach every household; but data-driven business and sideloading limits give us a trust opening. |
| Microsoft | 3 | Owns the desktop and most old PCs we might target, but is spending trust on forced accounts and AI, and its hardware cut-offs create our "old PC" audience. |
| Amazon | 3 | Cheapest home entry (Echo, Ring, eero, Prime bundle); cloud-only and Ring privacy backlash make it the clearest "get out" story, but it is a product, not a platform for builders. |
| Samsung | 2 | Strong hardware but follows Google; SmartThings is cloud-leaning; relevant mainly as a device partner for Matter and as a choice among phones. |

## 11. What to watch next year (2027)

- **Android developer verification** going global (start 2026, global by 2027) and any change to the "install anyway" path; this decides whether GrapheneOS-type phones and our phone app sideloading remain viable ([Android Developers Blog](https://android-developers.googleblog.com/2026/03/android-developer-verification.html)).
- **ChromeOS-Android merge launch** and the fate of ChromeOS Flex; if Flex ends, that is a direct opening for us on old PCs.
- **Windows 26H2 (out since 2026-09-29) and Recall.** Whether Copilot returns to the shell and whether more account bypasses are removed; Windows 10 holdouts after ESU ended 2026-10-13.
- **Apple's new Siri and PCC research results.** If outside researchers confirm PCC claims, Apple's privacy lead widens; if Gemini-in-Google-Cloud becomes controversial, it narrows.
- **Alexa+ reliability and Ring regulation** (state biometric law, Congress letters) and whether Amazon charges for more features.
- **Matter 2.x and Thread** adoption as the shared device layer; we need to be a good Matter controller.
- **EU rules** (Digital Markets Act, Cyber Resilience Act) on update promises and open stores: both help an open signed-update vendor.
- **Prices:** Google Home Premium, Alexa+, Microsoft 365 and iCloud tiers; households may start to feel subscription fatigue.

## 12. Open items for the team (UNVERIFIED, worth a second pass)

Windows retail price; Chromebook/Flex current system requirements; Ring and eero subscription prices; Knox Vault specifics; Samsung update-support years; Apple macOS sealed-volume rollback details; exact App Store and Play app counts; GitHub star counts for the small open pieces (WSL, Terminal, PowerToys, Gemma). None of these changes the ratings above.

Fact-check 2026-12-07: 27 claims re-checked, 14 corrected.
