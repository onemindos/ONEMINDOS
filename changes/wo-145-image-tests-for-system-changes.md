---
pr: pending
branch: wo/145-image-tests-for-system-changes
---
Pull requests that only change a reviewed dashboard page still build the system root filesystem. A change fragment alone can skip that build too. Both merge checks verify a fresh golden-path run against the ready pull request before accepting either exemption. The full image and boot checks run on main, on other changes, and when the gate adds the image:full label.
