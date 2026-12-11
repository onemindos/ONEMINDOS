<!-- SPDX-License-Identifier: Apache-2.0 -->
# Home Automation using Free Software

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=C7MTqWGcogk |
| Event and speaker | DebConf23 (named in the archive link of the transcript header); speaker introduced as Abbas Abhinav, founder of Deeproot Linux |
| Length | 46 min |
| Area | other |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — useful as a story about owning devices, but it is about smart plugs and lights, not about Debian system building |

## The answer first
This is a hands-on demo of freeing cheap smart lights and switches from their makers' cloud. It gives OneMind a clear "why" for local-first control, and a short list of tools to test against. It gives almost nothing for the image, boot or update work.

## What the talk says
- [06:30] Most smart devices only work through the maker's server and a phone app. Even when you stand next to the light, the command goes out to the internet and back.
- [08:00] The apps ask for phone number, email, location and Wi-Fi password. The speaker captured the router's traffic with Wireshark. The servers were not all in India, and one packet showed his Wi-Fi details in plain text.
- [15:00] His fix has three steps: own the network, own the device firmware, own the control app.
- [15:30] Step one: put OpenWrt (free router firmware) on the router. This gives root access to watch traffic and a clean list of every device.
- [19:50] Step two: flash Tasmota (free firmware for cheap Wi-Fi chips) onto the devices. A "template" tells the same firmware which pin does what. The Tasmota database tells you which products are easy to flash before you buy.
- [32:00] Flashing usually means soldering four wires to pins the maker left on the board. When the chip cannot be flashed, he swapped in his own small chip.
- [39:20] Step three: Home Assistant (free home control app) runs the dashboards and rules. He links it to OpenWrt so the phone joining Wi-Fi means "I am home" and lights switch on. It also logs power use over time.
- [42:20] Home Assistant has hundreds of integrations, including reading a UPS (battery backup) so lights can react to a power cut. He tried a Matrix chat bot to switch lights, but sending messages to a room was not working in the demo.
- [44:50] On warranty: makers give none once you open and flash a device, and the speaker says expecting support after that is not reasonable.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Treat "works with no internet" as a hard rule for any device kit we ship | Adapt | Market kits, k3s apps | Matches our local-first promise; the talk shows what goes wrong otherwise |
| Consider a Home Assistant kit (our note: Debian has no native Home Assistant package, so it would be a container app) | Watch | Market kit | Many home owners want it; low cost to offer as a signed kit |
| Use the Matrix-bot idea only through the capability gateway | Adapt | Capability gateway | (our note) AI or chat commands that switch real devices must wait for human approval |
| Flashing hardware and soldering | Not for us | none | (our note) Outside an OS project |

## Debian packages, tools and commands named
- OpenWrt (router firmware, not Debian)
- Tasmota (device firmware)
- Home Assistant and its Android app (from F-Droid)
- Wireshark and tcpdump (traffic capture over SSH)
- Modbus over RS-485 (wiring protocol for the power-meter switches)
- Matrix (chat server, bot account)
- ESP8266 and ESP32 chips; Sonoff devices

## One line from the talk
"Our sense of ownership of devices stems from our ability to control them."
