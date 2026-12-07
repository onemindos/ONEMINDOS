<!-- SPDX-License-Identifier: Apache-2.0 -->
# Robotics and drones on Debian 13 (catalog only)

Founder rule in force: robotics BUILD work is parked until OneMind has a robot (2026-11-14). This file is a shopping list and a map, not a work order. Every package name, version, size and section below comes from the shared Debian index (trixie, 2026-12-07) unless marked UNVERIFIED. Sizes are installed size of the named packages only, not their dependencies. Licences were read from Debian's own copyright files (sources.debian.org). This is research, not legal advice.

**Words used here.** *ROS* (Robot Operating System) is not an operating system: it is a toolbox and message bus that robot programs use to talk to each other. *CAN bus* is the wiring that cars, tractors and boats use for their controllers. *Modbus*, *OPC UA* and *S7* are the languages factory machines (PLCs, programmable logic controllers) speak. *Real-time kernel* is a Linux build that answers within a promised, short time. *MAVLink* is the language drones and their ground stations speak. *systemd-sysext* is how OneMind adds signed extra tools on top of the read-only image without changing it.

## (a) Answer first: what Debian 13 gives us natively here

1. **Field wiring tools: yes, complete and tiny.** CAN, GPIO, I2C, serial, Modbus, OPC UA, Siemens S7 and IEC 60870 are all in Debian `main`, all free software, a few MB in total.
2. **Robot software: only the old ROS 1.** Debian ships 69 `ros-*` and 28 `python3-ros*` packages, all ROS 1 (client library 1.17). There is no ROS 2 runtime (`rclcpp`, `python3-rclpy` are not in the index), no MoveIt, no Nav2, no Gazebo/gz, no Pinocchio, no Drake. ROS 1 "Noetic" reached end of life in 2025 (public ROS schedule; not from the index, UNVERIFIED here).
3. **Motion, collision and physics libraries: yes.** OMPL (path planning), KDL (arm maths), FCL and libccd (collision), Bullet, ODE, DART, and MuJoCo 2.2.2 (old) are in `main`.
4. **3D and cameras: strong.** PCL 1.15, Open3D 0.19, OctoMap, OpenCV 4.10, libcamera 0.4, v4l-utils, AprilTag, CloudCompare, COLMAP, Kinect/OpenNI drivers.
5. **Real-time kernel: yes, already used.** Debian's signed PREEMPT_RT kernel (6.12.117) is what our `x86_64-efi-rt` board installs. **Drones: almost nothing.** No PX4, ArduPilot, MAVSDK, QGroundControl or MAVProxy in any suite; `python3-pymavlink` exists only in Debian 14 (forky).

Debian-native-first verdict: use Debian for the wiring layer and the 3D/vision layer today. For the robot brain (ROS 2) and drones we must go outside Debian (container, vendor repo or source rebuild) and say why in the PR.

## (b) Add to the base image (small, universally useful)

None of these are in our x86_64-efi image today (checked against the "ours" list). Total of the nine below: **5.67 MB**. They make any OneMind box a usable bench for plugging in sensors, serial adapters, cameras and CAN dongles, which matters for Field/Home devices well before any robot exists.

