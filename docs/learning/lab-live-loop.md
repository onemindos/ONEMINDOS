<!-- SPDX-License-Identifier: Apache-2.0 -->
# The lab live loop: change the UI, gateway, daemon and phone app in seconds on the lab box

**Founder request, 2026-12-06.** Make UI and backend work fast against the live **lab** box, with no image rebuild per change. This page is the how-to for the founder and for every AI agent. It serves the live pipeline ([docs/leap/PIPELINE.md](../leap/PIPELINE.md)): step 3 "reproduce in the lab" and step 5 "fix" get a loop of seconds instead of 30 to 90 minutes per image build and boot.

## Why it is safe
The pipeline has two rings. The **lab ring** (a OneMind VM on the R530, throwaway VMs and, during development, the Dell Latitude 5540 by founder decision 2026-12-12) is where AI may install, break and reset freely. The **live ring** (the Dell hub once moved back to live, the S24, the Mac app, everything the founder uses) changes only through signed updates and the founder's approval.

Everything on this page is for the lab ring only, and the tools enforce it:

| Tool | What stops it from touching the live ring |
|---|---|
| `scripts/lab-dev.sh` (gateway, daemon, CLI) | It changes a box only when **both** are true: the host is in the founder's allow-list file on this computer, **and** the box carries the lab-ring marker file. The script never creates either one. Every changing step checks the marker again on the box before it writes. |
| Dashboard dev server | It is a browser page with your own sign-in, so it has the same power as the box's real dashboard. It changes nothing on the box. It trusts only the CA you pinned for that box. |
| Phone dev mode | It installs a **second** app, "OneMind Dev", next to the real OneMind app. The real app and its pairing with the live box stay untouched. |

Words used below:
- **Drop-in**: a small systemd file that adds to or overrides one setting of a service without editing the service file.
- **`/run`**: memory-backed folder that is emptied at every boot. Drop-ins put there disappear at the next reboot.
- **CA (certificate authority)**: the box's own signing certificate. Your browser, phone or Node trusts the box's HTTPS only after it trusts this CA.
- **Pinning**: trusting exactly one CA certificate for one box, and nothing else.

## One-time setup (the founder, on the Mac)

1. **Allow-list the lab box** (a file only you edit; the scripts never add to it):
   ```sh
   mkdir -p ~/.config/onemind
   echo '<lab-box-address>' >> ~/.config/onemind/lab-hosts
   chmod 600 ~/.config/onemind/lab-hosts
   ```
   One host per line, exactly as you will type it on the command line (`#` starts a comment). The file must be owned by you and writable by nobody else, or the script refuses.
2. **Mark the lab box** (the one manual command; never run it on a live-ring box):
   ```sh
   ssh -t -i ~/.ssh/<lab key> admin@<lab-box-address> sudo install -o root -g root -m 0644 /dev/null /data/onemind/lab-ring
   ```
   The marker lives on the box's data disk, so it survives OS updates. A factory reset removes it. Remove it by hand to take a box out of the lab ring: `sudo rm /data/onemind/lab-ring`.
3. **Tell the script how to reach it** (in your shell profile, not in the repo):
   ```sh
   export ONEMIND_LAB_SSH_KEY=~/.ssh/<lab key>     # ONEMIND_LAB_USER defaults to admin
   ```
4. **sudo on the box.** The image gives `admin` sudo with its password. Run `scripts/lab-dev.sh` from a terminal: it asks once per run for that password, with echo off. It keeps the password only in its own memory and sends it as the first line of the encrypted SSH session's input, where the box hands it to `sudo -S` through a pipe. It never stores, logs, echoes or puts it on a command line. Press Enter without typing for a box whose admin has passwordless sudo. Without a terminal (an AI agent) nothing is asked, so only a passwordless-sudo box works: an agent never types your password.

## 1. Dashboard and design system against the lab box

```sh
cd dashboard
ONEMIND_DEV_HUB=https://<lab-box-address> npm run dev:hub-pin   # once per box: fetch, check and pin the box CA
ONEMIND_DEV_HUB=https://<lab-box-address> npm run dev           # http://localhost:5173, live data from the box
```

