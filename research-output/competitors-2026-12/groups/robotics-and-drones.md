<!-- SPDX-License-Identifier: Apache-2.0 -->
# Competitor group: robotics and drone software platforms

**Read on 2026-12-07.** Earlier work: [robotics-viam](../../02-competitors/robotics-viam.md), [robotics-formant](../../02-competitors/robotics-formant.md), [robotics-foxglove](../../02-competitors/robotics-foxglove.md), [robotics-balena](../../02-competitors/robotics-balena.md) (all dated 2026-11-11). This file updates them with 2026-12 facts and adds the rest. Facts marked "(gh)" come from the GitHub API on 2026-12-07 (repo `stargazers_count`, licence field, latest release). Anything not confirmed says UNVERIFIED.

> ### The answer first
> **Nobody in robotics is building what OneMind is building.** The robotics world splits into (1) a free, Ubuntu-first toolkit everyone uses (ROS 2), (2) NVIDIA's GPU stack, (3) cloud control rooms for robot fleets (Viam, Formant, Foxglove, InOrbit), (4) flight software (PX4, ArduPilot, Auterion) and (5) closed vendor stacks (DJI, Skydio, Unitree, Boston Dynamics). **None of them that we could confirm ships a signed read-only A/B operating system with human-approved AI actions that works with no account (Auterion's update model and offline use are UNVERIFIED).** Auterion and balena come closest on the OS, and Viam/Formant on the fleet screen.
> **The real threat is the opposite one:** robot makers assume **Ubuntu** (ROS 2 "Tier 1" is Ubuntu 26.04; **Debian 13 is only Tier 3**) and NVIDIA's Jetson boards run an Ubuntu-based vendor OS. So OneMind should **host** these tools (in containers and as a companion) rather than replace them, and must be honest that on a robot the Ubuntu/L4T world is the default.
> Terms: **ROS 2** = the free "robot middleware" (message bus plus libraries) most robots use. **Companion computer** = a small Linux board riding on a drone next to the flight controller. **Tier 1** = the platform the ROS team tests and promises to support.

## 1. Profiles

