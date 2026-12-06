---
pr: pending
branch: alpha/lab-live-loop
---
Lab live loop (founder request 2026-12-06): the dashboard dev server can run against a real box with ONEMIND_DEV_HUB=https://box, trusting only that box's CA pinned once by npm run dev:hub-pin (TLS checks stay on, insecure only as an explicit flag, Origin rewritten only for the dev page's own websockets, no gateway check relaxed). scripts/lab-dev.sh sync, status and undo run this checkout's gateway and onemindd/onemind on a lab box through runtime systemd drop-ins in /run, and refuse unless the host is in the founder's allow-list file and the box carries the hand-made /data/onemind/lab-ring marker. mobile/scripts/dev-on-phone.sh runs the phone app with fast refresh as a separate OneMind Dev app (com.onemindos.mobile.dev) so the real app paired with the live box is never replaced. How-to in docs/learning/lab-live-loop.md.