| Package | Version | Component | Size MB | Licence (Debian copyright file) | What it gives a OneMind box |
|---|---|---|---|---|---|
| can-utils | 2023.03-1 | main | 0.71 | GPL-2 (some BSD-3-clause or GPL-2) | `candump`, `cansend`, `cangen`: see and test a CAN bus (vehicles, generators, batteries) through the kernel's SocketCAN |
| gpiod | 2.2.1-2+deb13u1 | main | 0.21 | GPL-2+ (library LGPL-2.1+) | Read and set GPIO pins from the command line (Pi 5, Jetson, industrial boards) |
| python3-libgpiod | 2.2.1-2+deb13u1 | main | 0.15 | LGPL-2.1+ | Same, for the Python gateway and adapters |
| i2c-tools | 4.4-2 | main | 0.31 | GPL-2+ | Scan and read I2C sensors (temperature, IMUs, power monitors) |
| python3-serial | 3.5-2 | main | 0.45 | Python-style permissive (Debian copyright file; upstream BSD-3 UNVERIFIED) | Talk to serial devices: GPS, radios, motor drivers, Arduino-class boards |
| picocom | 3.1-4 | main | 0.11 | GPL-2+ (BSD-2-clause part) | Minimal serial terminal to see what a device is saying (we have no serial terminal today) |
| mbpoll | 1.5.2-1 | main | 0.08 | GPL-3+ (third-party parts LGPL-3, CeCILL) | One-line Modbus read/write test against a PLC, meter or inverter |
| v4l-utils | 1.30.1-1 | main | 2.67 | GPL-2 and GPL-2+ (some BSD-3, Expat parts) | List and test USB cameras, capture cards and TV sticks (V4L2) |
| linuxptp | 4.2-1 | main | 0.99 | GPL-2.0+ | Microsecond-grade clock sync (PTP) for sensors and multi-box meshes; pairs with `chrony`, which we already ship |

Already in our image and relevant here: `gpsd`, `chrony`, `socat`, `usbutils`, `rtl-sdr`.

Not recommended for the base image: `ser2net` (opens serial ports to the network, a security decision for a kit), `minicom` (picocom is smaller).

## (c) Kits for this area

A kit is a named set of packages a user can add. Sizes are direct packages only (`q.py size`), so real downloads are larger.

| # | Kit | Packages | Size MB | Licences | Delivery |
|---|---|---|---|---|---|
| 1 | **Field Bus Bench** | can-utils, python3-can, libsocketcan2, gpiod, python3-libgpiod, i2c-tools, python3-serial, python3-smbus2, python3-spidev, mbpoll, python3-pymodbus, libmodbus5, picocom | 3.83 | GPL-2/3, LGPL-2.1/3, BSD-3, MIT (python-can is LGPL-3; libsocketcan GPL-2/LGPL-2.1+) | Base image (the (b) subset) plus the rest as an **offline pack** |
| 2 | **Robot Brain (ROS 1 + motion)** | ros-base, python3-rosbags, rviz, python3-tf2-ros, python3-pykdl, ros-robot-state-publisher, joint-state-publisher, liburdfdom-tools, libompl17, ompl-demos, liborocos-kdl1.5, libfcl0.7, libccd2, libbullet3.24t64, libode8t64, libmujoco2.2.2 | 31.20 | BSD-3 (ROS, OMPL, FCL; libccd is BSD-3 plus an LGPL-3 part), LGPL-2.1+ (KDL), Zlib/Apache-2.0/BSD/GPL-2+ mix (Bullet), BSD/LGPL mix (ODE), Apache-2.0 (MuJoCo), Apache-2.0 (rosbags) | **Signed tool pack (systemd-sysext)**; a robot's real runtime stays in an **app container** (see below) |
| 3 | **Eyes (cameras and 3D)** | v4l-utils, libcamera-tools, libcamera-ipa, gstreamer1.0-libcamera, python3-opencv, apriltag, zbar-tools, pcl-tools, python3-open3d, octomap-tools, octovis, libopenni2-0, libfreenect-bin | 62.67 | BSD-3/Apache-2.0 (OpenCV, Open3D mostly MIT/Apache), BSD-3 (PCL, with some BSL/CC-BY-SA data), BSD-2/MIT (AprilTag), ZBar UNVERIFIED (copyright file has no machine-readable licence fields), GPL-2/GPL-2+ with BSD parts (v4l-utils), libcamera UNVERIFIED, Apache-2.0/GPL-2 (libfreenect), Apache-2.0 with NVIDIA-licence parts (OpenNI2) | **Signed tool pack (systemd-sysext)** or app container |
| 4 | **Factory Floor (PLC + real-time)** | libopen62541-1.4-tools, libsnap7-1, liblib60870-2, mbpoll, python3-pymodbus, linuxptp, rt-tests, rtkit, linux-image-6.12.117+deb13-rt-amd64 (the real kernel image, 106.39 MB; `linux-image-rt-amd64` is only a 0.01 MB pointer to it), linuxcnc-uspace (86.59 MB) | 205.08 with the real kernel image (12.10 without the kernel and LinuxCNC) | MPL-2.0/Expat/BSD (open62541), LGPL-3.0+ (snap7), GPL-3 for the library itself; Expat only on test code and packaging (lib60870), BSD-3/MIT (pymodbus), GPL-2/3 (LinuxCNC, rt-tests, PTP) | Tools: **signed tool pack**. Kernel: **separate image profile** (`x86_64-efi-rt`, already exists). LinuxCNC: **offline pack** only |

