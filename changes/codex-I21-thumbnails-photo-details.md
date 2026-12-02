---
pr: pending
branch: codex/I21-thumbnails-photo-details
---
Thumbnails and photo details are in the base image (libvips-tools, mediainfo and exiftool, installed without Recommends). The gateway never runs them: each job is started by the private onemind-media socket as onemind-media@.service, with no network, no /data, a private /tmp and memory, task and time limits. New routes make a JPEG thumbnail and read the taken date, camera and GPS of a photo or the length and codecs of a video, for Files and for Photos, and a Photos pins route lists located photos for OneMap. A photo shared with someone outside the house goes out as a copy with its location removed, and the share fails rather than serve the original if that cannot be done. Tests use a fixture JPEG with GPS and a small MP4 against a fake of the socket; the real tools are not run on the Mac.
