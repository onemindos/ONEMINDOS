---
pr: pending
branch: alpha/image-paths
---
Pull requests that change only files the OS image never reads no longer start the image workflow (about 80 minutes of image builds and boot tests). image.yml's pull_request path filter now leaves out the update and ceremony guides at the top of os/update/, the ceremony records, the update tools' unit tests and the ceremony rehearsal stand-ins. Pushes to main, the nightly and manual runs keep the full list. scripts/ci-image-scope.py treats the same files as neither OS nor payload, so a payload PR that also touches them still gets the smoke only. A new unit test applies GitHub's include and exclude rules to the workflow and checks both lists.
