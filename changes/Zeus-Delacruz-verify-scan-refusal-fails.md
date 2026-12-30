---
pr: 2407
branch: Zeus-Delacruz/verify-scan-refusal-fails
---
`deploy/verify/verify.sh` now fails when the hub refuses the test app's install approval with `409 stale_precondition`, for example when the on-box scan could not finish (`scan_unavailable`) or the scan record is too old (#2399). Before, it counted that refusal as the §10.3 check passing. That hid a broken on-box scanner (ClamAV blocked by a host AppArmor profile on the R530 runners) until a later install step. The failure line names the reason and the gateway's message.
