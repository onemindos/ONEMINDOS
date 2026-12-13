---
pr: pending
branch: Zeus-Delacruz/2347-worker-screen
---
A worker or leaf box's own monitor can show a OneMind-style screen instead of plain console text (#2347): the box's name, its address, its hub and the live state (waiting for approval with the match code to compare in Approvals, connected, or hub unreachable), with the next steps, refreshed every two seconds. A small read-only page server answers on loopback only and only on workers and leaves; the PC launcher opens it in the single-window kiosk, never the hub's desktop. The text screen stays the fallback.
