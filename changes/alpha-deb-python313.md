---
pr: pending
branch: alpha/deb-python313
---
The gateway now runs on Debian 13's own python3 (3.13) instead of a separately downloaded Python 3.12 ("Debian native first", audit row 83). The image no longer ships a second interpreter: the venv in /usr/lib/onemind/gateway/venv links to /usr/bin/python3, which Radicale and Gunicorn already used, so Debian security updates now cover the gateway's Python too. core/ resolves for 3.13 with no dependency version changes (every compiled package already had 3.13 wheels for amd64 and arm64), CI, the dev loop, the API fuzz job, the container image and the install bundle move to 3.13, and a new unit test pins all of it. Only the Ubuntu 26.04 CI hedge, whose Python is 3.14, keeps a uv-managed CPython 3.13.
