<!-- SPDX-License-Identifier: Apache-2.0 -->
# Debian package layers

The image build reads `os/boards/<board>/package-layers-debian` as a whitespace-separated list of layer names. Any board without a list uses `core diagnostics security firmware`. The main x86 hub and PC desktop use the same full package profile. The Raspberry Pi keeps its existing kiosk packages on the light-node profile.

| Layer | Package list and build policy |
| --- | --- |
| `core` | `debian-common.txt`, the architecture list, board essentials, and NetworkManager when the board selects it. Every board needs core. |
| `diagnostics` | `debian-diagnostics.txt` (Atlas-Base M1.1). |
| `security` | `debian-security.txt`, with USBGuard learning policy and the built-slot security-support report. |
| `rescue` | `debian-rescue.txt` for disk and archive recovery. |
| `knowledge` | `debian-knowledge.txt` for offline reading, scanning and PDFs. |
| `media` | `debian-media.txt`, plus `debian-media-pipewire.txt` where core or the board desktop already supplies PipeWire. |
| `developer` | `debian-developer.txt` for Git and shell tools. |
| `desktop` | The board's `packages-debian.txt` when it carries the `# layer: desktop` marker. Other board package lists supply core hardware or boot packages. |
| `firmware` | The existing board and architecture firmware resolver. The `FIRMWARE=no` build still excludes firmware. |

Selecting a layer adds its packages at image build time. APT resolves dependencies from the pinned Debian snapshot with Recommends disabled. The layer scripts keep newly added services off and compare enabled system and global user units before and after each Atlas package install.
