---
pr: pending
branch: Zeus-Delacruz/debian-sound-output-readback
---
The hub can read which kind of output the box's own screen plays through (speakers, headphones, a monitor, Bluetooth or other), its level and whether it is off (WO-91, the output only). Debian's PipeWire and WirePlumber do the sound as before; the screen's session looks every 3 seconds with Debian's pactl and leaves one small file beside the monitor list, and the hub believes it only when it is fresh and signed for the session that is live and unlocked now. When it cannot tell, it says why in one word. OneMind's own sink for streamed apps never counts as an output. GET /v1/system/sound is for the owner only and changes nothing; names, serial numbers and microphones are never read into it. The gateway's AppArmor profile gets one new line, to read that one file. Settings, Appearance says "Not connected yet" until its Sound page is built (WO-109).
