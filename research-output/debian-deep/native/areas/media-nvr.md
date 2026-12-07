<!-- SPDX-License-Identifier: Apache-2.0 -->
# Media, cameras and communications on Debian 13 (native-first map)

Area: codecs, ffmpeg/GStreamer, PipeWire audio, cameras and recorders (NVR = network video recorder), media servers and players, photos, voice/chat servers (SIP, XMPP, IRC, Mumble), video calls, screen sharing.
Evidence: Debian 13 "trixie" index (plus trixie-backports and forky), queried 2026-12-07. Sizes are Installed-Size of the named packages only, NOT their dependencies (a metapackage can show 0.1 MB while its real parts are 30+ MB; see Name traps). Licences come from the `debian/copyright` file of each source package (sources.debian.org). This is research, not legal advice (said once, here). Anything not checked is marked UNVERIFIED.

**Words used here.** *Codec*: the recipe that squeezes video or audio into a file (H.264, AV1, Opus). *Patent-encumbered*: free to read the code, but a patent owner may still want a fee to use the recipe. *RTSP*: the language most IP cameras use to hand out their video. *SFU* (selective forwarding unit): the server that makes a many-person video call work. *TURN*: a relay that links two callers who cannot reach each other directly (we already ship it as `coturn`). *systemd-sysext*: how OneMind adds a signed extra tool pack on top of the read-only image without changing it.

## (a) Answer first: what Debian 13 gives us natively here

1. **The plumbing is complete and free (all `main`):** FFmpeg 7.1 and GStreamer 1.26 (every codec Debian will ship), PipeWire 1.4 (audio and screen capture), V4L2/libcamera camera tools, and RTSP/SRT/RTMP streaming pieces.
2. **Players, music and home-theatre servers are all there:** `mpv`, `vlc`, `kodi`, `mpd`, plus UPnP/DLNA servers (`gerbera`, `minidlna`), AirPlay audio (`shairport-sync`) and multi-room audio (`snapserver`).
3. **Voice and chat servers are there, minus Matrix:** XMPP (`prosody`, `ejabberd`), IRC (`ergochat`, `ngircd`, `inspircd`), SIP (`kamailio`, `baresip`, `linphone-cli`), voice rooms (`mumble-server`) and TURN (`coturn`, already in our image). No Matrix server, no Jitsi, no Asterisk or FreeSWITCH PBX.
4. **Camera recorders: only the older generation.** `motion` and `zoneminder` are in Debian. The modern ones are not: **Frigate, go2rtc, MediaMTX, Shinobi are absent from every suite.** Same for **Jellyfin, Navidrome, PhotoPrism, Immich server** (Immich has only a client, `immich-go`, in Debian 14). We already package those as apps in `apps/` (containers), which is the right path.
5. **Our image today ships almost none of it:** from this area it has only `pipewire`, `pipewire-bin`, `pipewire-pulse`, `wireplumber`, `coturn`, `mediainfo`, `ffmpegthumbnailer`, `libimage-exiftool-perl`, `bluez`, `avahi-*`, `cups*`. There is no `ffmpeg`, no `v4l-utils`, no GStreamer, no ALSA tools on the base image.

Debian-native-first verdict: put a small codec and capture bundle in the base image, offer four kits as signed tool packs or offline packs, and keep the big apps (Frigate, Jellyfin, Immich, Matrix, Jitsi) as containers, saying so in each PR.

## (b) Add to the base image (small, universally useful)

None is in the "ours" list today. Total of the 11 rows: **25.40 MB** direct (real closure larger: `libavcodec61` alone is 16.22 MB; run `apt-get -s install` on the build worker, UNVERIFIED). Recommends are off in our image, so codecs and plugins must be named.

