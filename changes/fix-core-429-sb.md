---
pr: 1627
branch: fix/core-429-sb
---
Two fixes for the core train checks. The dashboard now sends one request when several screens ask for the same read at the same moment (a cold load of the Spaces desktop sent about 70 reads, with the same list asked for two to three times, and used the owner's whole read budget so the next request got 429 rate_limited), and the gateway's read burst is 180 (three cold loads) while the sustained 20 reads a second that stops a flood is unchanged. The Secure Boot and signed UKI step in the battery now has a 90-minute limit with SIGINT at 85 minutes instead of 20 and 18, because the real step takes 41 to 56 minutes and the 20-minute limit would have failed every blocking run; it stays blocking and still writes its verdicts when it times out.
