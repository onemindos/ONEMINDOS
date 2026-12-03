---
pr: pending
branch: ma/fr5-update-mirrors-1295
---
The update client can read a channel from an ordered list of mirrors (`mirrors = ...` in update.conf; each entry is an https URL, a loopback http URL, or an absolute directory such as a USB stick or LAN share, with `mirror_timeout` per host). It tries them in order and moves on when one is unreachable, slow, serves metadata TUF refuses, or lacks the bundle; every file is still verified by TUF and the signed hashes, so a mirror is never trusted. The mirror that served the last check or download is recorded in the update status and shown with the mirror list by `onemind update status`. With no `mirrors` key behaviour is unchanged (the single `url`). Refs #1295.