### 1.1 ROS 2 on Ubuntu / Open Robotics (Open Source Robotics Foundation)
- **What it is:** the standard open-source robot software framework (message passing, drivers, navigation, simulation tooling). Latest LTS: **Lyrical Luth, released 2026-05-22, supported to May 2031** ([release announcement](https://discourse.openrobotics.org/t/ros-2-lyrical-luth-released/55021), [docs](https://docs.ros.org/en/lyrical/Releases/Release-Lyrical-Luth.html), via search results 2026-12-07; docs host blocks automated fetch, so details come from search snippets).
- **Who/money:** Open Robotics (non-profit OSRF) with sponsor and member funding; no per-user fee. Revenue model UNVERIFIED (not fetched).
- **Base OS/build:** package-based (apt `.deb` from packages.ros.org). **Tier 1: Ubuntu 26.04 (amd64, arm64) and Windows 11. Ubuntu 24.04 and Debian Trixie are Tier 3; RHEL 10 Tier 2** (same sources). No image, no A/B, no rollback: that is the host's job. Canonical also publishes snap guidance for Lyrical on core26 ([blog](https://canonical.com/blog/snap-your-robots-ros-2-lyrical-apps-on-core26)).
- **Hardware:** anything amd64/arm64 with Ubuntu; Jetson via NVIDIA's Ubuntu; no sold hardware.
- **Apps/extensibility:** thousands of packages (exact count UNVERIFIED); no app store, install by apt or containers. Strong developer experience, weak "one-click" story.
- **AI:** none shipped by the project; third-party (Isaac ROS, LLM bridges).
- **Offline/sovereignty:** fully offline-capable; no account; no telemetry known. Keys: none (apt repo keys only).
- **Security:** SROS 2 (DDS security) exists but is rarely turned on in practice (UNVERIFIED, general knowledge not re-checked today).
- **Community:** `ros2/ros2` 6,398 stars (gh); very large forum and annual ROSCon.
- **Licence:** Apache-2.0 for core (e.g. [rclcpp LICENSE](https://github.com/ros2/rclcpp/blob/rolling/LICENSE)); individual packages vary.
- **Price:** free.
- **Users love:** the ecosystem and the "everything has a package" effect. **Complain:** Ubuntu lock-in, DDS tuning pain, steep setup. (Complaint threads not collected today: UNVERIFIED.)
- **Latest:** `release-lyrical-20260807` tag (gh), Lyrical LTS 2026-05-22.

### 1.2 NVIDIA Isaac (Isaac ROS, Isaac Sim, GR00T) on Jetson
- **What it is:** GPU-accelerated robot packages (Isaac ROS), a physics simulator (Isaac Sim) and open humanoid "brain" models (GR00T). Sold to pull people onto NVIDIA hardware.
- **Who/money:** NVIDIA; money comes from Jetson modules, GPUs and DGX Spark. The software is the funnel. Jetson AGX Thor dev kit launched at $3,499; **July 2026 reports say it rose to $5,499 (the T4000 module figure of $2,999 is UNVERIFIED; Orin dev kit $1,999 to $3,499 and Orin Nano Super $249 to $399 per [CNX Software](https://www.cnx-software.com/2026/07/22/nvidia-increases-the-price-of-jetson-modules-and-devkits-by-up-to-101/), read 2026-12-07; kits showed out of stock)** ([Notebookcheck](https://www.notebookcheck.net/Nvidia-quietly-increases-Jetson-prices-by-up-to-101.1348323.0.html), search result; check NVIDIA FAQ).
- **Base OS:** NVIDIA's own **JetPack 7.2 (Ubuntu-based, `noble` apt suite)** on Jetson; Ubuntu 24.04 on x86; DGX OS 7.2.3 on DGX Spark ([Isaac ROS getting started](https://nvidia-isaac-ros.github.io/getting_started/index.html), 2026-12-07). Package/container based, **no A/B or rollback shipped by NVIDIA** (not stated; treat as UNVERIFIED).
- **Hardware:** Isaac ROS: Jetson Thor (T5000/T4000) and Orin, 128 GB+ NVMe; x86 needs Ampere-or-newer NVIDIA GPU, 8 GB RAM. **Isaac Sim minimum GeForce RTX 4080 16 GB, 32 GB RAM, 50 GB SSD**; GPUs without RT cores (A100/H100) unsupported; no AMD, no old machines ([requirements](https://docs.isaacsim.omniverse.nvidia.com/latest/installation/requirements.html)).
- **Apps/extensibility:** Docker-first; extensions inside Omniverse. 
- **AI:** real and shipping: **GR00T N1.7 (3B) generally available**, code Apache-2.0, **weights under the NVIDIA Open Model License**, needs a gated Hugging Face backbone (login), about 28 Hz on Thor ([GitHub](https://github.com/NVIDIA/Isaac-GR00T), 2026-12-07).
- **Offline/sovereignty:** runs locally, but Isaac Sim build needs outbound HTTPS to an NVIDIA asset host, and first build asks you to accept Omniverse licence terms ([IsaacSim README](https://github.com/isaac-sim/IsaacSim)). Not sovereign: NVIDIA-only silicon and licences.
- **Security:** standard container hygiene; nothing special published (UNVERIFIED).
- **Community:** IsaacSim 4,597 stars, GR00T 8,452, isaac_ros_common 324 (gh).
- **Licence:** mixed (Isaac ROS: NVIDIA licence, see above). IsaacSim source tagged Apache-2.0 on README but binaries/extensions under NVIDIA licences ("NOASSERTION" in gh API); Isaac ROS is under the "NVIDIA Isaac ROS Software License" (proprietary NVIDIA terms, not open source; [LICENSE](https://github.com/NVIDIA-ISAAC-ROS/isaac_ros_common/blob/main/LICENSE), read 2026-12-07).
- **Users love:** speed on Jetson and sim-to-real. **Complain:** hardware lock-in, RTX-only sim, big downloads (forum threads not collected: UNVERIFIED).
- **Latest:** Isaac Sim v6.2.0 (2026-10-14), Isaac ROS v5.1-0 (2026-11-18), GR00T n1.7-release (2026-04-18) (gh).

### 1.3 Viam
- **What it is:** one-line install of an agent and runtime on your Linux; add parts from a catalogue; cloud app for fleet, data and ML. (Deep profile: [robotics-viam](../../02-competitors/robotics-viam.md).)
- **Who/money:** Viam Inc.; usage billing; about USD 87M raised (SECONDARY, earlier file). Pricing: **first $5/month free, then $0.15/GB upload, $0.25/GB egress, $0.0025/s compute; robot-policy training from $200/month** ([pricing](https://www.viam.com/pricing), 2026-12-07). Self-hosting not mentioned there.
- **Base OS:** none; customer's Debian/Ubuntu/Pi OS/Fedora. In-place apt updates, **no automatic rollback** (earlier file, code read 2026-11-10).
- **Hardware:** Raspberry Pi, Jetson, ESP32 (micro-RDK).
- **Apps:** modules registry (`meta.json`), fragments.
- **AI:** AI assistant (staged changes), cloud MCP server whose live tools act with no undo; policy training. Cloud-hosted.
- **Offline/sovereignty:** machine config cached 60 days offline; **account and cloud required** for the normal path.
- **Security:** API keys full-write by default.
- **Community:** `viamrobotics/rdk` 185 stars (gh); small.
- **Licence:** core AGPL-3.0 (gh confirms rdk), SDKs Apache-2.0. Study only; never copy code into Apache OneMind.
- **Users love/complain:** simple onboarding / cloud lock-in, no rollback (earlier file; fresh threads UNVERIFIED).
- **Latest:** rdk v1.18.0, 2026-12-01 (gh).

### 1.4 Formant
- **What it is:** closed cloud control room for robot fleets: telemetry, teleop video, events. ([robotics-formant](../../02-competitors/robotics-formant.md))
- **Money:** enterprise sales, no public price (earlier file: pricing URL 404). USD 21M raised 2023 (SECONDARY).
- **Base OS:** none; agent on Ubuntu 18.04-24.04 (docs disagree), apt update, no rollback.
- **Hardware:** any amd64/arm64 Ubuntu robot.
- **Apps:** none; data streams, commands, SDK.
- **AI:** "F3" agentic monitoring layer announced 2025-06-30 ([Business Wire](https://www.businesswire.com/news/home/20250630008190/en/Formant-F3-Brings-Generative-AI-and-Agentic-Reasoning-to-Robot-Ops)); shipped status and price UNVERIFIED; vendor-owned models; cloud.
- **Offline/sovereignty:** cloud-dependent (Twilio relay for teleop); VPC option under licence.
- **Security:** terminal/port forwarding can be disabled; Google/OIDC SSO.
- **Community:** closed; only SDK samples Apache-2.0. **Licence:** proprietary.
- **Love:** mature operator workflow. **Complain:** closed, cloud, no price. 
- **Latest:** not versioned publicly. Not re-read today: UNVERIFIED beyond 2026-11-11.

### 1.5 Foxglove
- **What it is:** visualisation and data tool for robot logs (MCAP format) with cloud storage. ([robotics-foxglove](../../02-competitors/robotics-foxglove.md))
- **Money:** subscriptions. **Free $0 (5 devices, 3 developer seats, 10 GB), Pro $20/month plus usage ($20/device above 5, $42/developer seat above 3), Academic $0, Enterprise custom with on-premises data plane** ([pricing](https://foxglove.dev/pricing), 2026-12-07). USD 40M Series B 2025 (SECONDARY).
- **Base OS:** none; Foxlet agent as .deb/Docker.
- **Apps:** panel extensions (`.foxe`). **AI:** agent sidebar and local MCP (earlier file).
- **Offline/sovereignty:** only Enterprise self-host; MCAP open.
- **Security:** SSO/SAML on Enterprise. **Community:** `foxglove-sdk` 330 stars (gh).
- **Licence:** app closed since v1.87.0; SDK and MCAP MIT (gh: MIT for SDK).
- **Love:** best-in-class log viewing. **Complain:** app closed in 2024 (earlier file).
- **Latest:** foxglove-sdk v0.32.1, 2026-12-03 (gh).

### 1.6 balena for robotics (balenaOS, balenaCloud, openBalena)
- **What it is:** a Yocto-built read-only OS plus container fleet cloud for any device, including Jetson. ([balenaos](../../02-competitors/balenaos.md), [robotics-balena](../../02-competitors/robotics-balena.md))
- **Money:** per-device SaaS. **Free 10 devices; Prototype $159/month (30 devices); Pilot $329 (60); Production $1,439 (110); Enterprise custom** ([pricing](https://www.balena.io/pricing), 2026-12-07). Self-host (openBalena) not mentioned on that page.
- **Base OS:** own Yocto OS, **A/B root slot with boot-count fallback**, read-only root; remote signer (earlier files). **This is the closest base-OS match to OneMind in this group.**
- **Hardware:** "over 70" and "100+" device types, both claimed on the same pricing page (inconsistent); Jetson via meta-tegra.
- **Apps:** Docker Compose subset; no app store.
- **AI:** none shipped. **Offline:** devices keep running offline; fleet control needs cloud (or openBalena).
- **Security:** device keys; apps unsigned (earlier file). **Community:** ~15 OS committers (earlier file).
- **Licence:** OS Apache-2.0, openBalena AGPL. **Latest:** balena-jetson-orin v9.3.3, 2026-12-06 (gh).
- **Love/complain:** easy fleet pushes / cloud pricing per device; fresh threads UNVERIFIED.

### 1.7 InOrbit
- **What it is:** cloud robot orchestration ("Space Intelligence") for warehouses and factories, connects robots, enterprise systems (WMS/ERP) and people ([inorbit.ai](https://www.inorbit.ai/pricing), 2026-12-07).
- **Money:** enterprise; page gives no prices, no free tier, no deployment details (contact sales). UNVERIFIED: funding, on-prem option.
- **Base OS/hardware/updates:** not stated (UNVERIFIED); vendor-neutral connector model assumed, not confirmed.
- **AI:** markets "AI-powered" ops and vision; specifics UNVERIFIED.
- **Offline/sovereignty:** presumed cloud SaaS; UNVERIFIED. **Licence:** proprietary (UNVERIFIED). Community: n/a.
- **Love/complain:** not collected: UNVERIFIED. **Latest:** none public.

### 1.8 PX4 (and its companion computers)
- **What it is:** the leading open flight-control software for drones; talks MAVLink or ROS 2 (uXRCE-DDS) to a companion board.
- **Who/money:** Dronecode Foundation (Linux Foundation); companies earn on hardware and services (Auterion is the main one).
- **Base OS:** runs on a microcontroller (NuttX), not Linux; the **companion** is any Linux. Docs list ARK Jetson, Holybro Pixhawk Jetson/RPi CM4 baseboards, Auterion Skynode, Raspberry Pi; MAVLink on TELEM2 by default, uXRCE-DDS replaces it ([PX4 docs](https://docs.px4.io/main/en/companion_computer/pixhawk_companion.html), 2026-12-07).
- **Hardware:** Pixhawk-class boards; Ethernet recommended, serial otherwise (3.3 V vs 1.8 V level warning).
- **Apps:** none; uses ROS 2/MAVSDK on the companion. **AI:** none in PX4; on the companion.
- **Offline/sovereignty:** fully offline, no account, no telemetry. **Security:** MAVLink 2 signing optional (UNVERIFIED today).
- **Community:** 13,160 stars (gh). **Licence:** BSD-3-Clause (gh). **Price:** free.
- **Love:** permissive licence, clean architecture. **Complain:** setup complexity (threads UNVERIFIED).
- **Latest:** v1.18.0, 2026-11-24 (gh).

### 1.9 ArduPilot
- **What it is:** the other big open autopilot (planes, copters, rovers, subs), largest vehicle variety.
- **Money:** ArduPilot Dev Team and partners; non-profit, hardware vendors. **Base OS:** microcontroller firmware (ChibiOS); Linux companion optional (MAVLink).
- **Hardware:** very wide board list (count UNVERIFIED). **Apps:** Lua scripting; MAVProxy; no store.
- **AI:** none. **Offline:** full. **Community:** 16,505 stars (gh).
- **Licence:** **GPL-3.0-or-later** (gh/README): study only, never copy code into Apache OneMind (D-001).
- **Price:** free. **Latest:** Plane 4.7.3, 2026-11-19 (gh). Love/complain threads: UNVERIFIED.

### 1.10 Auterion (AuterionOS, Skynode, Nemyx)
- **What it is:** a company turning PX4 into a commercial "operating system for drones" and fleets, now heavily defence-oriented ([auterion.com](https://auterion.com/), 2026-12-07).
- **Money:** hardware (Skynode X/S) plus software subscriptions (Auterion Suite, Mission Control, Nemyx swarm engine). Reported **about $50M Pentagon contract for 33,000 Skynode strike kits for Ukraine (July 2025; [DroneLife](https://dronelife.com/2025/07/29/auterion-wins-50m-pentagon-contract-to-deliver-33000-ai%e2%80%91driven-drone-strike-kits-to-ukraine/), [The Register](https://www.theregister.com/2025/07/29/auterion_drone_ai_ceo_interview/), SECONDARY)**; The Register estimates roughly $1,000 per kit board (estimate); no published list price found.
- **Base OS:** AuterionOS, a commercial PX4-based distribution on Skynode; base Linux and update model not stated in the docs read ([docs](https://docs.auterion.com), 2026-12-07): UNVERIFIED. SSH enabled with the same default login on all devices (root / auterion, per the docs page, read 2026-12-07). Factory reset clears apps and "Suite activation" (activation implies an account).
- **Hardware:** sells Skynode; also licensed to other makers ("vendor-independent" claim).
- **Apps:** developer programme for custom apps in C++/Python; Suite Store with version bundles. Count UNVERIFIED.
- **AI:** AI Node hardware and swarm autonomy (Nemyx launched Sep 2025, SECONDARY); local on drone.
- **Offline/sovereignty:** unclear (UNVERIFIED); activation and cloud suite suggest account. Government customers.
- **Security:** NDAA-compliant positioning. **Community:** closed core.
- **Licence:** AuterionOS proprietary; built on BSD PX4. **Price:** quote only.
- **Complaints:** none gathered (UNVERIFIED). **Latest:** none found.

### 1.11 DJI (closed stack)
- **What it is:** the world's biggest consumer/enterprise drone maker; fully closed flight, apps and cloud. 
- **Money:** hardware sales. **Base OS/hardware:** proprietary firmware; hardware only DJI. 
- **Extensibility:** Mobile and Payload SDK (details UNVERIFIED).
- **AI:** onboard tracking/obstacle features; local. **Offline:** flights work offline, but activation and app-account are typical (UNVERIFIED).
- **Politics:** **FCC added foreign-made drones and components, DJI and Autel by name, to its Covered List on 2025-12-22, blocking approval of new models; existing models keep working; DoW/DHS can waive specific models**; DJI petitioned the Ninth Circuit on 2026-02-20 (case 26-1029); the FCC renewed its motion to dismiss on 2026-10-16 and DJI filed a mandamus petition on 2026-11-03 (case 26-7367); no ruling found, docket not read directly ([PetaPixel](https://petapixel.com/2025/12/23/us-government-bans-new-dji-and-other-foreign-made-drones/), [Engadget](https://www.engadget.com/big-tech/us-bans-new-foreign-made-drones-and-components-053201854.html), search results 2026-12-07; status as of mid-Nov 2026 from trade press, SECONDARY).
- **Licence:** proprietary. **Price:** consumer to enterprise (not collected). **Latest:** not collected.

### 1.12 Skydio
- **What it is:** US maker of autonomous enterprise/defence drones (X10 family, Dock, DFR Command cloud).
- **Money:** hardware plus subscriptions; autonomy included, 3D Scan and remote ops are add-ons ([FAQ](https://www.skydio.com/x10/faqs)). **Base OS:** proprietary. **Hardware:** Skydio only.
- **Offline:** **X10D is described as an offline variant managed by ISR Manager, and X10 data stays encrypted onboard until exported (search snippet only; the support page returned HTTP 403 on 2026-12-07, so UNVERIFIED)**. Cloud DFR Command is CJIS 6.0 compliant (datasheet).
- **Security:** Blue UAS Cleared: X10, Dock for X10, R10 joined X10D in July 2026 (Skydio blog, search result). **Licence:** proprietary; no price found; community n/a. **Latest:** X10D vehicle software 43.152.32 (June 2026, search snippet, UNVERIFIED).

### 1.13 Autoware (open autonomous driving stack)
- **What it is:** ROS 2-based self-driving software from the Autoware Foundation.
- **Base OS:** Ubuntu + ROS 2, container/source install (specifics UNVERIFIED today). Hardware: x86 + NVIDIA GPU typical (UNVERIFIED).
- **Offline:** full; no account. **AI:** perception models inside. 
- **Community:** 12,305 stars (gh). **Licence:** Apache-2.0 (gh). **Price:** free. **Latest:** 2.1.1, 2026-12-01 (gh).
- **Relevance:** pattern source only; OneMind has no vehicle plans (robotics parked per founder 2026-11-14).

### 1.14 Unitree (robot-vendor OS)
- **What it is:** low-price Chinese quadrupeds and humanoids (Go2, B2, G1, H1) with a developer SDK.
- **Money:** robot hardware. **Base OS:** vendor Linux on the robot (details UNVERIFIED); SDK2 BSD-3-Clause, 1,480 stars, latest 2.0.2 (2025-07-07) (gh). Price list: UNVERIFIED.
- **Security (important):** researchers disclosed a Bluetooth Wi-Fi setup command-injection run as root (CVE-2025-35027, 2025-09-20) and **identical hardcoded BLE keys on every unit** (CVE-2025-60250) ([IEEE Spectrum](https://spectrum.ieee.org/unitree-robot-exploit), [NVD](https://nvd.nist.gov/vuln/detail/CVE-2025-35027)). Reports of data sent to China are SECONDARY.
- **Offline:** the robot moves offline; the phone app/cloud path is the risk. **AI:** SDK-only; GR00T is trained on such humanoids.
- **Licence:** firmware closed. **Latest:** SDK 2.0.2.

### 1.15 Boston Dynamics (Spot SDK, Orbit)
- **What it is:** Spot robot with a public SDK and Orbit fleet software.
- **Money:** very high-priced hardware plus Orbit subscription (cloud SLA terms v1.4, June 2025, [terms PDF](https://bostondynamics.com/wp-content/uploads/2024/03/orbit-terms-and-conditions-of-sale.pdf)); price UNVERIFIED.
- **Base OS:** closed robot firmware; Spot Core payload computer details UNVERIFIED. Update 5.1 shipped 2026-01-20 (article dated 2026-01-21) ([Robot Report](https://www.therobotreport.com/boston-dynamics-releases-spot-and-orbit-5-1-with-new-spot-cam/)).
- **Apps:** **Spot SDK v5.2.0, Python client, payload spec, 2.5k stars** ([GitHub](https://github.com/boston-dynamics/spot-sdk)); licence is the proprietary "Boston Dynamics Software Development Kit License (20191101-BDSDK-SL)" ([LICENSE](https://github.com/boston-dynamics/spot-sdk/blob/master/LICENSE), read 2026-12-07), not open source.
- **AI:** vendor features; local vs cloud UNVERIFIED. **Offline:** Orbit on-premises terms not found. **Community:** moderate.

## 2. Comparison table (one row per competitor)

| Competitor | Base OS | Updates/rollback | Hardware | Apps | Shipped AI | Offline, no account | Licence | Price | Latest |
|---|---|---|---|---|---|---|---|---|---|
| ROS 2 | Ubuntu 26.04 (Tier 1); Debian Tier 3 | apt, none | any amd64/arm64 | apt packages | none | Yes | Apache-2.0 | free | Lyrical 2026-05-22 |
| NVIDIA Isaac | JetPack 7.2 / Ubuntu 24.04 | none stated | NVIDIA only; RTX 4080 for sim | containers | GR00T N1.7 | Mostly; asset host + login | mixed + NVIDIA | free sw, HW $3k-5.5k | Sim 6.2.0 |
| Viam | any Linux | symlink swap, no rollback | Pi, Jetson, ESP32 | modules | assistant, MCP (cloud) | Partial; account | AGPL core | usage | 1.18.0 |
| Formant | Ubuntu | apt | amd64/arm64 | none | F3 (cloud) | No | proprietary | quote | n/a |
| Foxglove | none | n/a | any | extensions | agent, MCP | Enterprise only | closed app; MIT SDK | $0 / $20+ | SDK 0.32.1 |
| balena | own Yocto OS | A/B + fallback | 70+ boards | Compose | none | Devices yes; cloud fleet | Apache-2.0 / AGPL | $0-$1,439+ | 9.3.3 (Orin) |
| InOrbit | none stated | UNVERIFIED | n/a | n/a | UNVERIFIED | UNVERIFIED | proprietary | quote | n/a |
| PX4 | NuttX + Linux companion | firmware flash | Pixhawk class | MAVSDK/ROS 2 | none | Yes | BSD-3 | free | 1.18.0 |
| ArduPilot | ChibiOS + Linux companion | firmware flash | very wide | Lua | none | Yes | GPL-3.0+ | free | Plane 4.7.3 |
| Auterion | AuterionOS (PX4-based) | UNVERIFIED | Skynode | dev programme | swarm AI (local) | UNVERIFIED; activation | proprietary | quote | n/a |
| DJI | proprietary | vendor | DJI only | SDKs | onboard | UNVERIFIED | closed | varies | n/a |
| Skydio | proprietary | vendor | Skydio only | add-ons | onboard autonomy | X10D yes | closed | quote | 43.152.32 |
| Autoware | Ubuntu + ROS 2 | source/container | x86 + GPU | modules | perception | Yes | Apache-2.0 | free | 2.1.1 |
| Unitree | vendor Linux | vendor | Unitree only | SDK2 | SDK only | robot yes; app path no | BSD-3 SDK; closed fw | UNVERIFIED | SDK 2.0.2 |
| Boston Dynamics | closed firmware | vendor | Spot only | SDK, payloads | vendor | UNVERIFIED | proprietary SDK licence | high | SDK 5.2.0 |

## 3. Patterns worth taking (patterns only, no code)
1. **Companion-computer split** (PX4 docs): the flight controller keeps stabilisation and failsafes; a Linux companion handles mission and AI over MAVLink or uXRCE-DDS. Matches our safety rule: OneMind plans, a certified controller moves. Source: PX4 companion page.
2. **Stage-then-approve AI** (Viam's assistant stages config; Formant/Foxglove ask first) versus Viam's MCP "live" tools that act with no undo. Take the first, avoid the second ([robotics-viam](../../02-competitors/robotics-viam.md)).
3. **Offline twin variant** (Skydio X10D plus ISR Manager): a first-class "no cloud" edition sold to people who need it. Our default should be that edition.
4. **MCAP/open recording format** (Foxglove): record robot data in an open container so any tool reads it. Source: foxglove-sdk (MIT).
5. **Per-device free tier** (balena 10 free; Foxglove 5): lets hobbyists in, matches our home/family box.
6. **A/B + boot-count fallback on a robot OS** (balenaOS): proves the pattern works on Jetson-class hardware.
7. **Container-per-stack for ROS 2** (Isaac ROS is Docker-first; Canonical snap on core26): run Ubuntu user-space ROS 2 in a container on our Debian host ([lesson 17](../../../docs/learning/17-robotics-first-class-citizens.md) already says this).
8. **Version bundles** (Auterion Suite Store shows compatible AMC/AuterionOS/APX4 bundles): a "known-good set" view in our Market.
9. **Fleet screen** from Formant/InOrbit: telemetry, map, video, events, alerts, approve-to-drive.

## 4. Where OneMind is already stronger (checked against repo)
Checked on `docs/leap/STATUS.md` (2026-11-21 snapshot, not a full audit) and `docs/DECISIONS.md`; shipped means merged on main, not field-proven.
- **Signed read-only A/B OS with health-gated rollback** (STATUS: OS image BM0/BM1, RAUC, health gate, QEMU battery, merged #10; OS-UPDATER #15 merged). Of the peers we read, only balenaOS documents the same pattern (Auterion UNVERIFIED); Viam, Formant, ROS 2, Isaac ship none. Shipped means merged, not proven on a robot.
- **Gateway with human approval and audit chain** (STATUS: gateway v0 #9, owner-only approvals, ledger, audit chain; D-027/D-028; agent tokens can never approve). Viam's live MCP tools act without undo.
- **Scan-gated app pipeline plus Market** (STATUS: W2-GW/W2-PIPE merged; 60+ seed apps under `apps/`, including `modbus-adapter`, `opcua-adapter`, `can-adapter`, `bacnet-adapter`, `mosquitto`, `frigate`). No robotics peer we read advertises a scan-gated store (not exhaustively checked: UNVERIFIED).
- **Sovereign default** (no account, offline, open licence; locked decisions). Isaac needs an outbound asset host; Viam, Formant, InOrbit, Auterion lean on accounts/cloud.
- **Honest documentation of limits:** lesson 17 says robot support is a documented target, NOT RUN.

## 5. Where they are ahead of us (honest)
- **We have no robot support at all today.** STATUS lists CORE-ROBOT-1..3 (Jetson companion leaf, MAVLink missions, ROS 2 bridge) as `todo`, PLAN-E15 (robot in simulation) `parked`, E7 actuation lab `parked`. Founder rule: no robotics work until OneMind has a robot (2026-11-14).
- **ROS 2 is Ubuntu-first.** Debian Trixie is Tier 3 for Lyrical; Jetson needs NVIDIA's Ubuntu-based JetPack 7.2. D-007 already records the Jetson exception.
- **Flight software maturity:** PX4 (13.2k stars) and ArduPilot (16.5k) have years of flight hours; we have none.
- **AI on robots:** GR00T N1.7 runs at about 28 Hz on Thor; we ship no robot model.
- **Fleet UX:** Formant/Foxglove/InOrbit have teleop video and 3D views; we have a dashboard with nodes and approvals only.
- **Defence traction:** Auterion and Skydio hold government contracts and Blue UAS clearance; we have none.

## 6. Threat rating (0 = ignore, 5 = existential), with reasoning
| Competitor | Score | Why |
|---|---|---|
| ROS 2 / Open Robotics | 2 | Not a rival product, but its Ubuntu-first Tier 1 pulls robot builders off Debian; we host it rather than fight it. |
| NVIDIA Isaac | 3 | Owns the robot-AI path and hardware; our Debian base cannot be the Jetson host. A partner and a lock-in risk. |
| Viam | 3 | Closest "connect any robot" product with an MCP and agent story; AGPL and cloud reliance are our opening. |
| Formant | 2 | Strong operator screens, but closed, cloud, and no OS. |
| Foxglove | 1 | A tool we should interoperate with (MCAP), not a rival. |
| balena | 3 | Only peer with a real A/B robot-capable OS and fleet push; no AI, no approvals, no store. |
| InOrbit | 1 | Warehouse orchestration SaaS, little overlap. Details UNVERIFIED. |
| PX4 | 1 | Flight core we integrate with (BSD-3). |
| ArduPilot | 1 | Same, but GPL: use over MAVLink only. |
| Auterion | 3 | Closest commercial "OS for drones"; defence money; vendor-independent claim. Details thin. |
| DJI | 1 | Closed; US sales blocked for new models; indirect. |
| Skydio | 2 | Proves the offline-edition market; closed hardware. |
| Autoware | 1 | Vehicle stack, off our roadmap. |
| Unitree | 1 | Cheap humanoids that we might manage later; weak security is a risk we flag. |
| Boston Dynamics | 1 | Closed premium; integrate via SDK only after reading its proprietary SDK licence (above). |

## 7. How a sovereign OneMind box can host or integrate each
- **ROS 2 / Autoware:** run Ubuntu 26.04 user-space containers in k3s on the Debian host; a bridge app (CORE-ROBOT-3) maps topics to gateway capabilities, every actuating call behind human approval (D-027/D-028).
- **Isaac:** supported only on the `x86_64-efi-nvidia` board or a Jetson with vendor Ubuntu as an adopted "companion node" (lesson 17 path B); no claim to update NVIDIA's OS.
- **PX4/ArduPilot:** Jetson or Pi companion leaf speaking MAVLink; the box sends signed, expiring, target-bound missions; the flight controller keeps failsafes.
- **Viam / balena / Foxglove:** coexist as apps; use MCAP for recordings. Do not require their clouds.
- **DJI / Skydio / Unitree / Boston Dynamics:** only through the One Door integration contract (docs/roadmap/one-door.md) and each vendor's SDK; treat vendor clouds as untrusted.

## 8. What to watch next year
1. ROS 2 Debian support: does Trixie move above Tier 3, and does Canonical's snap push (core26) cement Ubuntu?
2. NVIDIA: Jetson price rises (July 2026 report), Isaac licences, any A/B or OTA image for Jetson.
3. Auterion: published AuterionOS update/signing model, Blue UAS and Pentagon production awards, any open-source release.
4. Viam: self-host option, rollback fix, MCP safety changes.
5. FCC/DJI case (Ninth Circuit) and the Blue UAS list; effect on hobby and farm drones.
6. Unitree/other humanoid vendors: patched BLE flaws, data-flow disclosures.
7. Open VLA models (GR00T successors) licence terms, and whether they run on a modest GPU box.
8. Formant/InOrbit funding or acquisitions; Foxglove open-source posture.

## 9. Gaps in this file (UNVERIFIED, do next)
Complaint threads for every product (forums/issues) were not collected today; DJI, Autoware, Unitree and Boston Dynamics were read through search snippets, repo metadata and one repo page only; InOrbit pricing/deployment unknown; Auterion update/signing model unknown. All Viam/Formant/Foxglove/balena detail not repeated above is in the 2026-11-11 files.

Fact-check 2026-12-07: 25 claims re-checked, 13 corrected.
