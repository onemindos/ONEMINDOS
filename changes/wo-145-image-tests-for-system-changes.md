---
pr: pending
branch: wo/145-image-tests-for-system-changes
---
Some dashboard and design system source changes can skip the image boot legs after the pull request passes the golden path. They still build the root filesystem. Gateway and catalogue changes keep their existing boot smoke, and documentation-only changes keep their existing lightweight checks. The image:full label requests the full run.
