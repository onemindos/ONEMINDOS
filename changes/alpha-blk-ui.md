---
pr: pending
branch: alpha/blk-ui
---
Four fixes from the live review of the lab box: first-run no longer re-asks for each starter app plan on every render (187 requests in 54 s), the phone-pairing check backs off after the first minute and stops when the code expires or the tab is hidden, approval and result notifications read as plain sentences and each person is notified once (the retired install-token principal is dropped), and the box shows one name: the owner's name as the title with the network name shown as its address.
