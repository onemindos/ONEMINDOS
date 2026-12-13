---
pr: pending
branch: Zeus-Delacruz/apps-rescan-2026-12-13
---
Fresh app scan records for 44 of the 70 apps that ship one, including ntfy (#2399). The records come unedited from the nightly catalogue-publish app gate run of 2026-12-13 (run 49151383289), and each app's README was rendered again from its new record by the gate's own renderer. Before this, 69 of the 70 shipped records were older than the 7-day limit, so every install needed the on-box scan. Results changed for six apps: cyberchef, gitea, jellyfin and node-red now pass, navidrome now fails (a fixable CRITICAL). The other 26 records follow when that run finishes.
