# 04 - A true path for XR: universal, open, offline-first

**Date:** 2026-12-07 · **Status:** research and plan only, nothing built · **For:** Zeus (founder) · **Ties to:** UX-9 "XR access" (`docs/REQUIREMENTS.md`), `docs/leap/ROADMAP.md` ("XR: decision entry first; open formats, WebXR, OpenXR"), the "Debian native first" rule (2026-12-06), the sovereign-ownership rule, D-027 (physical actions keep a person), D-035 (every OneMind app is complete inside the OneMind app), issues #773 #774 #813 #814 #815 #816 #825.

Evidence labels: **VERIFIED** = I read the primary page on 2026-12-07 (URL given). **SECONDARY** = news or forum, not the vendor. **UNVERIFIED** = could not check; test before relying on it.

---

## 1. The answer first

**Recommended architecture: "the box serves, any headset renders."**

1. **Baseline for every headset: WebXR served by your own box.** A web page from the box, opened in the headset's browser, shows the map/twin and live pins. No store, no account, no install, works on the home network with the internet off. This is the same React/three.js code the dashboard already has.
2. **Open data on the box:** 3D Tiles + glTF for the world and twin, live objects from the OneMind API/NATS (TAK positions arrive through the existing TAK bridge). Every viewer, web or engine, reads the same data.
3. **Native OpenXR clients only where WebXR is too weak** (heavy scenes, headset-only features). Build them in **Godot first (MIT, open)**; Unity and Unreal are optional extra clients, never the base. Omniverse is an optional streaming viewer for big simulation twins on a strong PC.
4. **Engines are authoring tools, not lock-in.** What they exchange with OneMind is only glTF, OpenUSD and 3D Tiles files, plus the OneMind API.
5. **Approvals never happen in a headset.** A headset or engine client shows a request; the owner approves on the phone (D-027, #774).

**What you can try on your Quest Pro in a day or two:** open the box's address in the Quest Browser, run the existing `/spatial/diagnostics` page (already merged), save the JSON result. That tells us, on your real headset, which WebXR features work. Details in Phase 0.

**Biggest risk (be honest):** WebXR needs HTTPS, and I found **no documented way to install a private certificate authority into the Quest Browser** (section 6). The fallback that works is "accept the warning once for this site" or a real domain certificate. Phase 0 tests this first.

**Meta support clock:** Meta will end feature updates for the Quest Pro with Horizon OS v213 (by March 2027) and security patches at end of 2027 (VERIFIED, section 4). So the Quest Pro is a good test headset now, not a long-term target. This is why the baseline is a standard (WebXR), not a Meta SDK.

---

## 2. Words you need (one line each)

| Term | Plain meaning |
|---|---|
| XR | Umbrella word: VR (fully virtual), AR (virtual things over the real world), MR (mixed, the two blended). |
| WebXR | The W3C standard that lets a web page show VR/AR in a headset browser. No app install. |
| OpenXR | The Khronos standard that lets one native app talk to many headsets. The "USB plug" between apps and headsets. |
| OpenXR runtime | The headset-side software that implements OpenXR (Meta's, SteamVR, Android XR's, Monado on Linux). |
| Monado | Open-source OpenXR runtime for Linux (like a free, open "driver" layer). |
| Passthrough | Headset cameras show the real room inside the goggles. Needed for AR on a headset. |
| Hit test | Browser asks "where does this ray hit a real surface?" Used to place a virtual map on a real table. |
| Anchor | A fixed spot in the real room that the headset remembers, so a virtual object stays put. |
| glTF | Open "JPEG of 3D": one compact file for a 3D model (Khronos standard). |
| OpenUSD | Open scene format from Pixar for whole 3D scenes with layers; used by Omniverse and Apple. |
| 3D Tiles | OGC open standard for streaming huge 3D worlds (buildings, terrain, scans) in small chunks. Created by Cesium. |
| Cesium ion | Cesium's paid cloud service that hosts and converts 3D data. We never require it. |
| Secure context / HTTPS | Browsers only enable WebXR on pages served over HTTPS (or from `localhost`). |
| Sideloading | Installing an app file on a headset yourself instead of from the store (Quest: needs developer mode). |
| Streaming (WiVRn, ALVR) | A strong PC renders the VR scene and sends video to a standalone headset. |

---

## 3. What we already have and decided (build on it, do not reopen)

### 3.1 In the repo (from `docs/`, `research-output/`, and the founder's XR folder)

| Item | State | Source in repo |
|---|---|---|
| Requirement UX-9 "XR access: WebXR and Android XR, reach home box from glasses or headsets" | Active | `docs/REQUIREMENTS.md` |
| REC-W11-14 "XR web-first": dashboard works as a 2D panel in any headset browser; WebXR "spatial ops" in year 2; native apps year 3+ for teleop only, behind gateway approvals | Recommendation | `research-output/12-dashboard-clients-xr.md` section 13 |
| ROADMAP: "XR (decision entry first; open formats, WebXR, OpenXR)" | Founder line, no D-number yet | `docs/leap/ROADMAP.md` line 37 |
| Spatial engine: three.js + React Three Fiber, lazy `/spatial` route | Merged (#814) | `dashboard/src/screens/spatial/` |
| Readiness probe and `/spatial/diagnostics` page: VR test, AR test, frame rates at 100/500/2000 markers, Save JSON | Merged (#772) | `docs/learning/xr-device-test.md` |
| WebXR emulator tests in CI (IWER, Quest Pro and Quest 3 profiles) | Merged (#813) | `.github/workflows/xr-emulator.yml`, `tests/e2e/spatial/` |
| Planned: table-top twin #773, AR placement #815, controllers/hands #816, ops room #817, camera panels #818, approvals on phone #774, Quest setup doc #823, native Quest app #825 (stretch) | Open issues, label wave:xr | founder XR folder, issues |
| Rule in the issues: `/spatial` is read-only; a headset never approves | Rule | #773, #774, #825 |
| Map: MapLibre for 2D; **CesiumJS recommended for outdoor 3D, three.js for indoor/XR** | Recommendation waiting on Zeus; source check #1235 | `docs/learning/founder/15-one-app-own-vs-borrow-and-3d-maps.md` |
| Map twin, scenes, base map, placing the box: "not built" | Gap | `docs/map/clients-and-map.md`, ROADMAP |
| Whole-world offline vector tiles (OpenMapTiles, z0-14) on the primary drive | Exists on founder storage | memory note, `WEBXR-ESTIMATE.md` |
| "Reach from anywhere": LAN, then own Headscale, then domain, then relay; no Tailscale (D-044) | Decided | `docs/DECISIONS.md` |
| TAK bridge #1260 (CoT into NATS) feeds the live asset stream | Needs real work | ROADMAP |
| D-035: every OneMind app complete inside the OneMind app on every platform, "the headset later" | Decided | `docs/DECISIONS.md` |
| D-027: physical actions keep a person or certified safety control; D-045/D-046: password-bootstrap approvals | Decided | `docs/DECISIONS.md` |

### 3.2 Founder's XR working notes (Dec 3)

- Headset identified as a **Meta Quest Pro** (high confidence). Meta's timeline captured; spec list marked UNVERIFIED there.
- `PLATFORM-PATH.md` (draft) proposes: open formats on the box; WebXR for reach; **Unity + OpenXR as "native engine of record"**; Unreal/Omniverse second; Cesium ion optional; maybe retire #825 (Expo-on-Quest).
- `WEBXR-ESTIMATE.md`: about 8-12 PRs, 1.5-3 weeks of agent work, 1-2 hours of Zeus's headset time; names HTTPS trust as the biggest risk.

### 3.3 Conflicts and tensions to flag (not overriding anything)

| # | Where | Conflict | My proposal (founder decides) |
|---|---|---|---|
| C1 | `PLATFORM-PATH.md` says **Unity is the engine of record** | Conflicts with "open licence, swappable parts" and "Debian native first": Unity is closed source, with a vendor-controlled licence and a history of a retroactive fee proposal (cancelled). | Make **Godot (MIT)** the engine of record for native OpenXR clients; Unity stays an optional second client. Needs Zeus's call. |
| C2 | Doc 12 says "Android XR first" for the year-2 WebXR view; founder XR notes say "Quest Pro first" | Different first test device. | Same WebXR code serves both. Quest Pro is the device he owns, so it goes first; Android XR hardware is a later test. |
| C3 | Doc 12 lists immersive features as "year 2"; ROADMAP now lists XR as a live item needing a decision entry; founder asked for "a true path" | Timing drift. | Treat this file as the proposed decision entry; Phase 0 costs almost nothing. |
| C4 | #825 "native Quest app via Expo" vs PLATFORM-PATH "Unity replaces #825" vs D-035 "complete inside the OneMind app" | Three directions for the native headset app. | Keep #825 parked. The Quest Pro leaves feature support in March 2027; do not invest in a Quest-only app. Decide the native path (Godot) in Phase 3. |
| C5 | Founder note 15: Cesium recommended for outdoor 3D, three.js for XR/indoor; source check #1235 still open | The "TAK connects to Cesium" claim is unverified; Cesium's offline setup is unmeasured. | Phase 1 uses **three.js + 3D Tiles loader** in XR; CesiumJS stays the desktop/outdoor option. Close #1235 first. |
| C6 | `README.md` XR notes say Quest Pro "needs trusted HTTPS" | Matches what I found: no documented private-CA install on Quest Browser. | Phase 0 settles it on the real unit. |
| C7 | Founder asked about "Unity Spark" | No such product found (section 5.3). | Ask Zeus what he saw (open question Q1). |

---

## 4. The standards and platforms (researched 2026-12-07)

### 4.1 WebXR Device API (the browser standard)

| Fact | Detail | Source |
|---|---|---|
| Status | W3C **Candidate Recommendation Draft, 4 December 2026** (previous 9 November 2026). Stable core, still moving. | https://www.w3.org/TR/webxr/ (VERIFIED) |
| Core API | `navigator.xr.isSessionSupported()`, `requestSession()`, per-frame poses, render to headset. VR sessions must start from a user click. Interfaces are marked secure-context only. | https://immersive-web.github.io/webxr/explainer.html (VERIFIED) |
| AR module | Defines `immersive-ar` (passthrough AR). | https://www.w3.org/TR/webxr-ar-module-1/ (named in the main spec, VERIFIED) |
| Layers module | New render-layer semantics (better quality video/UI panels). | https://www.w3.org/TR/webxr/ (VERIFIED, named) |
| Other modules | Hit test, anchors, hand input, depth sensing, lighting estimation, gamepads: each is its own spec under the Immersive Web group (links in section 4.2). Maturity differs per module. | https://immersiveweb.dev/ and Android doc below |
| Permissions policy | Tracking is gated by the `xr-spatial-tracking` permissions policy. | https://www.w3.org/TR/webxr/ (VERIFIED) |

**Plain meaning:** the core is stable enough to build on; extras (anchors, depth, mesh) are per-browser, so we must detect features at run time and degrade gracefully.

### 4.2 Browser support (what each headset browser does)

| Browser | immersive-vr | immersive-ar (passthrough) | Hands | Hit test / anchors / depth | Source |
|---|---|---|---|---|---|
| **Meta Quest Browser (Horizon Browser) on Quest Pro** | Yes (expected; test page will confirm) | **Yes**: Meta documents passthrough AR for Quest 2 and Quest Pro, colour on Quest Pro | Yes: Meta says hand input is officially supported in WebXR (older page, dated) | Plane detection and anchors documented (persistent anchors: 8 per site; not kept in private mode). **Hit test** via plane polygons; Meta's newer hit-test-on-Depth-API work is **Quest 3/3S only** (Oct 2025). Depth: not documented for Quest Pro. | https://developers.meta.com/horizon/documentation/web/webxr-mixed-reality/ (VERIFIED); https://uploadvr.com/quest-browser-depth-api-webxr-hit-testing-instant-placement (VERIFIED, Quest 3/3S only); hands: https://developers.meta.com/vr/documentation/web/webxr-hands/ (SECONDARY via search snippet) |
| **Chrome on Android XR** | Yes | **Yes** | Hand input is the **default** input | Device API, AR, gamepads, hit test, hand input, anchors, depth sensing (stereo), light estimation; permissions asked per domain | https://developer.android.com/develop/xr/web (VERIFIED) |
| **Safari on visionOS** | Yes (immersive-vr, with hands after consent) | **No**: `immersive-ar` reported unsupported, even on visionOS 26 | Pinch-based "natural input"; joints with consent | Not covered | https://webkit.org/blog/15162/introducing-natural-input-for-webxr-in-apple-vision-pro/ ; https://developer.apple.com/forums/thread/743655 (forum, SECONDARY) |
| Desktop Chrome/Edge with a PC headset | Yes via OpenXR runtime | Hardware dependent | Hardware dependent | Varies | UNVERIFIED in this pass |
| Phone Chrome (Android) | n/a | AR via ARCore | n/a | Hit test, anchors, depth | UNVERIFIED in detail |

**Honest limits:** (1) Quest Pro depth/mesh features are not documented; do not plan on occlusion. (2) visionOS gives VR only through the browser, so a "map on your table" view there needs a native app or must be done as a VR room. (3) Every browser prompts for permissions; plan for "denied". (4) Meta's browser stops getting features after v213 (March 2027), so we pin our expectations to today's feature list for that headset.

### 4.3 OpenXR (the native standard) and runtimes

| Fact | Detail | Source |
|---|---|---|
| What | Khronos royalty-free standard for native XR apps and runtimes. 1.1 released 15 April 2024 (core update that folded in common extensions). | https://www.khronos.org/openxr/ ; https://registry.khronos.org/OpenXR/ (SECONDARY via search for the date) |
| Latest spec | Wikipedia lists 1.1.63 (1 Sep 2026): UNVERIFIED against Khronos. Debian trixie ships loader 1.1.47. | https://en.wikipedia.org/wiki/OpenXR |
| Conformant vendors (1.1 launch list) | Meta, Valve, Qualcomm, HTC, Sony, Microsoft, Varjo, Magic Leap, XREAL, ByteDance/Pico and others | https://www.auganix.org/?p=15584 (SECONDARY) |
| Runtimes | Meta (Quest), Valve SteamVR (PC), Google (Android XR), Pico, Microsoft WMR, **Monado (open source, Linux/Android)** | Monado: https://monado.freedesktop.org/ (VERIFIED) |
| Extensions | Vendor extensions (hand tracking, passthrough, anchors, scene mesh, eye tracking) differ by headset; a conformant app must check at run time | Khronos registry |

**Monado on Linux:** an "officially OpenXR conformant" open-source runtime with drivers for many PC headsets (Vive, Index, Rift S, WMR, XREAL Air). It does not drive a Quest Pro directly; for a Quest, use streaming (4.5). Monado can also run apps without a headset for testing. I could not confirm the exact "simulated/qwerty" driver names on the pages I read (UNVERIFIED; check Monado docs when building the CI job).

### 4.4 Debian 13 (trixie) packaging of the XR stack (checked on packages.debian.org, 2026-12-07)

| Package | In trixie? | Version | Use for OneMind |
|---|---|---|---|
| `libopenxr-loader1` | Yes | 1.1.47~ds-2 | Runtime loader for OpenXR apps |
| `libopenxr-dev` | Yes | 1.1.47~ds-2 | Headers to build OpenXR clients |
| `libopenxr-utils` | Yes | 1.1.47~ds-2 | `hello_xr`, `runtime_list` test tools |
| `openxr-layer-apidump`, `openxr-layer-corevalidation` | Yes | 1.1.47~ds-2 | Debug layers for CI |
| `libopenxr1-monado`, `monado-service`, `monado-cli`, `monado-gui` | Yes | 25.0.0+dfsg-2 | Open OpenXR runtime on the box (desktop headsets, simulated testing) |
| `xr-hardware` | Yes | 1.1.1-1 | udev rules so a normal user can open XR USB devices |
| `wivrn` | **Not in trixie** | n/a | Streaming server: use the project's Flatpak or build from source |
| `alvr` | **Not in trixie** | n/a | Same: not packaged |
| `godot3` (3.6) | Yes, but old | 3.6+ds-2 | Godot **4.x** (OpenXR-capable) is **not in trixie**: only Godot 3.6 is |
| three.js | **Not in trixie** (no package found) | n/a | Shipped as an npm dependency inside our own dashboard build, like the rest of the web code |

**Debian-native-first reading:** the OpenXR loader, headers, validation layers, Monado and xr-hardware are native, so use them for any Linux-side OpenXR work. Streaming servers (WiVRn, ALVR) and Godot 4 are not in trixie, so our reason to build or bundle them is: "Debian has no native package". Say that in the PR, per the rule.

### 4.5 Streaming a Linux box to a Quest: WiVRn and ALVR

| | WiVRn | ALVR |
|---|---|---|
| What | Fully free "PCVR streamer" from a Linux PC to a standalone headset, using OpenXR via Monado-based server | Streams SteamVR content over Wi-Fi |
| Licence | GPL-3.0 | MIT |
| Quest Pro | Listed as supported | Listed as supported (Quest 1/2/3/3S/Pro, plus Pico, Vive Focus, Apple Vision Pro) |
| Linux | Native focus; needs Avahi; ports 5353/UDP and 9757 | Linux supported; needs SteamVR |
| Headset app | Meta Store or APK | Meta Store or APK |
| Source | https://github.com/WiVRn/WiVRn (VERIFIED) | https://github.com/alvr-org/ALVR (VERIFIED) |

**When to use it:** only for **heavy** scenes (a photoreal twin) that a Quest Pro cannot render itself. It needs a strong GPU on the box (the Dell all-in-one hub may not have one; UNVERIFIED), and it puts a Meta-Store or sideloaded helper app on the headset. It is a Phase 4 option, not the baseline.

### 4.6 Meta Quest Pro: status and policies

| Topic | Fact | Source |
|---|---|---|
| Hardware | Snapdragon XR2+ Gen 1, 12 GB RAM, colour passthrough, eye and face tracking, Touch Pro controllers (Wikipedia/secondary) | founder notes `HEADSET.md`; UNVERIFIED on Meta pages |
| Sales | Discontinued in 2024 | https://www.roadtovr.com/meta-quest-2-pro-end-of-life-update/ (VERIFIED) |
| OS | **Feature development ends with Horizon OS v213**, reaching all Quest Pro headsets by **March 2027**; v213 is also the last SDK version | same (VERIFIED, article dated 2026-11-03); also https://9to5google.com/2026/11/02/the-meta-quest-2-and-quest-pro-are-receiving-their-last-os-updates-soon-heres-what-you-need-to-know/ |
| Security | Security patches and critical fixes continue **through end of 2027** | same (VERIFIED) |
| Store | **New apps that support Quest Pro are not accepted after December 2027** | same (VERIFIED) |
| After that | Headset keeps working; installed apps keep running if they need no post-v213 features | same (VERIFIED) |
| Developer mode / sideloading | Needs a **verified Meta account, membership in a Meta developer team (organisation), age 18+**, then a toggle in the phone app, USB-C, `adb` "always allow" | https://developers.meta.com/horizon/documentation/native/android/mobile-device-setup/ (VERIFIED) |
| Account at first setup | The headset needs a Meta account for first setup: UNVERIFIED whether an account-free setup is possible | open question |

**Sovereignty reading:** WebXR in the stock browser needs no developer mode and no Meta developer account, but the headset itself still needs a Meta account to be set up (UNVERIFIED how strict). That is a Meta-side fact about the device we cannot change; our own software never needs it.

### 4.7 Android XR (Google)

| Fact | Detail | Source |
|---|---|---|
| Device types | XR headsets, wired XR glasses, audio glasses, display glasses | https://developer.android.com/develop/xr/devices (VERIFIED) |
| Tool choices Google lists | Jetpack XR SDK (Android-only API), **Unity, Godot (4.5+ with the OpenXR Vendors plugin), Unreal, OpenXR, WebXR** | https://developer.android.com/develop/xr (VERIFIED); https://developer.android.com/develop/xr/godot (VERIFIED via search) |
| WebXR in Chrome | Device API, AR, gamepads, hit test, hand input (default), anchors, depth, light estimation | https://developer.android.com/develop/xr/web (VERIFIED) |
| Hardware | Samsung Galaxy XR, first headset, launched Oct 2025 at about $1,799 | doc 12 C-W11-046 (SECONDARY) |
| Distribution | Google Play for native apps; WebXR sites need no store | UNVERIFIED in detail |

**Reading:** Android XR accepts exactly the open routes we want (WebXR, OpenXR, Godot). Jetpack XR would lock us to Android, so use it only if a feature needs it.

### 4.8 Apple visionOS

WebXR in Safari: VR only; `immersive-ar` not supported (4.2). Native apps need Apple's SDKs (Swift, RealityKit), an Apple developer account and a Mac: that conflicts with "no outside account", so visionOS is supported through the **web baseline (VR room view) only** until Zeus says otherwise. OpenUSD is the format Apple's native stack uses, which makes OpenUSD export a useful bridge later.

### 4.9 Engines and tools

| Tool | Facts | Source |
|---|---|---|
| **Unity** | Runtime Fee cancelled (Editor terms now grant a royalty-free right to distribute the runtime for Unity 6 or earlier). Personal plan free below **$200,000** in the last 12 months; Pro from about $2,310/yr; Pro/Enterprise price +5% from 12 Jan 2026. Closed source. XR via the OpenXR plugin and XR Interaction Toolkit (Unity docs not re-read: UNVERIFIED). Supports Android XR. | https://unity.com/products/pricing-updates ; https://unity.com/legal/editor-terms-of-service/software (SECONDARY via search) |
| **Unreal Engine** | Free to use; **royalty** on gross revenue above a threshold for commercial products, per the EULA royalty addendum; the 5% figure was not confirmed. OpenXR built in; source available under Epic's licence (not an open-source licence). | https://www.unrealengine.com/en-US/eula (VERIFIED existence; rate UNVERIFIED) |
| **Godot** | **MIT**, fully open source. 4.x has an OpenXR layer; OpenXR Vendors plugin adds Quest and Android XR; passthrough through the plugin; WebXR via plugin notes (full WebXR export workflow UNVERIFIED). Only Godot 3.6 is in Debian trixie. | https://godotengine.org/article/announcing-android-xr-support/ ; https://developer.android.com/develop/xr/godot (VERIFIED via search) |
| **NVIDIA Omniverse** | OpenUSD-based platform. XR path: Kit XR app streamed with CloudXR 6; **browser client CloudXR.js over WebXR/WebRTC** for Quest 2/3/3S and Pico 4 Ultra (Quest Pro not named). Needs an **NVIDIA RTX GPU** (RTX 6000 Ada class named) and Windows or Ubuntu 22.04/24.04 with recent drivers. NVIDIA reportedly made Omniverse free for production use in July 2026 (secondary, verify terms). Closed, NVIDIA-controlled. | https://docs.omniverse.nvidia.com/xr/omniverse-spatial-docs/latest/prerequisites.html ; https://docs.omniverse.nvidia.com/xr/omniverse-spatial-docs/latest/clients/meta/01-overview.html (VERIFIED via search); licence: https://www.uctoday.com/?p=747076 (SECONDARY) |
| **CesiumJS** | Apache-2.0. Works with your own 3D Tiles and no ion token (set empty token; turn off the default imagery, which otherwise comes from ion). Cesium ion Self-Hosted is a paid product; free offline use does not need it. | https://cesium.com/cesiumjs ; https://raw.githubusercontent.com/CesiumGS/cesium/HEAD/Documentation/OfflineGuide/README.md (VERIFIED via search) |
| **Cesium Native** | Apache-2.0 C++ library; base of Cesium for Unreal, **Unity**, **Omniverse** and O3DE. | https://github.com/CesiumGS/cesium-native (VERIFIED via search) |
| **Cesium for Unity** | Apache-2.0, free commercial use; ion is "optional", any content source can be used. Offline behaviour not documented on the page (UNVERIFIED). | https://github.com/CesiumGS/cesium-unity (VERIFIED) |
| **Cesium for Unreal / Omniverse** | Same Cesium Native base; licence per repo not re-read here (UNVERIFIED, expected Apache-2.0). | https://github.com/CesiumGS |
| **3D Tiles** | **OGC Community Standard**, version 1.1 (doc 22-025r4); described as vendor-neutral. | https://www.ogc.org/standards/3dtiles/ (VERIFIED) |
| **three.js** | MIT. WebXR built in (the engine already used in our dashboard). | https://github.com/mrdoob/three.js (VERIFIED) |
| **Babylon.js** | Apache-2.0. WebXR support, a full engine with a node editor. | https://github.com/BabylonJS/Babylon.js (VERIFIED licence; WebXR per Android XR doc recommending it) |
| **A-Frame** | MIT. HTML-style tags on top of three.js; 1.8.0 referenced. Fast prototypes. | https://github.com/aframevr/aframe (VERIFIED) |
| **@react-three/xr** | React bindings for three.js XR: hands, controllers, hit test, anchors, layers, DOM overlay. Licence not shown on the page I read (UNVERIFIED; likely MIT). Fits our React + R3F spatial code. | https://github.com/pmndrs/xr (VERIFIED, partial) |
| **OpenUSD** | Pixar-created; **Alliance for OpenUSD** (founding: Pixar, Adobe, Apple, Autodesk, NVIDIA; members include Epic, Meta, Microsoft, Unity). Licence not stated on the page (UNVERIFIED; historically a modified Apache-2.0). | https://aousd.org/ (VERIFIED) |
| **glTF 2.0** | Khronos open standard; used by Android XR, WebXR samples, three.js. | https://www.khronos.org/gltf/ (not re-read; the Android XR and WebXR sample pages confirm use) |
| **IWER / Immersive Web Emulator** | MIT. Injects a fake WebXR device into a desktop browser: device API, hands, AR, hit test, plane and mesh detection, anchors; Layers via polyfill. | https://github.com/meta-quest/immersive-web-emulator (VERIFIED) |

### 4.10 "Unity Spark": what exists (answering your question)

- **No product called "Unity Spark" turned up** in my search (2026-12-07). Closest matches:
  - **Meta Spark (Spark AR)**: Meta's tool for Instagram/Facebook face and world effects. **Shut down 14 January 2025** for third parties. Meta pointed creators to Snap's **Lens Studio**. Source: https://spark.meta.com/blog/meta-spark-announcement/ (VERIFIED via search); https://techcrunch.com/2024/08/27/creators-are-angered-by-metas-spark-ar-shutdown-saying-theyll-be-out-of-work-with-little-notice (SECONDARY).
  - **Snap Lens Studio**: free AR creation tool for Snapchat/Spectacles; closed, account-bound. Not a fit for offline-first.
  - Unity has its own AR/XR tooling (AR Foundation, XR Interaction Toolkit). Not re-read here.
- Verdict: **unclear what he meant**; none of the Spark-named tools is useful for a sovereign, offline system. See open question Q1.

---

## 5. The architecture options compared

### 5.1 The four options

| Option | In plain words |
|---|---|
| **A. WebXR-only** | The box serves web pages; any headset browser renders them. Nothing native. |
| **B. WebXR baseline + OpenXR native layer (Godot) + open formats** (my pick) | A, plus a small native app in Godot for heavy scenes and headset-only features. Engines used only through glTF/OpenUSD/3D Tiles. |
| **C. Unity-first** | One Unity project with OpenXR and Cesium for Unity, shipped as the main app; WebXR secondary (the current draft in `PLATFORM-PATH.md`). |
| **D. Streaming-first** | Box (or a strong PC) renders everything; headsets only display video (WiVRn/ALVR, or Omniverse CloudXR). |

### 5.2 Scoring against your criteria (5 = best)

| Criterion | A. WebXR only | B. WebXR + Godot/OpenXR + open formats | C. Unity-first | D. Streaming-first |
|---|---|---|---|---|
| Works offline from the box | **5** (page from the box) | **5** | 4 (needs APK distribution; fine once installed) | 3 (needs a strong GPU always on, or Omniverse licence/hardware) |
| Open licence, no outside account | **5** | **5** (Godot MIT) | 2 (closed editor, vendor licence; store/sideload needs Meta developer account) | 3 (WiVRn GPL/ALVR MIT fine; Omniverse closed; needs headset helper app) |
| One codebase, many headsets | 4 (visionOS VR-only; features vary) | **5** (web + OpenXR cover Quest, Android XR, PC) | 4 (OpenXR plugin; per-platform work) | 3 (client apps differ per headset) |
| Quest Pro today | 4 (VR and passthrough AR documented; hit test/depth weak) | 4 | 4 | 4 (Quest Pro listed by WiVRn/ALVR; not named by CloudXR.js) |
| Performance | 2-3 (browser ceiling, mobile-class GPU) | 4 (native for heavy scenes) | **5** (best tooling) | **5** (desktop GPU) |
| Effort | **5** (code mostly exists) | 3 (two clients) | 2 (new C# stack, new SDK, new CI) | 2 (GPU server, latency tuning) |
| Reuse of React/MapLibre/three.js | **5** | 4 (web part reused; native part new) | 1 | 2 |
| Human-approval rule easy to enforce | **5** (read-only page) | 5 | 4 | 4 |
| **Total (of 40)** | **33** | **35** | **26** | **26** |

**Why B wins:** it keeps A's strengths (offline, no account, existing code), and adds a native route only when evidence says WebXR is too slow. Godot over Unity keeps the licence open and fits the Debian-native/swappable rules; if Zeus wants Unity's asset ecosystem later, the open formats mean nothing is lost.

**Where A alone is enough:** a map/twin with hundreds of markers (the test page measures 100/500/2000) and a few glTF models. Phase 1 proves this on the real Quest Pro before any native work.

### 5.3 What this means for each engine on his list

- **Unity, Unreal, Omniverse, Cesium:** welcome as *authoring and optional client* tools. Their output enters OneMind as **glTF, OpenUSD or 3D Tiles files** (and their runtime reads our tiles). No OneMind feature may require them.
- **Cesium:** use CesiumJS on desktop for globe/terrain; in XR use three.js plus a 3D Tiles loader (to be chosen in Phase 1: UNVERIFIED which maintained open loader to use), because a Cesium globe in a headset browser is heavy. Cesium ion is never required.

---

## 6. Honest limits (read before promising anything)

| Limit | What is true | What we do |
|---|---|---|
| **HTTPS** | WebXR interfaces are secure-context only (VERIFIED). Quest Browser needs HTTPS for the box page. I found **no official way to add a private CA to Quest Browser** (a forum thread asks and gets no clear answer; a Reddit-style claim of CA install under developer mode is unconfirmed). Developers report the Quest 3 browser still lets you "proceed" past a self-signed warning, after which WebXR ran (SECONDARY, https://discourse.nodered.org/t/setup-of-https-ssl-local-webxr-quest-development/96224). NVIDIA's own docs say HTTPS with a self-signed cert needs browser trust configured. | Phase 0 test, in order: (1) box's own CA + accept-warning on the real headset; (2) a **real domain certificate** for a name that resolves to the box on the LAN (Let's Encrypt via DNS challenge needs internet once every ~60-90 days, a small sovereignty cost: UNVERIFIED how to do offline); (3) `adb reverse` with `localhost` (a secure context) when developer mode is on. Record which works. |
| **Performance** | Mobile-class chip, browser overhead; budget around 500 markers (issue #773 target); heavy 3D Tiles scenes will not hold frame rate. | Level-of-detail, low-poly extrusions, measured by the diagnostics page. Streaming/native only on evidence. |
| **Passthrough AR** | Quest Pro: yes, colour (VERIFIED). Android XR: yes. visionOS Safari: no. | Immersive-VR room fallback; "table" view as a flat panel. |
| **Hit test and anchors on Quest Pro** | Plane detection and anchors documented; Meta's depth-based hit test is Quest 3/3S. Persistent anchors: 8 per site. | Use plane-detection fallback; keep anchors optional. |
| **Hands** | Quest Browser supports hand input (older docs); Android XR default; visionOS pinch only. | Controllers first on Quest Pro; hands where present. |
| **Eye tracking** | Not a WebXR standard module on these browsers as far as I verified (Android XR gates "face, eye and hand data" behind permissions). | Do not depend on it. UNVERIFIED for Quest Pro browser. |
| **Quest Pro lifespan** | Last features March 2027; security through 2027. | WebXR baseline survives headset swaps; Quest Pro is only the first test unit. |
| **Meta and Google store accounts** | Native distribution needs them; WebXR does not. | Distribute native APKs by direct download from the box (sideload) where the owner enables it. |

---

## 7. The phased path

All phases follow the same rules: **read-only unless a human approves on the phone**, **real data only** (honest empty states, no demo pins), and **every phase has a test that needs no headset**.

### Phase 0: "See your own box in the Quest Pro" (1-2 days, mostly Zeus's hands)

| Item | Detail |
|---|---|
| Goal | Prove the baseline on the real headset and learn what the Quest Pro browser really supports. |
| User-visible result | Zeus opens his box address in the Quest Browser, signs in, sees the dashboard as a floating window, and starts the VR and AR tests. A JSON file says what worked. |
| Parts reused | Dashboard (responsive), `/spatial` route, readiness probe, `/spatial/diagnostics`, `docs/learning/xr-device-test.md`, box HTTPS work. |
| New parts | Docs only: #823 "Quest setup" (certificate steps; "install as app"), and a one-page result form. Optionally one read-only page `/spatial/pins` that draws the existing live device assets (from the live asset stream #606) as markers on a flat map plane, **only if data exists**; otherwise it says "No devices yet." |
| Zeus does | Charge headset; open the address; run VR test, AR test; Save JSON; note OS version in Settings, System, About; try passkey sign-in or password. Send the JSON. |
| Risks | HTTPS trust (section 6); Quest Browser feature list differs from docs; Meta account needed for the headset itself. |
| Test without a headset | Existing IWER emulator tests (`tests/e2e/spatial/`); add an HTTPS-served CI run (box's own CA) so the page is proven secure-context before Zeus tries. |
| Rules | Read-only; the page has no approve or action button; marker data is real or the screen is empty. |
| Exit criteria | A record of: HTTPS route that worked; immersive-vr yes/no; immersive-ar yes/no; hands yes/no; hit-test/anchors/plane detection yes/no; frame rate at 100/500/2000 markers. |

### Phase 1: "The twin on your table" (about 3-5 weeks of agent work, 1-2 hours of Zeus's testing)

| Item | Detail |
|---|---|
| Goal | A real 3D view of your place with live pins, in VR and passthrough AR, built only on WebXR. |
| User-visible result | In the Quest Browser you open "Spatial", pick VR room or AR table; your map tiles around the box appear with extruded buildings, labels, and live markers for devices, people and alerts (from TAK via the bridge, once built). Point at a marker to read its details. |
| Parts reused | three.js/R3F engine (#814), MapLibre vector tiles (OpenMapTiles z0-14, including building footprints and heights), live asset stream (#606), IWER tests, diagnostics benchmark. |
| New parts | Tile-to-3D scene builder (#773); AR placement with plane-detection fallback (#815); controllers and hands (#816); ops room and camera panels later (#817, #818); a **glTF import** path (for scans and models); close the Cesium/TAK source check (#1235) and record the 3D choice. |
| Risks | Performance ceiling (keep to the measured budget); no real terrain (needs elevation data: not built); HTTPS; Quest Browser feature drift after March 2027. |
| Test without a headset | IWER emulator in CI (Quest Pro profile): scene builds, markers count, selection works, the approval path is unreachable; a performance guard counts draw calls (the emulator proves behaviour, not speed, per the existing notes). Visual regression on a flat screenshot of the same scene in desktop Chrome. |
| Rules | Read-only. Any "do something" (open a gate, move a robot, send a command) shows "Approve on your phone" and creates a pending request only; the server refuses approvals from a headset session (#774). No placeholder markers: empty means empty. |

### Phase 2: "Open data layer: 3D Tiles, glTF, USD" (about 2-4 weeks, can overlap Phase 1)

| Item | Detail |
|---|---|
| Goal | The box serves the twin in open formats, so any viewer or engine can read it. |
| User-visible result | "Export scene" and "Import scene" in OneMap: glTF for models, 3D Tiles for big areas (scans, photogrammetry from a drone later), OpenUSD export for Omniverse/Apple tools. Works offline. |
| Parts reused | PMTiles map packs, box storage and snapshots, the OneMind API and OpenAPI-generated SDK. |
| New parts | A static **3D Tiles** host on the box (plain files; no ion); glTF validation on import; an optional OpenUSD export (check licence terms of the library before use); a small "scene manifest" in the API so clients discover layers. Debian-native check: look for packaged converters before building (UNVERIFIED which exist). |
| Risks | Terrain/elevation data not on hand; 3D Tiles tooling choice; USD tooling is heavy. |
| Test without a headset | Round-trip tests (export then import gives the same scene hash); glTF validator and 3D Tiles schema validation in CI; load the tileset in CesiumJS **with the network blocked** to prove no ion dependency. |
| Rules | Imported files are untrusted data: scan size/type, never run embedded scripts; sovereignty: no ion token, no outside URL. |

### Phase 3: "Native OpenXR client in Godot" (about 4-6 weeks; start only if Phase 1 shows web is too weak)

| Item | Detail |
|---|---|
| Goal | A small native app that renders heavier twins and uses headset-only features, from one codebase, on Quest, Android XR and PC. |
| User-visible result | "OneMind Spatial" APK downloaded from the box (sideload); opens the same twin with more detail and steadier frame rate. |
| Parts reused | OneMind API/SDK (generated), the open data layer from Phase 2, the approval-on-phone flow. |
| New parts | Godot 4.x project (MIT) with OpenXR + the OpenXR Vendors plugin; a thin client for the OneMind API; CI that builds the export (Godot 4 is not in trixie, so build in a pinned container or from the signed upstream release); a test OpenXR runtime in CI (Monado, with `libopenxr-loader1` and the validation layers from trixie). |
| Risks | Meta's developer-account requirement for sideloading; Godot WebXR/Quest plugin versions drift; Quest Pro stops getting OS features in March 2027; two clients to maintain. |
| Test without a headset | Monado headless/simulated device in CI with `openxr-layer-corevalidation`; golden-image test of one frame; API contract tests with the generated SDK; emulator for the web client stays. |
| Rules | The native client has no approve call (a test proves the API refuses approvals from this client type); installation is opt-in; no analytics or cloud calls. |

### Phase 4: "Heavy and shared twins" (2027+, only on demand)

| Item | Detail |
|---|---|
| Goal | High-fidelity or multi-person twins, simulation, and other headset families. |
| User-visible result | Optional modes: (a) stream a photoreal twin from a strong PC to the headset (WiVRn or ALVR); (b) open the twin in Omniverse, Unity or Unreal as authoring tools; (c) Android XR and visionOS tuned views; (d) shared view for two people. |
| Parts reused | Everything from Phases 1-3; the open formats are the bridge. |
| New parts | A streaming helper for the box; an Omniverse "Cesium for Omniverse" import recipe; a Unity/Unreal sample that reads our 3D Tiles; per-headset QA on borrowed hardware. |
| Risks | GPU needs; Omniverse and Unity licence terms change; each added headset needs real-device testing; physical robot views (parked until OneMind has a robot). |
| Test without a headset | Contract tests on the open files; engines import a sample scene in CI where licences allow (Unity/Omniverse CI may not be allowed on our runners: UNVERIFIED); streaming tested with Monado/WiVRn loopback. |
| Rules | Teleop or any physical actuation from XR keeps the human-approval gate (D-027); safety controls stay outside the headset; AI can read and suggest, never act. |

### Effort snapshot (rough, from the existing estimate)

| Phase | Agent work | Zeus time | Credits (rough) |
|---|---|---|---|
| 0 | 1 small PR plus doc | 1-2 h | cents to a few dollars |
| 1 | about 6-8 PRs | 1-2 h | the existing $15-40 estimate |
| 2 | about 3-4 PRs | minimal | modest |
| 3 | about 4-6 PRs | device proof | modest-large |
| 4 | by demand | by demand | by demand |

---

## 8. Which tool for what

| Tool | Use it for | Do not use it for | Licence / cost | Offline? | Lock-in risk |
|---|---|---|---|---|---|
| **WebXR (browser)** | The universal baseline: map/twin, live pins, panels | Heavy photoreal scenes; visionOS passthrough AR | W3C standard, free | Yes (page from the box) | Very low |
| **three.js + @react-three/xr** | Our XR scenes (we already use three.js/R3F) | Whole-globe terrain on its own | MIT (three.js); R3F-XR licence UNVERIFIED | Yes | Low |
| **Babylon.js** | Alternative WebXR engine if three.js is outgrown | Mixing with three.js in one scene | Apache-2.0 | Yes | Low |
| **A-Frame** | Quick prototypes and demos | Production scenes with custom data | MIT | Yes | Low |
| **OpenXR (+ Monado, Debian packages)** | The native standard; CI testing; PC headsets | Driving a Quest Pro directly (use streaming) | Royalty-free; Monado open | Yes | Very low |
| **Godot 4** | Native OpenXR client on Quest, Android XR, PC (engine of record, proposed) | Large asset-store scenes; Godot 4 is not in Debian trixie | MIT, free | Yes | Low |
| **Unity** | Optional client; teams that already know it; Android XR content | The base of OneMind; anything that must be open-licensed | Closed; Personal free under $200k/12 months; Pro about $2,310/yr; runtime fee cancelled | Yes once built | Medium-high (vendor licence control) |
| **Unreal Engine** | High-end visuals; Cesium for Unreal twins | Phones and small headsets; the base client | Free; royalty above the EULA threshold (rate UNVERIFIED); source-available, not open source | Yes | Medium-high |
| **NVIDIA Omniverse** | Large simulation twins on a strong RTX PC; OpenUSD authoring; CloudXR streaming to Quest 2/3/3S | The always-on box; Quest Pro (not named by CloudXR.js docs); low-power hardware | NVIDIA licence (reportedly free for production since July 2026; verify); needs RTX GPU | Mostly (stream from local PC) | High (NVIDIA hardware and stack) |
| **CesiumJS** | Desktop globe, terrain, 3D Tiles viewer | XR on the Quest browser (heavy) | Apache-2.0 | Yes, with own tiles and no ion token | Low |
| **Cesium Native / for Unity / Unreal / Omniverse** | Reading our 3D Tiles inside engines | Anything requiring ion | Apache-2.0 (Native, Unity verified) | Yes with own tiles | Low |
| **Cesium ion** | Optional: convert/host data when internet is fine | Required storage; anything offline | Paid hosted service; self-hosted version is paid | **No** (cloud) | High if depended on |
| **3D Tiles (OGC)** | Streaming big 3D areas, scans, buildings | Small single models (use glTF) | OGC community standard, open | Yes | Very low |
| **glTF 2.0** | Models, props, scans, avatars | Whole geospatial worlds | Khronos open | Yes | Very low |
| **OpenUSD** | Exchange with Omniverse/Apple/Autodesk tools; layered scenes | Direct runtime format in browsers | Open (Alliance for OpenUSD); library licence UNVERIFIED | Yes | Low |
| **WiVRn / ALVR** | Stream a heavy scene from the Linux box/PC to a Quest | Baseline experience; low-GPU hardware | GPL-3.0 / MIT | Yes (LAN only) | Low-medium (needs helper app on headset) |
| **IWER / Immersive Web Emulator** | Testing WebXR without a headset in CI | Measuring real performance | MIT | Yes | Very low |
| **Jetpack XR (Google)** | Android-only spatial UI if ever required | Cross-vendor base | Google SDK | Yes | Medium (Android only) |
| **Meta Spark / "Unity Spark"** | Nothing | Everything | Meta Spark shut down Jan 2025; no Unity Spark found | n/a | n/a |

---

## 9. Top 10 next steps, in order

1. **Founder decision entry (D-xx "XR platform")**: baseline = WebXR from the box; native = OpenXR; formats = glTF, OpenUSD, 3D Tiles; engines optional; Cesium ion never required; "a headset never approves" written as a rule. (Resolve conflicts C1, C4 here.) Owner: Zeus.
2. **Phase 0 on the real Quest Pro**: open the box over HTTPS, run `/spatial/diagnostics` (VR and AR), save JSON; confirm model and OS version. Owner: Zeus, about 30 minutes.
3. **HTTPS trust route for the headset**: test the three routes in section 6 on the real unit and write the winner into the Quest setup doc (#823). Owner: an agent builds the doc and CA export; Zeus tests.
4. **Close the source check #1235** (Cesium vs three.js, and "TAK connects to Cesium") with primary sources, and record the 3D split. Owner: research agent.
5. **Add an HTTPS-served WebXR run to CI** using the IWER emulator (Quest Pro profile), plus a test that the headset client cannot call approve (#774 plumbing).
6. **Build the table-top twin (#773) on real tiles and live assets**, honest empty states; then AR placement with plane-detection fallback (#815) and controllers and hands (#816).
7. **Open data layer**: static 3D Tiles host on the box, glTF import validation, and a "no ion, network blocked" CI test (Phase 2). Check Debian for packaged converters first.
8. **Measure** the real frame budget on the Quest Pro (100/500/2000 markers plus one 3D Tiles scene) and decide from data whether Phase 3 (native Godot) is needed. Owner: Zeus plus an agent.
9. **If Phase 3 is needed**: spike a Godot 4 OpenXR client; CI with Monado and `libopenxr-loader1` from trixie; document why Godot 4 is bundled ("not in trixie"). Retire or keep parked #825 per decision 1.
10. **Plan for Meta's cut-off**: before March 2027 note the final OS version; keep the WebXR page tested on the last Quest Browser build; line up one second headset (Android XR, borrowed or bought later) for cross-vendor proof.

---

## 10. Open questions for the founder

| # | Question | Options | My recommendation |
|---|---|---|---|
| Q1 | What is "Unity Spark"? I found no such product (Meta Spark closed Jan 2025; Snap has Lens Studio). | Tell me where you saw it; or drop it | Drop it unless you can point me to it |
| Q2 | Is **Godot (MIT)** acceptable as the native engine of record, instead of Unity? | Godot / Unity / both | Godot first; Unity optional later |
| Q3 | Are you willing to create a **Meta developer account** only if we need sideloading (Phase 3)? The web baseline does not need it. | Yes later / never | Decide at Phase 3, not now |
| Q4 | HTTPS for the headset: is a **real domain name** with a real certificate (needs internet briefly to renew) acceptable if the private CA does not work on the Quest? | Accept-warning only / domain certificate / never | Try the accept-warning and the box CA first; domain certificate as fallback |
| Q5 | Should visionOS (Apple Vision Pro) be supported through the web VR view only (no passthrough, no Apple account)? | Web only / native later | Web only |
| Q6 | Do you want Android XR hardware as a second test device after the Quest Pro (cost about $1,800 at launch, secondary source)? | Buy / borrow / skip | Borrow or wait; the web client covers it |
| Q7 | Is **Omniverse** a real goal now, or a later "big twin" mode needing an RTX PC? | Now / later | Later (Phase 4); needs an RTX GPU |
| Q8 | The Quest Pro leaves feature support in March 2027. Keep #825 (Expo-on-Quest) parked? | Park / retire / build | Park |
| Q9 | May the XR pages show live positions of people (TAK, phones)? Who is allowed to see whom? | Owner only / family roles | Owner only until roles are designed |
| Q10 | Should the headset's first account setup (Meta account) be accepted as the one outside dependency on that device? | Yes / buy an account-free device later | Yes for now; record it |

---

## 11. What I could not verify (UNVERIFIED list)

- Exact **Quest Browser WebXR feature list on the Quest Pro** today (hit test, depth, mesh, eye tracking); only Meta's older docs, plane detection, anchors and hands text were seen.
- Whether the **Quest Browser accepts a private CA**; only per-site "proceed" reports exist.
- Whether the Quest Pro can be **set up without a Meta account**.
- **Unity** XR docs and OpenXR plugin details; **Unreal** royalty rate (5% not confirmed) and its Android XR status; **Godot 4** WebXR export workflow.
- **OpenUSD** library licence; **Cesium for Unreal/Omniverse** licences (expected Apache-2.0); Cesium for Unity offline behaviour.
- **Omniverse** licence terms (only a secondary report); whether CloudXR.js supports **Quest Pro** (docs name Quest 2/3/3S and Pico 4 Ultra).
- **Monado** simulated or "qwerty" driver names, and its headless CI behaviour.
- Latest **OpenXR** spec number (1.1.63 per Wikipedia) and the current Khronos conformant-product list.
- Whether the Dell hub hardware can **stream** to a headset (no discrete GPU assumed).
- Samsung Galaxy XR price and availability (secondary).

## 12. Source list (primary first)

- W3C WebXR Device API: https://www.w3.org/TR/webxr/ (CRD, 2026-12-04)
- WebXR explainer: https://immersive-web.github.io/webxr/explainer.html
- Meta, WebXR mixed reality: https://developers.meta.com/horizon/documentation/web/webxr-mixed-reality/
- Meta, developer mode setup: https://developers.meta.com/horizon/documentation/native/android/mobile-device-setup/
- Quest Pro end of life: https://www.roadtovr.com/meta-quest-2-pro-end-of-life-update/ ; https://9to5google.com/2026/11/02/the-meta-quest-2-and-quest-pro-are-receiving-their-last-os-updates-soon-heres-what-you-need-to-know/
- Quest Browser depth hit-test: https://uploadvr.com/quest-browser-depth-api-webxr-hit-testing-instant-placement
- Android XR: https://developer.android.com/develop/xr ; https://developer.android.com/develop/xr/web ; https://developer.android.com/develop/xr/devices ; https://developer.android.com/develop/xr/godot
- visionOS WebXR: https://webkit.org/blog/15162/introducing-natural-input-for-webxr-in-apple-vision-pro/ ; https://developer.apple.com/forums/thread/743655
- OpenXR: https://www.khronos.org/openxr/ ; https://registry.khronos.org/OpenXR/ ; https://en.wikipedia.org/wiki/OpenXR
- Monado: https://monado.freedesktop.org/
- Debian trixie searches (monado, openxr, wivrn, alvr, xr-hardware, godot, three.js): https://packages.debian.org/search?keywords=monado&searchon=names&suite=trixie&section=all and the same pattern for the other names
- WiVRn: https://github.com/WiVRn/WiVRn · ALVR: https://github.com/alvr-org/ALVR
- Unity pricing and terms: https://unity.com/products/pricing-updates ; https://unity.com/legal/editor-terms-of-service/software
- Unreal EULA: https://www.unrealengine.com/en-US/eula
- Omniverse XR: https://docs.omniverse.nvidia.com/xr/omniverse-spatial-docs/latest/prerequisites.html ; https://docs.omniverse.nvidia.com/xr/omniverse-spatial-docs/latest/clients/meta/01-overview.html
- Cesium: https://cesium.com/cesiumjs ; https://github.com/CesiumGS/cesium-native ; https://github.com/CesiumGS/cesium-unity ; offline guide https://raw.githubusercontent.com/CesiumGS/cesium/HEAD/Documentation/OfflineGuide/README.md
- 3D Tiles (OGC): https://www.ogc.org/standards/3dtiles/
- OpenUSD: https://aousd.org/
- Frameworks: https://github.com/mrdoob/three.js ; https://github.com/BabylonJS/Babylon.js ; https://github.com/aframevr/aframe ; https://github.com/pmndrs/xr
- Emulator: https://github.com/meta-quest/immersive-web-emulator
- Meta Spark shutdown: https://spark.meta.com/blog/meta-spark-announcement/
- Local: `research-output/12-dashboard-clients-xr.md`, `docs/leap/ROADMAP.md`, `docs/DECISIONS.md`, `docs/learning/founder/15-one-app-own-vs-borrow-and-3d-maps.md`, `docs/learning/xr-device-test.md`, founder XR working folder (README, PATH, PLATFORM-PATH, SHORT-VERSION, WEBXR-ESTIMATE).
