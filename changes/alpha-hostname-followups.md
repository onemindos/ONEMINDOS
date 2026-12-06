---
pr: pending
branch: alpha/hostname-followups
---
Follow-ups to every box having its own name (#1719): a whole-box restore on the OneMind image now takes the backed-up box's name and Kubernetes node instead of refusing a factory-reset or replacement box with a different onemind-xxxxxx name. The desktop app saves the box's own .local name as its home address and keeps the LAN IP only as a fallback (still checking the pinned box CA), so a DHCP change no longer loses the box and passkey approvals open on a name, not an IP. The phone finds a box whose IP changed at its other saved addresses when the app starts. Each box's certificate is now named after the box, the box announces itself to the desktop app's network search by its own name, and the dashboard no longer points at onemind.local.