Notes on the kits:
- **Kit 1** is the only one we should preinstall; it is what the existing `can-adapter`, `modbus-adapter` and `opcua-adapter` apps naturally pair with.
- **Kit 2** sizes are tiny because `ros-base` is a metapackage (0.01 MB); the real closure is bigger (UNVERIFIED, run `apt-get -s install` on the build worker). Package versions are ROS 1 (1.17.0 family); do not sell this as "ROS 2 support".
- **Kit 3**: `python3-open3d` and `pcl-tools` are the heavy parts (23.6 MB and 22.7 MB). `cloudcompare` (38 MB, GPL-2.0+/GPL-3+) and `colmap` (8.8 MB, contains an AGPL-3+ file, see (g)) are optional extras, not in the kit.
- **Kit 4**: the real-time kernel is its own board image because it replaces the kernel; it cannot be a sysext. Per-unit latency proof on hardware is still IMG-03 (#150).
- Optional **Kit 5 (not listed above, drone-ready, wait for Debian 14)**: python3-pymavlink 2.4.49-2 (41.31 MB, forky only), python3-cantools 45.2.0 (0.77 MB, forky only), python3-dronecan 1.0.27 (0.52 MB, forky only), libcanard0 (forky only).

## (d) Coming in Debian 14 (forky) or backports

Backports (trixie-backports) has **0** ROS or CAN/Modbus packages, but it DOES carry newer `libcamera-tools`/`libcamera-ipa` (0.7.1) and newer PREEMPT_RT kernels (6.16 to 7.0.x). Those two rows below can be had without waiting for forky; everything else below is forky only.

| Item | trixie | forky | Why it matters |
|---|---|---|---|
| python3-pymavlink | not present | 2.4.49-2+b1 (41.31 MB; LGPL-3+ with a MAVLink-output exception, plus many GPL-3.0+ files and Apache-2.0/BSD-3/GPL-2.0+ parts) | The only MAVLink library in Debian; drone adapter could use it natively |
| python3-cantools | not present | 45.2.0+ds-1 | Decode CAN signal databases (DBC); replaces hand-written decoding in `can-adapter` |
| python3-dronecan, libcanard0 | not present | 1.0.27, 0.2+git20250713 | DroneCAN (the CAN protocol drone parts use) |
| python3-serialx | not present | 1.15.1+dfsg-1 | New serial library with sync and async APIs |
| python3-filterpy | not present | 1.4.5-1 | Kalman filters for sensor fusion |
| Real-time kernel | 6.12.117-1 | linux-image-rt-amd64 7.3.6-1 (also in trixie-backports: 7.0.x) | Newer RT kernel |
| libcamera | 0.4.0-7 (trixie-backports: 0.7.1-1~bpo13+1) | 0.7.2-1 | Newer camera stack (better Pi 5 and new sensors) |
| libmodbus5 | 3.1.11-2 | 3.2.0-1 | Newer Modbus library |
| open62541 | 1.4.11.1-1 | 1.4.18-1 | Same major, bug fixes |
| ROS 1 | 69 `ros-*`, 28 `python3-ros*` | 37 `ros-*`, 26 `python3-ros*` | **Shrinking.** In forky, `rviz` and the `ros-base`/`ros-core`/`ros-desktop` metapackages are absent from our index, and `linuxcnc-uspace` is absent too (may be a temporary removal; check again before relying on it) |

Reading: Debian is **dropping ROS 1, not adding ROS 2 runtime**. Forky has ROS 2 build helpers (`ament-cmake*`, `python3-ament-*`, `python3-colcon-*`) but still no `rclcpp`/`rclpy`. Plan on ROS 2 arriving from outside Debian.

## (e) Not in Debian 13 (things people expect)

| Expected | Status in index | Native alternative or our path |
|---|---|---|
| ROS 2 (Humble/Jazzy) runtime | no `rclcpp`, `python3-rclpy`, `ros-humble*`, `ros-jazzy*` | **App container** from the official ROS 2 images (Apache-2.0) on k3s, with Debian as host; or OSRF/Open Robotics apt repo inside the container only (vendor repo). Keep the image itself Debian-native |
| MoveIt, Nav2, SLAM Toolbox, Cartographer, RTAB-Map | none | Container with ROS 2; or `libmrpt-*` (MRPT 2.14.7, mapping and SLAM, BSD-3) and `libgtsam4`, `libg2o0t64`, `libceres4t64` for a Debian-native start |
| Gazebo / gz-sim / Ignition | none (`gazebo9` is listed in the science-robotics blend but "not in trixie") | Container (Gazebo) later; `libode`/`libbullet`/`libdart` are the physics engines inside Debian. Name trap: see (f) |
| Webots, CoppeliaSim, Stage | none | Container or Flatpak later |
| MuJoCo current (3.x), `python3-mujoco` | only 2.2.2 libs, no Python binding | Container with pip wheel (Apache-2.0); 2.2.2 stays for C programs |
| PyBullet | none (`libbullet*` C++ only) | Container with pip |
| Pinocchio, Drake | none | Container |
| PX4, ArduPilot (+SITL), MAVProxy, MAVSDK, QGroundControl, mavlink-router, MAVROS | none in any suite | App container (MAVSDK/mavlink-router are small); QGroundControl as **Flatpak or AppImage** on a desktop kit; pymavlink from forky or pip |
| micro-ROS, Micro-XRCE-DDS, Zenoh | none (but `libfastdds3.1` 3.1.2 and `cyclonedds-tools` 0.10.5, the two DDS stacks ROS 2 uses, are in trixie) | Zenoh via container or Rust rebuild |
| Intel RealSense (`librealsense2`) | none | Vendor repo in a container; Kinect/PrimeSense via `libfreenect`, `libopenni2` is native |
| PLC runtime (OpenPLC), EtherCAT master (IgH), python OPC UA (`python3-opcua`/`asyncua`), `python3-snap7` | none | Container; `libopen62541` (C) and `libsnap7` (C) are native; our `opcua-adapter` app already runs in a container |
| `socketcand` (the CAN-over-network daemon our `can-adapter` expects) | none | The adapter's container already carries Python; either ship `socketcand` in that container (rebuild from source) or read SocketCAN directly with `python3-can` on the host |
| LiDAR vendor drivers (RPLIDAR, SICK, Velodyne, Ouster, Livox) | none | Vendor ROS drivers inside the ROS container |
| `libelas` (stereo matching) | present but **non-free** (20150630-1); licence text UNVERIFIED | Avoid; OpenCV's stereo matchers cover the need |
| PlatformIO | none | `arduino`, `avrdude`, `openocd`, `dfu-util`, `esptool`, `stlink-tools`, `python3-pyocd` are all in trixie `main` |

## (f) Name traps

| Looks like | Actually is |
|---|---|
| `ignition` (2.14.0) | A first-boot installer and config tool, NOT Gazebo Ignition |
| `orca` (in the science-robotics blend) | The Orca screen reader, not a robot tool |
| `ros-*` | **ROS 1** only. `python3-rosidl` and `ament-*` are ROS 2 build bits, not a runtime |
| `python3-rosettasciio` | Scientific file formats, matches `ros` by accident |
| `rtkit` | Realtime policy daemon (lets desktop audio get priority), not GNSS RTK. GNSS RTK is `rtklib` |
| `libdart*` vs `darts` / `dart-doc` | DART is a robot kinematics/physics library; `darts` is a C++ double-array template |
| `libcoin*` | Coin3D (3D graphics), unrelated to currency |
| `python3-canary` | Canary security cameras, not CAN bus. CAN is `python3-can` |
| `python3-devolo-plc-api` | Powerline network adapters, not programmable logic controllers |
| `hercules` | IBM mainframe emulator, not a robot |
| `libmujoco2.2.2` | MuJoCo physics 2.2.2 (old); package name carries the version |
| `stage` (no such package; nearest is `calligrastage`) | KDE Calligra Stage presentation program, not the Stage robot simulator, which is not in Debian |
| `eggdrop`, `gnome-robots`, `killbots`, `bobdude` | An IRC bot, two games and software for programming B-O-B-3 toy robots |
| `piper` (other areas) | Debian's `piper` is a mouse tool, not the speech engine |
| `libpcl-ros-*` vs `libpcl-*` | The first are ROS 1 bridges to the Point Cloud Library; the second is PCL itself |

## (g) Licence flags for this area

(Read from Debian copyright files; mixed-licence packages list their main licences, not every file.)

- **AGPL**: `colmap` 3.10-2 contains `src/thirdparty/LSD/*` under **AGPL-3+** (the rest is mainly BSD/MIT/GPL). Keep it out of kits we redistribute unless we separate it; offering it over a network could trigger AGPL duties for a combined service.
- **Non-free**: `libelas0`, `libelas-dev` (section non-free). None of the recommended packages are non-free.
- **GPL-3 only parts (copyleft strength)**: `mbpoll` (GPL-3+), `lib60870` (the whole library is **GPL-3**, only test code and packaging are Expat; do not link it into closed code), `linuxcnc` (GPL-3+/GPL-2), `ros-metapackages` (GPL-3.0+, only the empty metapackages), `rtkit` (GPL-3+/Expat). Fine as separate tools users run; matter only if we link them into our own gateway code.
- **LGPL**: `python-can` (LGPL-3), `libsnap7` (LGPL-3.0+), KDL (LGPL-2.1+), parts of `mrpt`, `g2o`, `octomap`, `libccd`. Dynamic linking is normally fine; do not copy their code into ours.
- **MPL-2.0**: parts of `open62541`, `mrpt`, Eigen. File-level copyleft, fine for our use.
- **Patent and codec**: `ros-theora-image-transport` and `ros-compressed-image-transport` are optional ROS 1 plugins (Theora codec, JPEG/PNG); none is in a kit. No patent-encumbered codec (H.264, H.265) is required by the kits above. UNVERIFIED: whether OpenCV and libcamera in Debian are built with H.264 paths; they rely on GStreamer or FFmpeg for that.
- **Research-only or odd terms**: `openni2` carries a "BSD-3-clause-NVIDIA-LICENSE" component and LibJPEG; `mrpt` lists an "rsa-license" (RSA MD5 code, permissive); `fastdds` lists "RSA-MD5". Read the files before shipping the kit.
- **Model and dataset terms**: `visp-images-data` (134 MB dataset) and `flightgear-data-*` (1.9 GB) are data, not code; skip from any kit.
- **Out-of-Debian things we named** (pip/containers): MuJoCo 3.x is Apache-2.0 (public project licence, UNVERIFIED here); PX4 and ArduPilot are BSD-3 and GPL-3 respectively (public project licences, UNVERIFIED here) and ArduPilot's GPL-3 matters if it is linked rather than run as a separate process.
- **Name check**: `linux` kernel source is GPL-2 (with some GPL-2 or BSD-2, LGPL-2.1, Xen-interface); the RT kernel inherits this.

## (h) How it plugs into OneMind

| Piece | Existing OneMind feature it joins | Front-end it needs |
|---|---|---|
| Field Bus Bench (Kit 1) | The four field adapter apps `can-adapter`, `modbus-adapter`, `opcua-adapter`, `bacnet-adapter` (read-only, publish on NATS `tel.<node>-<device>.<class>.<metric>`, status page on port 8080); Lane J "one door" (J1 contract, J5 first adapters incl. MAVLink) | A **Devices > Ports** screen: list serial/CAN/I2C/camera devices the kernel sees, a "test this port" button (read-only), and a pairing wizard that creates an adapter app. Honest empty state: "No CAN adapter plugged in" |
| Eyes (Kit 3) | `frigate` app (cameras), OneMap (3D overlays later), phone twin | Camera picker and live preview tile; a point-cloud viewer is a later Work screen, not needed now |
| Robot Brain (Kit 2) | Fabric node + gateway capability gateway: robots join as nodes, never as free SSH links. Raw ROS/DDS control graph stays on the vehicle; selected telemetry crosses an adapter (lesson 17, RC1-RC7) | Robot page with: identity, battery, position on OneMap, freshness label, a mandatory **Stop** button (J1), and an **Approve this mission** sheet showing exact plan, geofence, expiry and plan hash; AI proposes, a person approves each physical action |
| Real-time kernel (Kit 4) | Existing `x86_64-efi-rt` board, TuneD `realtime` profile, `make realtime` check, RAUC compatible string `onemind-x86_64-efi-rt` | Update screen shows "Real-time image" badge and its separate update channel; no new control |
| Factory Floor tools | Industrial tier (RHEL-family bootc in year 2 per D-007; Debian RT meanwhile); Market adapters | Read-only machine tiles; any write to a PLC is an `actuate` action behind approval |
| Signed tool packs | systemd-sysext guard (socket E3, signed host extensions only, `--image-policy=root=signed+absent:usr=signed+absent`) | **Tool Packs** screen in Settings: installed pack, signer, size, "remove"; works offline from the USB/offline pack |
| Package manager for all of this | `docs/DECISIONS.md` plugin sockets E1-E10, RAUC A/B, Market | One "Packs and Apps" list showing source (Debian / vendor / container), licence badge (free / copyleft / non-free) and rollback |

## (i) Five ordered next steps

1. **Put the nine (b) packages in the base image list** (one PR, `os/rootfs/packages/debian-common.txt`), with a licence note, and add them to the first-boot package-list check. Cost 5.7 MB. No robotics work needed.
2. **Settle the `can-adapter` / `socketcand` gap**: Debian has no `socketcand`. Decide: host reads SocketCAN with `python3-can` (native) or the adapter container carries `socketcand` (rebuild). Founder rule says Debian-native first, so prefer `python3-can`; write the reason in the PR.
3. **Build Kit 1 and Kit 3 as signed sysext tool packs** to prove the delivery path (E3 guard) with real packages; measure real closure sizes on the Linux build worker with `apt-get -s install`.
4. **Write the ROS 2 / Gazebo / MAVLink plan as app containers** (not Debian): choose images, licence-check them (Apache-2.0 / BSD-3), and map them to Lane J reference adapters J5 (MAVLink first). Catalog and design only until a robot exists.
5. **Recheck on Debian 14 freeze and when a robot arrives**: forky's ROS 1 shrinkage, `python3-pymavlink`, `python3-cantools`, the newer RT kernel and libcamera 0.7. Then decide whether Kit 5 (drone-ready) and a Debian-native Kit 2 are worth shipping.

Checked against the Debian 13 index: 107 packages checked, 12 corrected.