| Package | Version | Comp. | Size MB | Licence | What it gives a OneMind box |
|---|---|---|---|---|---|
| ffmpeg | 7:7.1.5-0+deb13u1 | main | 2.62 | Source is mostly LGPL-2.1+ with optional GPL-2+ parts; Debian's copyright file says its default binaries are GPL-2+ (links x264 and x265), so treat the binary as GPL | Convert, trim, thumbnail and stream any audio or video; the one tool every app and script assumes |
| v4l-utils | 1.30.1-1 | main | 2.67 | GPL-2 / LGPL-2.1+ | List and test USB cameras and capture cards (`v4l2-ctl`) |
| alsa-utils | 1.2.14-1 | main | 2.61 | GPL-2 (LGPL-2+ parts) | `aplay`, `arecord`, `alsamixer`: prove the speakers and microphone work before blaming software |
| pipewire-alsa | 1.4.2-1 | main | 0.19 | MIT / LGPL-2.1+ (pipewire source) | Lets plain ALSA programs share sound through PipeWire |
| gstreamer1.0-tools | 1.26.2-2 | main | 0.31 | LGPL-2+ | `gst-launch-1.0`, `gst-inspect-1.0`: build and debug any camera or stream pipeline |
| gstreamer1.0-plugins-base | 1.26.2-1+deb13u2 | main | 2.54 | LGPL-2+ (some BSD/MIT) | Core GStreamer elements (the starting kit) |
| gstreamer1.0-plugins-good | 1.26.2-1+deb13u2 | main | 7.95 | LGPL-2+ (some GPL-2+) | Common formats, RTP, V4L2 capture, Matroska, MP4 |
| gstreamer1.0-pipewire | 1.4.2-1 | main | 0.25 | MIT / LGPL-2.1+ | Grab screen and camera frames from PipeWire (screen share, kiosk recording) |
| libheif1 | 1.23.6-2~deb13u1 | main | 2.65 | LGPL-3+ (tools GPL-3+) | Open iPhone/Android HEIC and AVIF photos (UNVERIFIED that the Photos screen needs it) |
| gphoto2 | 2.5.28-3 | main | 0.92 | GPL-2+ / LGPL-2+ | Pull photos off a plugged-in camera |
| libgphoto2-6t64 | 2.5.31-4 | main | 2.69 | LGPL-2+ (some GPL-2+ parts; checked in Debian's copyright file) | The camera driver library behind gphoto2 |

Already in our image and relevant: `pipewire`, `pipewire-bin`, `pipewire-pulse`, `wireplumber`, `coturn`, `mediainfo`, `ffmpegthumbnailer`, `libimage-exiftool-perl`, `libvips-tools`.
Not for the base image: `gstreamer1.0-plugins-bad` (11.70 MB, mixed LGPL/GPL-3+, pulls many libraries; keep in a kit), `gstreamer1.0-plugins-ugly` (0.74 MB, the patent-heavy set), `v4l2loopback-dkms` (needs compiling kernel code; a read-only signed image cannot build it).

## (c) Kits for this area

A kit is a named set of packages a user can add. Sizes are direct packages from `q.py size`.

| # | Kit | Packages | Size MB | Licences | Delivery |
|---|---|---|---|---|---|
| 1 | **Eyes: Cameras and Capture** | v4l-utils, libcamera-tools, libcamera-ipa, gstreamer1.0-libcamera, gstreamer1.0-rtsp, gstreamer1.0-tools, python3-gst-1.0, ustreamer, fswebcam, gphoto2, libgphoto2-6t64, motion, ffmpeg, srt-tools, libnginx-mod-rtmp | 18.42 | GPL-2/GPL-2+ (motion, v4l-utils), GPL-2/GPL-3 (ustreamer), LGPL-2+ (gphoto, GStreamer), BSD-2 (nginx RTMP module), MPL-2.0 / BSD-3 / Zlib (SRT) | **Signed tool pack (sysext)**; the (b) rows are already in base. Optional extra: `zoneminder` (+38.77 MB, GPL-2+ with Apache-2.0, BSL-1.0 and MIT parts; needs a web server and a database, so run it as an **app container built from Debian source**, not a sysext). For a modern recorder use the existing **Frigate app container** (MIT, our `apps/frigate`) |
| 2 | **Media Room** | mpv, vlc-bin, vlc-plugin-base, mpd, ncmpc, gerbera, gmediarender, shairport-sync, snapserver, snapclient, mediainfo, mkvtoolnix, ffmpegthumbnailer, icecast2 | 63.65 | GPL-2+ (mpv, vlc, mpd, gerbera is GPL-2.0-only, icecast GPL-2+), MIT (shairport-sync), GPL-3+ (snapcast), GPL-2+/LGPL-2.1 (mkvtoolnix) | **Signed tool pack (sysext)** for the daemons (mpd, gerbera, snapserver, shairport-sync). Optional **Kodi** (kodi 0.10 + kodi-bin 33.34 + kodi-data 36.66 = 70.10 MB, GPL-2+ mostly): offline pack, or Flatpak, as it is a full-screen app. Big libraries (Jellyfin, Navidrome) stay **app containers** (already in `apps/`) |
| 3 | **Talk and Share** | prosody, prosody-modules, mumble-server, ergochat, baresip-core, linphone-cli, wayvnc, waypipe, xdg-desktop-portal-wlr, freerdp3-wayland, remmina | 23.13 | MIT (prosody, with a GPL-2.0 file), BSD-3 (mumble, baresip mostly), MIT (ergochat), GPL-2+/GPL-3+ (linphone), GPL-2+ with SSL exception and Apache-2.0 parts (remmina), Apache-2.0 (freerdp3), ISC (wayvnc), MIT (waypipe) | **Signed tool pack (sysext)** for the servers; coturn is already in the base. Desktop chat clients `dino-im` + `nheko` (25.21 MB, GPL-3+ / Expat, both fine) go in an **offline pack** or Flatpak. Alternative to prosody: `ejabberd` (12.27 MB, GPL-2+ with OpenSSL exception, EPL-1.1 parts; also brings an MQTT broker and SIP) |
| 4 | **Studio: Audio and Photos** | pipewire-jack, pipewire-alsa, alsa-utils, sox, qjackctl, ardour, audacity, darktable, rawtherapee, libraw23t64, libheif1, gphoto2 | 171.85 | GPL-2+/GPL-3+ (ardour), GPL-3+ (darktable 5.0.1 and rawtherapee, checked), GPL-2+/CC-BY-3.0 (audacity), LGPL (JACK bridge, sox is GPL-2+) | **Offline pack or Flatpak**, never base: ardour (71.71 MB) and darktable (32.64 MB) are heavy and only useful with a screen. Robotics note: `libcamera` + `gstreamer1.0-libcamera` in kit 1 are the Pi/robot camera path; robot BUILD work stays parked |

Notes:
- Kit sizes are small partly because several Debian names are shells (see Name traps). Real downloads are bigger.
- Kit 1 is the one with a clear user story: plug in any camera, see it, record motion, alert. Kit 3 is the "family and crew talk offline" story.
- `digikam` (4:8.6.0-1) and `shotwell` (6.17 MB, 0.32.10-1) exist for photo management but are desktop apps; Immich or PhotoPrism (both AGPL-3.0, containers) are the browser-based answer. digikam licence was not readable from Debian's copyright file: UNVERIFIED.

## (d) Coming in Debian 14 (forky) or backports

| Item | trixie | Newer | Why it matters |
|---|---|---|---|
| ffmpeg | 7:7.1.5 | forky 7:9.1-3 | New codecs and hardware paths; no backport, so a rebuild or wait |
| pipewire | 1.4.2 | backports 1.6.9-2, forky 1.6.12 | Better camera and screen-share handling; backports can be used now |
| wireplumber | 0.5.8 | backports 0.5.12, forky 0.5.19 | Goes with PipeWire |
| libcamera-tools | 0.4.0-7 | backports 0.7.1, forky 0.7.2 | Support for newer Pi 5 and USB/MIPI sensors |
| mpv | 0.40.0 | forky 0.42.0 | Player bug fixes |
| prosody | 13.0.1 | backports and forky 13.0.8 | Security fixes for the chat server |
| ejabberd | 24.12 | backports 26.07 | Same |
| darktable | 5.0.1 | backports 5.4.1 | New camera support |
| coturn | 4.6.1 | forky 4.18.0 | Big version jump for our Calls relay; test before moving |
| obs-studio | 30.2.3 | forky 32.2.2 | Streaming and recording |
| janus (WebRTC SFU) | absent | forky 1.4.1+ds-4 | The only many-person video-call server Debian has; arrives in 14 |
| immich-go | absent | forky 0.32.0-1 | Importer for Immich (client only) |
| zoneminder / motion / kodi / gerbera | 1.36.35 / 4.7.0 / 21.2 / 2.4.1 | forky 1.36.37 / 4.7.1 / 21.3 / 3.3.0 | Small updates; gerbera 3 is a major jump |

Reading: trixie-backports in this area holds the pipewire and wireplumber families (pipewire-alsa, pipewire-jack, gstreamer1.0-pipewire and others at 1.6.9 / 0.5.12), the libcamera family (libcamera-tools, libcamera-ipa, gstreamer1.0-libcamera at 0.7.1), darktable, prosody, ejabberd and icecast2 (2.5.0). Everything else waits for Debian 14 or we rebuild Debian's source.

## (e) Not in Debian 13 (what people expect)

| Expected | Status | Native alternative or our path |
|---|---|---|
| Frigate (AI camera recorder) | absent everywhere; app exists in `apps/frigate` (MIT, tier set by CI) | Container (already planned). Native fallback: `motion` + `gstreamer1.0-rtsp` for motion-only recording |
| go2rtc, MediaMTX (camera stream relay) | absent (only `python3-go2rtc-client`) | `gstreamer1.0-rtsp` + `libgstrtspserver-1.0-0`, `srt-tools`, `libnginx-mod-rtmp`, `python3-aiortc` (WebRTC library) or a container |
| Jellyfin, Navidrome (media libraries) | absent; apps in `apps/` (GPL-2.0, GPL-3.0) | Container. Native fallback: `gerbera`, `minidlna`, `mpd`, `kodi` |
| Immich, PhotoPrism (photo cloud) | absent; apps in `apps/` (both AGPL-3.0, see (g)) | Container. Native fallback: `digikam`, `shotwell` (desktop) or `libvips-tools` + `exiftool` for scripts |
| Matrix server and clients (Synapse, Dendrite, Conduit, Element) | absent; `matrix-synapse`, `dendrite`, `element-desktop` not in any suite. Debian does have clients `nheko`, `neochat`, `gomuks` and `python3-matrix-nio` | Container for the server (licence UNVERIFIED, check upstream before choosing) or use XMPP natively (`prosody`) |
| Jitsi Meet, LiveKit (video-call servers) | absent (only forky `janus`) | Container (Jitsi licence UNVERIFIED) or Janus from Debian 14; calls between two people already work with our `coturn` Calls relay |
| Asterisk, FreeSWITCH, OpenSIPS (phone systems) | absent (only Asterisk sound files) | `kamailio` (SIP router) + `baresip`; or container |
| Signal Desktop, Jami, Plex, Emby, Sunshine, Moonlight, TVHeadend | absent | Not wanted (closed or account-bound) or use `gnome-remote-desktop` (RDP over PipeWire), `wayvnc`; TV: `dvblast` and `kodi-pvr-hts` exist, TVHeadend itself does not |
| PeerTube, Owncast, Mastodon (hosting) | absent (client libraries only) | Out of scope for a home box |

## (f) Name traps

| Name | What it really is |
|---|---|
| `ergo` | Quantum chemistry program (section science). The IRC server is **`ergochat`** (2.15.0, Go) |
| `synapse` | A semantic file launcher, not the Matrix server |
| `murmur` | Does not exist; the Mumble server is **`mumble-server`** (client: `mumble`) |
| `jami`, `conduit`, `plex` | `jami` has no package; `conduit` returns only OCaml/Haskell libraries; `plex` matches font names |
| `kodi` (0.10 MB), `digikam` (0.30 MB), `vlc` (0.20 MB), `pipewire` (0.13 MB), `imagemagick` (0.09 MB), `baresip` (0.04 MB), `weechat` (0.10 MB) | Shells that only pull other packages. Real sizes: `kodi-bin` 33.34 + `kodi-data` 36.66, `vlc-plugin-base` 13.10, `baresip-core` 2.20 |
| `ffmpeg` (2.62 MB) | Only the command-line tools; the codecs are `libavcodec61` (16.22 MB) and friends |
| `libavcodec-extra` | A 0.09 MB metapackage, not extra codecs |
| `linphone` | Not packaged; only `linphone-cli` (command-line) and the libraries |
| `immich-go` | A client for an Immich server, not Immich |
| `libopenh264-cisco8` | Contrib shell for Cisco's H.264 library, not the free `libopenh264-8` |
| `motion` | Video motion detector. There are unrelated "motion" names in animation packages |
| `hydrogen` | A drum machine, not hydrogen the gas (the audio kit would pick it up by mistake) |

## (g) Licence flags for this area

- **Patents:** H.264 (`libx264-164`, `libopenh264-8`), H.265 (`libx265-215`, `libde265-0`), AAC, MPEG-2 and MP3 are open-source code but patent-encumbered. Debian ships them (they are in `main`), so Debian does not treat patents as a bar; a product sold in some countries may. Decide a policy before selling a box. AV1 (`libaom3`, `libdav1d7`, `svt-av1`, `rav1e`), Opus, VP9 and FLAC are designed to be royalty-free (UNVERIFIED patent status from my own knowledge, not from the index).
- **x264/x265 are GPL-2+**, and Debian's `libavcodec61` depends on both, so the shipped FFmpeg is GPL as a whole. Fine for a GPL/Apache product mix as long as we do not link it into closed code; keep ffmpeg as a separate program (what we do now).
- **non-free / contrib:** `libfdk-aac-dev` (2.43 MB, non-free, the best AAC encoder), `intel-media-va-driver-non-free` (39.51 MB, non-free), `i965-va-driver-shaders` (non-free) and `libopenh264-cisco8` (contrib, installs Cisco's binary; mechanism UNVERIFIED). Avoid all four in the base; Intel hardware video decode works with the free `intel-media-va-driver` (17.33 MB).
- **AGPL-3.0:** `gomuks` (AGPL-3+ in Debian's file; do not put in the default kit), Immich and PhotoPrism (our app manifests say AGPL-3.0). AGPL on a network service means offering the source to its users; fine when run unmodified in a container and shown in the app's notice.
- **GPL with OpenSSL exception:** `ejabberd` (GPL-2+), `kamailio` (GPL-2). Fine; keep the exception text in the notices.
- **Mixed copyright files:** ZoneMinder, VLC, Kodi and the GStreamer sets carry many small licences (CC-BY-SA data, BSL, Apache-1.0 in one Kamailio file). Ship Debian's `copyright` files in the notices screen.
- **Models:** Frigate's detection model files and any wake-word or face models are a separate licence question (UNVERIFIED, not checked here); the "research only" risk lives there, not in the Debian packages.
- **Fully free and simple:** mpv (GPL-2+), mpd (BSD-2/GPL-2+), mumble (BSD-3), coturn (BSD-3 with GPL-3+ parts), ergochat (MIT/BSD), prosody (MIT), shairport-sync (MIT), wireplumber (MIT), PipeWire (MIT/LGPL).

## (h) How it plugs into OneMind

| Piece | Existing OneMind feature it uses | Front-end screen or control it needs |
|---|---|---|
| coturn (Calls relay) | `onemind-turn.service`, `onemind_turn.py`, port 3479; the gateway refuses non-relay call setups (`docs/learning/lane-f-calls-relay.md`) | Call button and "who is on this box" list (UNVERIFIED which dashboard screen holds it); no change to coturn |
| Cameras, Frigate, motion, GStreamer RTSP | Hidden `cameras` screen (`dashboard/src/screens/cameras`), Frigate app (`apps/frigate`, video-wall recorder MKT-NVR-01) | Live wall, "add a camera by address", retention and storage meter, motion alerts into the Alerts screen; a motion-to-`mosquitto` bridge for Automation rules |
| PTZ (move a camera) | The capability gateway | Physical movement needs human approval; AI may only view, never steer, without a tap |
| ffmpeg, libheif, exiftool | `photos` screen, Files thumbnails, Immich/PhotoPrism apps | A "codecs and patent notice" line in About; HEIC/AVIF just work |
| Media Room (mpd, gerbera, shairport, snapserver, kodi) | Library screen, Jellyfin/Navidrome apps, kiosk display (`onemind-kiosk`), `oneradio` screen | "Play on" picker: this box's speakers, a TV (DLNA), an AirPlay speaker, a Snapcast room |
| PipeWire, wayvnc, RDP, portals | Kiosk screen, `display` screen, desktop sessions | A "Share my screen / let someone help" toggle with an approval prompt and a visible "being viewed" banner |
| prosody, mumble-server, ergochat, baresip | `mosquitto`, identity and Family accounts, `tak` and mesh screens (offline team chat) | "Rooms and phone" screen: accounts created from OneMind identities, one QR to join, per-person on/off |

All of it follows the rules already in force: listening ports need the gateway's approval path (opening a port is a never-with-password-alone action in `docs/DECISIONS.md`), nothing leaves the box by default, and the box works offline.

## (i) 5 ordered next steps

1. **Land the base bundle (b)** (ffmpeg, v4l-utils, alsa-utils, GStreamer base/good/tools/pipewire, libheif1, gphoto2): one PR adding the names to `os/rootfs/packages/debian-common.txt`, with a `apt-get -s install` closure check on the build worker and the image-size delta in the PR. Why: today nothing else on the box can convert or probe media.
2. **Founder decision on codecs and patents:** keep Debian's GPL ffmpeg, ban the four non-free or contrib packages in (g), and write a one-line notice. Needed before any product is sold; I flag it, Zeus decides.
3. **Build Kit 1 (Eyes) as a signed sysext and wire the Cameras screen** to a "test this USB camera" and "add this RTSP camera" flow; keep Frigate as the recorder container and `motion` as the no-AI fallback. Lab ring first (R530 VM), then live ring. Robotics camera work stays parked.
4. **Build Kit 3 (Talk and Share):** pick prosody (default) vs ejabberd, add mumble-server and baresip, create accounts from OneMind identities, and decide Matrix: container (check Synapse/Conduit licences first, UNVERIFIED here) or skip because XMPP covers it.
5. **Build Kit 2 (Media Room) and wire the "Play on" picker;** then re-check Debian 14 and backports (pipewire 1.6, libcamera 0.7, janus 1.4) before the first signed release, since Janus would give us group video calls natively.

Codex agents can claim steps 1, 3 and 5; each needs the usual tests, a `changes/` fragment and the Opus review.

Checked against the Debian 13 index: 120 packages checked, 12 corrected.