`dev:hub-pin` downloads the box CA from `/v1/tls/ca.crt` (public data, like the phone's pairing), checks that it is a CA and that the box's own HTTPS chain verifies against it, prints its sha256 and saves it in `~/.config/onemind/dev-hub/<box>.ca.pem` (outside the repo). Before you trust it, compare the sha256 with the one the box itself reports over SSH: `scripts/lab-dev.sh status <lab-box-address>` prints `box CA sha256`. Or pass the expected value up front: `ONEMIND_DEV_HUB_CA_SHA256=<hex> npm run dev:hub-pin`. If a different CA is already pinned for that box (box reinstalled, or someone in between), it refuses until you check and rerun with `ONEMIND_DEV_HUB_REPIN=1`.

`npm run dev` then proxies `/v1` (including websockets and the event stream) and `/healthz` to the box over HTTPS, with TLS checks on and only the pinned CA trusted. Without `ONEMIND_DEV_HUB` the dev server proxies to a local gateway on `localhost:8080`, exactly as before. Edits to `dashboard/src` and to `ui/src` reload in the browser at once (the dashboard uses the design system from source).

- **TLS off is opt-in only:** `ONEMIND_DEV_HUB_INSECURE=1` skips the TLS check and prints a warning. Use it only on a network you trust, for example before the box has a CA.
- **Other names:** `ONEMIND_DEV_HUB_CA=<file>` uses a CA file you already have.
- **The design system (`ui/`) has no live mode of its own:** its demo (`cd ui && npm run dev`) shows fixtures only, by design. To see `ui/src` changes with real data, run the dashboard dev server above.

### What the gateway checks, and why no dev allowance is needed
The gateway was read for every check a proxied browser request meets. None was weakened, and no setting on the box changes.

| Gateway check | What happens through the dev server |
|---|---|
| Host header (WebAuthn relying party, app routing) | The proxy sends the box's own host (`changeOrigin`), so the box sees the same Host as its real dashboard. |
| Sign-in cookies (`__Host-onemind_session`, `Secure`, `SameSite=Strict`, no `Domain`) | The browser keeps them for `localhost`. Chrome and Firefox accept `Secure` cookies on `http://localhost`. Safari: UNVERIFIED, use Chrome or Firefox. |
| CSRF header (`OneMind-CSRF` must match the session's CSRF cookie) | The page reads the CSRF cookie on `localhost` and sends it on every change, the same as on the box (`dashboard/src/lib/browserSession.ts`). |
| A sign-in that lasts (72 hours without use, 30 days at most) | The dev page keeps no token. The cookies are the only sign-in, so they stay after a reload and in a new tab. They belong to the name `localhost`, not to a port: two dev servers for two boxes would replace each other's sign-in. Use a second browser profile for the second box. |
| Origin must equal Host on websockets (machine console) and on `/mcp` | The dev server rewrites Origin to the box **only** when the request comes from its own page (Origin host = dev server host). Any other site's Origin passes through unchanged, so the gateway still refuses it. |
| Rate limits per address | All requests come from your Mac's address, as with the real dashboard. |

**One thing does not work through the dev server: passkeys.** A browser runs a passkey ceremony only for the page's own name, and the page is `localhost` while the box's relying party is the box's name. Sign in with your password (and authenticator code) in the dev page. For an approval or step-up that needs a passkey, use the box's real dashboard or the phone. This is the WebAuthn rule, not a gateway setting, so there is nothing to relax.

## 2. Gateway (Python), node daemon / CLI (Go) and dashboard on the lab box

```sh
scripts/lab-dev.sh status <lab-box-address>                  # read only: marker, arch, CA sha256, what runs (image or dev)
scripts/lab-dev.sh sync   <lab-box-address> --core --dry-run # print the plan, change nothing
scripts/lab-dev.sh sync   <lab-box-address> --core --yes     # gateway only (about 10 s)
scripts/lab-dev.sh sync   <lab-box-address> --go --yes       # onemindd + onemind only
scripts/lab-dev.sh sync   <lab-box-address> --yes            # gateway and Go
scripts/lab-dev.sh sync   <lab-box-address> --dashboard --yes # a fresh dashboard build on the box's own screen
scripts/lab-dev.sh undo   <lab-box-address> --yes            # back to the image's own code
```
Without `--yes` the script prints the plan and asks `y/N` at a terminal. Without a terminal (an AI agent) it refuses unless `--yes` is given. Agents: read the printed plan in the output.

**What `sync --core` does.** It copies `core/onemind_core` to `/data/onemind/dev/core` (owned by root, so the gateway can read it but never change its own code) as a fresh folder swapped in at once. Then it writes the drop-in `/run/systemd/system/onemind-gateway.service.d/90-onemind-lab-dev.conf` with one line, `Environment=PYTHONPATH=/data/onemind/dev/core`, restarts `onemind-gateway` and waits up to 90 s for `/healthz`.
- What stays the same: the unit, user `onemind`, `/data/onemind/etc/gateway.env`, the sandbox and the AppArmor profile (which already lets the gateway read `/data/onemind/**`). It is the same Python and the same installed dependencies.
- What changes: only where Python finds `onemind_core`. The unit runs `python3 -m onemind_core` without `-I`, so `PYTHONPATH` comes before the installed copy.

**What `sync --go` does.** It cross-compiles `onemindd` and `onemind` for the box (`GOOS=linux`, `GOARCH` from the box's `uname -m`, version `<image version>+labdev.<commit>`) and installs them in `/data/onemind/dev/bin`. For each unit in `ONEMIND_LAB_GO_UNITS` (default `onemindd`), a drop-in sets `BindReadOnlyPaths=/data/onemind/dev/bin/onemindd:/usr/bin/onemindd`, and the unit restarts.
- Inside that one unit, the dev binary appears at the image's own path. Its `ExecStart`, its `ExecStartPre` and its AppArmor rules (written for `/usr/**`) therefore stay exactly as shipped. A drop-in pointing `ExecStart` at `/data` would have needed an AppArmor change.
- Other units that run onemindd (for example `onemind-host`) keep the image binary unless you list them: `ONEMIND_LAB_GO_UNITS="onemindd onemind-host"`.
- The dev CLI is `/data/onemind/dev/bin/onemind` on the box. The image's `/usr/bin/onemind` is untouched.
- UNVERIFIED until the first real run: that AppArmor sees the bind-mounted binary by its `/usr/bin` path (it judges paths as the unit's own mount view shows them). If `onemindd` fails to start, look for `apparmor="DENIED"` in `sudo journalctl -k` and run `undo`.

**What `sync --dashboard` does.** It runs `npm run build` in `dashboard/`, or takes an already built folder from `ONEMIND_LAB_DASHBOARD_DIST`. It refuses a build without `index.html` or with a link or special file in it. The build is copied to `/data/onemind/dev/dashboard`, owned by root, with files 0644 and folders 0755. The gateway's drop-in then adds `BindReadOnlyPaths=/data/onemind/dev/dashboard:/usr/lib/onemind/dashboard`, the gateway restarts and the script waits for `/healthz`.
- Inside the gateway only, the dev build appears at the image's own dashboard path, so `ONEMIND_DASHBOARD_DIST` in `gateway.env` and the gateway's AppArmor rules stay as shipped. The gateway part and the dashboard part share the one drop-in; each sync writes it from what is in `/data/onemind/dev`, so pushing one keeps the other.
- The box screen shows the new build at its next page load (sign out and in, or reload). The service worker is network-first for pages, so a reload gets the new build.
- A fresh clone first needs `cd dashboard && npm ci` and `make -C sdk gen-code`. The build takes about 15 seconds on a Mac, and the copy is about 17 MB.

**Undo.** `undo` removes every `90-onemind-lab-dev.conf` drop-in the script wrote, restarts those units on the image's code and deletes `/data/onemind/dev`. A reboot also returns to the image's code, because the drop-ins live in `/run` (the root filesystem is read-only, so `/etc/systemd` is not an option anyway).

**Clearly marked, and gone after a reboot or update.** While `/data/onemind/dev` exists, every dashboard (the box's own screen, the sign-in page, any browser) shows an amber **DEV CODE** strip in the bottom-left corner naming the parts (gateway, daemon, dashboard). It reads the open `GET /v1/instance/dev-layer`, which only says whether that folder exists and which part folders it holds. At every boot, including the reboot after a RAUC update, `systemd-tmpfiles` deletes `/data/onemind/dev` (`usr/lib/tmpfiles.d/onemind-lab-dev.conf`), so no dev code is left behind and the strip goes away with it.

**When the dev layer is not enough (build an image instead):**
- a new or changed Python dependency (`core/uv.lock`) or native module;
- a changed systemd unit, AppArmor profile, sandbox setting, or file under `os/`;
- anything about boot, updates or first boot.

## 2b. Unlock a lab box for 8 hours (so an AI can run the loop)

```sh
scripts/lab-dev.sh unlock <lab-box-address>   # you, at a terminal: type the admin password once
scripts/lab-dev.sh status <lab-box-address>   # shows "unlocked ... until <time>"
scripts/lab-dev.sh lock   <lab-box-address>   # ends it at once
```
After `unlock`, every `lab-dev.sh` run for the next 8 hours, including an AI agent's run with no terminal, pushes without the password.
- **How:** Debian's own sudo. The image's `/etc/sudoers.d/zz-onemind-lab-unlock` only includes `/run/onemind-lab-unlock`, which is empty and missing until you unlock. `unlock` writes one rule there: `admin ALL=(root) NOTAFTER=<now + 8 h> NOPASSWD: ALL`. It is root-owned and 0440, and `visudo` checks it before it goes live.
- **How it ends:** sudo itself stops honouring the rule after 8 hours. `/run` is memory, so any reboot (including the one after a RAUC update) ends it. `lock` deletes it at once, even on a box whose marker was removed since.
- **Where it works:** only on a box with the lab-ring marker, checked on the box. Only the person at a terminal can start it: without a terminal `unlock` refuses.
- **The password** is used once for that sudo call and never stored, logged, echoed or put on a command line (see "sudo on the box" above).
- **What you see:** the DEV strip on every dashboard says **LAB UNLOCKED until <time>**, read from `/run/onemind/lab-unlock.json` (the gateway shows only the end time, never the user).
- **The log:** every change any run makes on the box (sync of each part, undo, unlock, lock) is appended to `/data/onemind/lab-dev.log` (root only), with the time, the account and how sudo was granted (`password`, `unlock` or `nopasswd`).
- **The risk, plainly:** for those 8 hours, anything running as `admin` on the box can become root without a password. That is the point (an agent pushes for you), and it is why it works only on a marked lab box, lasts at most 8 hours, ends at reboot, shows on every screen and is logged.

## 2c. Try an app as a throwaway side copy

```sh
docker save -o /tmp/myapp.tar myapp:dev                                   # only if you built the image yourself
scripts/lab-dev.sh app <lab-box-address> apps/<id> --image /tmp/myapp.tar  # --image may be given more than once
scripts/lab-dev.sh undo <lab-box-address>                                 # removes it (so does any reboot)
```
The founder chose this on 2026-12-12 (option 1 of four): test an app change on the lab box in a minute, without touching the app's real install.
- **What runs:** the app folder from your checkout, in a namespace of its own, `labdev-<id>`, with **empty data**. Each push deletes that namespace (and its volumes) first, so every push starts fresh. The app's real install, `app-<id>`, and its data are never touched.
- **What is skipped, for this copy only:** the owner's approval and the image scan. That is what makes it fast.
- **What still applies:** the install sandbox. The box renders and checks the copy with the gateway's own rules (`core/onemind_core/labdev_app.py`, which calls `policy.py` like a real install), running as the gateway's user, not root. So no remote bases, no host network, no privileged pods, the object allow-list, Pod Security at the app's level and the default-deny network policy with the app's declared egress. One rule is relaxed: images must be pinned by digest, except an image this push imported itself (it is never pulled, so there is no tag to drift).
- **Not supported:** an agent app or an app with declared secrets (only the gateway makes those at install); host grants, settings and dependency paths.
- **How you reach it:** nothing is opened on the network. The end of `app` prints an SSH command that forwards a port on your Mac to the copy's service (`kubectl port-forward` on the box), then you open `http://127.0.0.1:18080`.
- **How it goes away:** `undo` deletes every namespace labelled `onemind.io/lab-dev=true` and the images the pushes imported. At every boot `onemind-labdev-clean.service` does the same, from the record in `/data/onemind/lab-dev-apps` (it waits for k3s; if k3s never answers, the record stays and the next boot tries again). While a copy is recorded, the DEV strip says **app copy**.
- **Logged:** each push is a line in `/data/onemind/lab-dev.log`.
- **The risk, plainly:** an unscanned image runs on the lab box for a while. It runs inside the same sandbox as any app, on a box marked lab, and it is gone at the next undo or reboot. Never use this to put an app on a live box: the real path is the Market or your own app through approval.

## 3. The phone app in dev mode on the S24, against the lab box

```sh
cd mobile && npm ci                      # once
export ANDROID_HOME=$HOME/Library/Android/sdk JAVA_HOME="/Applications/Android Studio.app/Contents/jbr/Contents/Home"
scripts/dev-on-phone.sh                  # one phone on USB; or: scripts/dev-on-phone.sh <adb serial>
```
`dev-on-phone.sh` sets `ONEMIND_APP_VARIANT=dev`. Through `mobile/app.config.js`, that builds **"OneMind Dev"** with the Android app id `com.onemindos.mobile.dev`, so it installs next to the real OneMind app instead of replacing it. A debug build signed with another key would otherwise force an uninstall and sign the real app out of the live box.
- It regenerates `mobile/android/` when that folder was made for another app id.
- It routes Metro (the JavaScript bundler) over the USB cable (`adb reverse tcp:8081 tcp:8081`).
- It runs `npx expo run:android --device <serial>` to build, install and start the app. Saving a file in `mobile/src` refreshes the phone in a second or two (fast refresh). Shake the phone or run `adb shell input keyevent 82` for the developer menu.
- `--device <serial>`: UNVERIFIED that Expo accepts the adb serial there as well as the device name. If not, pass the name `adb devices -l` shows.

**Pair it with the lab box the same way as the real app:** scan the lab box's join QR in OneMind Dev. The debug build contains the same native box-trust module, so pairing pins the lab box's CA by the sha256 in the QR, exactly as in a release build. Nothing on the phone or the box is relaxed. The join QR is what carries the CA's sha256, so pair by QR.

Limits to know:
- **Phone approval keys from OneMind Dev:** the box counts attested approval keys only from the app ids in `ONEMIND_IDENTITY_APPROVER_ATTEST_PACKAGES` (default `com.onemindos.mobile`). On the **lab box only**, you may add the dev id in `/data/onemind/etc/gateway.env`: `ONEMIND_IDENTITY_APPROVER_ATTEST_PACKAGES=com.onemindos.mobile,com.onemindos.mobile.dev`. Never do this on the live box.
- **Passkeys** in the phone app need a linked public name (see `mobile/README.md`, "Passkeys"). That is the same for the dev app.
- **Links:** both apps register the `onemind://` scheme. A link opened from outside the app may ask which app to use.
- **Release builds** ignore the switch: `mobile/scripts/android-release-build.sh` unsets `ONEMIND_APP_VARIANT` and regenerates an `android/` folder that a dev run left behind.

## Commands an AI agent uses
```sh
scripts/lab-dev.sh status "$LAB_HOST"
scripts/lab-dev.sh sync "$LAB_HOST" --core --yes && curl -fsS --cacert ~/.config/onemind/dev-hub/"$LAB_HOST".ca.pem "https://$LAB_HOST/healthz"
scripts/lab-dev.sh undo "$LAB_HOST" --yes
```
Agents never edit the allow-list, never create the marker, and never point any of this at a live-ring box.

## Where it is tested
- `core/tests/test_labdev_app.py`: the side copy keeps the install sandbox (what a real install refuses stays refused), digest pinning is relaxed only for images the push imported, and a remote base is never rendered. `test/unit/test_labdev_clean.py`: the boot clean-up removes only labelled namespaces and recorded images, and keeps its record when k3s does not answer.
- `test/unit/test_lab_dev.py` runs the real script against a fake `ssh`. It checks the refusals: a host not in the allow-list, a missing, linked or group-writable allow-list, odd host names, and a box without the marker. In those cases it proves that nothing beyond the read-only check reaches the box, and that every script sent to the box parses. It also runs shellcheck.
- `dashboard/build/dev-hub.test.ts`: the unchanged default, the proxy to a box with the pinned CA, the refusal without a pin, the insecure opt-in, the Origin rewrite only for the dev server's own page, and `vite.config.ts` reading `ONEMIND_DEV_HUB`.
- `mobile/app.config.test.js`: normal builds unchanged, the dev variant is a separate app id, unknown variants refused.

## Check yourself
1. Why does a reboot always take the lab box back to the image's own code?
2. Why does the dashboard dev server rewrite Origin only for its own page, and what would go wrong if it rewrote every Origin?
3. Why does the Go layer bind-mount the binary over `/usr/bin/onemindd` instead of changing `ExecStart`?
4. Why can't you approve with a passkey in the dev dashboard, even though you are signed in?
