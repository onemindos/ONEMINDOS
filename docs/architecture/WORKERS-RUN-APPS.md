# Workers: a joined machine becomes part of the hub's cluster (design, December 25, 2026)

Code: origin/main `1b652841e`. k3s facts: its own source at our pinned version v1.37.2+k3s1 (`os/versions.lock.yaml:49`). Everything is **read, not run**, unless a line says otherwise.

## 0. The short answer
- The hard half is not the worker. **It is the hub.** Our own two-machine test already joins a worker as a k3s agent over the mesh, on plain Debian with `install.sh`. An image hub cannot take such a worker, because its cluster listens on the home network address, and its own firewall closes that door.
- `NETWORKING.md:388` says a running cluster cannot be moved to the mesh address safely and must be rebuilt. It gives no test. For a one-machine hub I read nothing in k3s that forbids it, but **nobody has tried**. WO-53 starts with that trial. If it fails, stop: the plan changes.
- Turning on today's switch (`ONEMIND_FABRIC_K3S=1`) on an image hub would break every new worker join (section 1). Do not try it by hand.
- Five work orders, WO-53 to WO-57. No box's app engine changes until WO-57 is in **and** you approve a machine.

## 1. What exists, and what the image does differently

| Piece | `install.sh` machines | The image |
|---|---|---|
| Hub's cluster address | Mesh address, encrypted pod network (`deploy/install.sh:526-530`), waits for the mesh first (`:647-660`) | Home address, unencrypted VXLAN (`k3s.service:24`, no such flags). Seen live on the lab hub: `flannel.1`, no `flannel-wg` |
| Worker's service | `k3s-agent` (`install.sh:665-682`) | None. `k3s.service` starts a server on every role but leaf (`k3s.service.d/20-onemind-leaf.conf:8`) |
| Worker's settings file | `/etc/rancher/k3s/config.yaml`, written by the join (`internal/fabric/install.go:395-407`) | `/etc` is read-only and only `/etc/rancher/node` is writable (`base/etc/fstab:25`). The write would fail |
| Name for apps to call the hub | `hub.onemind.internal` in cluster DNS (`install.sh:1371-1405`) | None found under `os/` |

**How the Go path was tested.** Unit test of the written file: `internal/fabric/fabric_test.go:340-344`. Real test: `net-2vm`, two Debian VMs, last run December 19 on main, all nine checks passed (I read the log); check N2-8 ran a pod on the worker that reached the hub. **Not tested anywhere:** restarting either machine, an app with data on a worker, the image in either role.

**Four traps found on the way**
1. *Join would fail halfway.* With the switch on, an image worker gets its mesh and bus, then stops at the read-only file (`install.go:232-238`) after using up its one-time credentials.
2. *The hub would believe a lie.* `_k3s_ready` (`core/onemind_core/fabric.py:1054-1060`) accepts any "ready", also from the worker's own empty server, and then deletes the join token.
3. *The agent would not start with the image's settings.* k3s drops unknown settings for `server` only (`pkg/configfilearg/defaultparser.go`). The image's `embedded-registry: true` (`30-onemind-registry-mirror.yaml:8`) is a server setting, so `k3s agent` would stop on it.
4. *Hub apps could drift.* An app chosen for the hub is not pinned (`placement.py:246,290`), and k3s's DNS and storage pods can run anywhere. With a second machine in the cluster they may move there. The hub's own health gate checks those pods (`os/gate/onemind-k3s-check:38-48`), so a worker that is off could make a **hub** update fail.

## 2. The k3s service on a worker

**The switch is one file:** `/data/onemind/etc/k3s-agent.yaml` (mode 0600). Present on a worker: `k3s-agent.service` runs and `k3s.service` skips itself, the same way a leaf skips it today. Absent: today's behaviour. *Why:* one fact in one place, on the writable disk, passed with `--config`, so the image's server settings are never read (traps 1 and 3). *Rejected:* making `/etc/rancher/k3s` writable, which would also let the server's settings be changed.

**Token.** The hub makes a 1-hour bootstrap token (`fabric.py:573-606`), and it must carry the hash of the hub's cluster certificate. Without the hash the code hands out a token that trusts whoever answers (`fabric.py:603`); on the image that must be refused, not allowed. After the first contact the worker signs in with its own certificate. The dead token stays in the file on purpose: k3s 1.37.2 refuses an empty one (`pkg/clientaccess/token.go`, `parseToken`).

**Node password.** k3s keeps it in `/etc/rancher/node` (already on `/data`). The hub stores only a hash, tied to the machine's entry, and k3s deletes it with that entry (`pkg/nodepassword/controller.go`).

**What expires.** k3s certificates last 365 days and renew at any start inside the last 120. A machine that is off for a year must be approved again. OneMind's own machine certificate also lasts 365 days and **its renewal is not built** (`core/onemind_core/ca.py:48`); the lab worker's ends on December 13, 2027.

**How the all-in-one changes over, without a reinstall.** It is already joined, so it cannot join again. Instead:
1. You approve "Let this machine run apps" on the hub. The card says both machines restart once.
2. The worker asks the hub for a ticket over the mesh, and proves it is itself by signing with the key it made at its join (the same proof as `join.go:328-335`).
3. It writes the file and restarts. Before the agent first starts, the old empty server's folder is moved to `/data/onemind/k3s-recovery/`, never deleted. The program that does this for repairs exists (`onemind_k3s_state.py`, `move_set`). It first checks that no app lives in the old server (`owner_workloads`) and stops if one does.

*Why the worker asks:* the hub gains no new power to run things as root on a worker, and no token crosses the message bus. *Why a restart:* stopping k3s leaves its containers running (`KillMode=process`), so a live swap would mix two clusters. New workers use the same path after a normal join, so there is one path to test. A ticket can be asked for again while the approval stands; that also heals a worker after the hub's cluster was reset.

**Going back.** Remove the file and restart: the machine starts its own empty server again. Its app data stays in `/data/k3s/storage`. An older OS version on the other slot does not know the file and simply starts its empty server, so an update that rolls back is safe.

## 3. The health gate
Today a worker is judged as a server (`os/gate/onemind-health-gate:59-64`): it needs its own API and its own core pods. An agent has neither, so **every update on it would be rejected**.

New check `onemind-agent-check`, the third beside server and leaf:
- **On the machine itself, always:** `onemindd` from this boot, no hub service running, the bus link's own process, disk writable, local API.
- **With the hub:** the app engine answers, and the hub's cluster shows this machine Ready with a report newer than this boot.

| What the gate sees, for a whole trial | Verdict |
|---|---|
| Local checks fail | Bad image, go back, never offered again (as today) |
| Local fine, **hub answers**, app engine still not up | Bad image, same |
| Local fine, **hub does not answer** | Keep waiting, up to today's limit of 15 minutes. A short gap neither counts nor resets |
| Still no hub at the limit | Go back, marked "environment", offered again up to 3 times (`internal/update/state.go:22`) |

*Why go back instead of keeping the new version:* from the worker, "the hub is off" and "this update broke my network" look the same. Keeping it could strand the machine. No app data is lost: k3s does not start its app engine before it reaches the hub (`pkg/agent/run.go`), so nothing ran. *Rejected:* judging by local checks only, which would pass an image with a broken mesh.

**Order of updates.** k3s says hub first, then workers. WO-52 wants workers first. Both fit with one rule: **workers first while the k3s minor version stays the same; hub first in a release that raises it.** WO-52 needs that line added.

## 4. Network and trust (security core)
Everything between the two boxes goes over the mesh: the cluster API (6443) and the pod network (WireGuard, 51820). The mesh policy already allows exactly that (`mesh.py:467-474`). `host.nft` keeps these ports closed to the home network (`:41-46` against `:69-78`). No rule for the home network changes.

**A person on your home network**
| | Before | After |
|---|---|---|
| Hub and worker ports | 443, 8443, 8444, 7443, 631, plus time, name and mesh ports | The same. The scan must prove it |
| Reading traffic between the boxes | Mesh, encrypted | The same; app traffic is encrypted twice |
| Joining a machine | Needs your code and approval | The same, plus a second approval to run apps |
| Harm they can do | Unplug or jam | The same, but now it also stops the worker's apps |

Not new, but it must be tested on both boxes: `host.nft:121` leaves traffic *through* a box to k3s, so a home device could aim packets at app addresses. Only the per-app network rules stop it.

**What a stolen or hacked worker gets.** Count the box as open: its disk unlocks itself at boot.
| It can | Limit |
|---|---|
| Read the secrets and data of **the apps placed on it** | None. This is the price of running an app there |
| See the names and settings of **all** apps in the cluster, not their Secrets | k3s's own role for agents (`manifests/rolebindings.yaml`) |
| **Change the reported status of any machine, also the hub**, so k3s thinks it is down | k3s allows this to every agent. WO-54 closes it with an admission rule |
| Send traffic to other apps' addresses | Each app's rules on the hub side still decide |
| Reach the hub's gateway as a "mesh" caller. On the hub the same app counts as "pod" and is let into nothing (`netpath.py:92-99`) | WO-54 makes the gateway treat a machine's mesh address like a pod |
| Become a server, read the cluster's database, keys or the admin login | No. None of these ever leave the hub |

**Secrets that land on a worker:** its own k3s certificates and keys, its node password, a dead token, and the Secrets of apps placed there.
**Cutting it off:** k3s certificates cannot be recalled. The real cut is taking the machine off the mesh, then deleting its cluster entry, in that order. WO-51 must do both once WO-57 is in.

**Keeping hub services on the hub.** Workers carry the mark `onemind.io/worker` as a *taint*: nothing is placed there unless it carries the matching permission, and only the gateway adds that, only for an app you put there. k3s's DNS and storage pods do not have it. The hub **refuses** a machine that registers without the mark, and k3s already stops a machine from removing it later (NodeRestriction). An app may not write its own placement fields. *Rejected:* pinning every hub app instead, because it touches every installed app and misses k3s's own pods.
**Pod security.** `psa.yaml` is a hub setting and covers pods on every machine: apps stay `baseline` or stricter, only the two system namespaces are exempt. No change. Apps cannot open ports on machines (NodePort is refused, `sdk/policy/app-objects.yaml:33`).
**Image sharing between machines stays off for workers.** k3s warns that it assumes equal trust between members. The mesh policy does not open its port (5001) anyway, so the comment in `30-onemind-registry-mirror.yaml` promises something that cannot work today. A worker downloads images itself, checked by digest.

**Review and tests this needs.** All five orders are security core. Each: the gate's own review plus a second, independent reader for section 4. WO-54 and WO-57 also need a written answer to "what can a hacked worker do now". Tests: port scan of both boxes from the home side, a packet aimed at an app through each box, a root user on the worker trying every row above, a wrong or reused ticket, a removed machine trying to return.

## 5. Placement, data, backups
- **When is a worker real?** WO-50 refuses a machine that runs its own server. After WO-57 a worker counts only when **both** sides agree: its heartbeat says agent and ready, and the hub's cluster shows that machine Ready. The gateway may not read machines today; it gets read-only rights for that.
- **Data** lives on the worker's own disk (`/data/k3s/storage`), as k3s does now. The app is pinned there and never moves by itself.
- **Worker off:** its apps are off, the hub's are untouched. OneMind says which apps are affected. No automatic move. *Why:* moving an app without its data is worse than waiting.
- **Hub off:** apps on the worker keep running, but the hub is the front door, so nobody can open them. **A worker that restarts while the hub is off starts none of its apps until the hub is back** (`pkg/agent/run.go`: it retries for ever). `FABRIC.md:265` should say so.
- **Refused on a worker in the first version:** apps that call the gateway (no DNS name for it on the image), use hardware or the host network, or read a folder on the hub.
- **Backups:** the hub can order a worker to back up an app (`backups/nodes.py`), but a worker has nowhere to write. So an app with data on a worker has **no backup** at first, and the approval card must say it. Moving apps is still off (`move_unavailable`). Next order after these five: the hub or a USB disk as the worker's backup place.

## 6. ARM64 and AMD64 together
- Works by design: same OS release, own k3s files per CPU (`os/versions.lock.yaml:51-56`); app images are pinned by the all-CPU digest (`sdk/tools/README.md:66`); placement already checks `archs`.
- The taint matters here too: without it a hub app could land on a CPU it has no build for.
- Open: moving an app **with a database** between CPU kinds is not safe to assume; `app.move` should refuse it until tested. A Raspberry Pi 5 uses larger memory pages, which some programs dislike. Nothing here was run on ARM64. Prove one CPU kind first.

## 7. The smallest proof
**CyberChef** (no data, 32 MB, both CPUs), then **Homebox** (one small volume, both CPUs). First two lab VMs with the image, then the real hub and the all-in-one.

| # | Do | Passes when |
|---|---|---|
| 1 | Hub VM with Memos and one note: switch to the mesh address, then back | Memos and the note are there both times |
| 2 | Let the worker run apps | Hub shows it Ready; its old server folder is in `k3s-recovery` |
| 3 | Install CyberChef on the worker | It opens from a home device through the hub |
| 4 | Restart the worker | App back within 5 minutes, no hands |
| 5 | Restart the hub | App never stopped on the worker; page back with the hub |
| 6 | Power both off; start the worker, the hub 10 minutes later | Worker waits, then its app starts |
| 7 | Homebox with one item; repeat 4 to 6 | The item is there every time |
| 8 | Update the worker: good, bad, hub off 5 minutes, hub off 20 minutes | Kept; rolled back for good; kept; rolled back and offered again |
| 9 | The attack list of section 4 | Every row as written |
| 10 | Take the worker out | It starts its own empty server; the hub's apps never noticed |

## 8. What this uses or replaces
| Item | Verdict |
|---|---|
| #1860 (open PR, plan) | **Uses.** Its track H asks for this design before more is built |
| PR 1861 (node image, open, conflicts with main) | **Neither.** It keeps the worker's own server on purpose. WO-55 goes into the shared layer, so that image gets it for free |
| #2359 (worker to leaf) | **Uses this.** It says "once workers have one" about the agent |
| #2358 (leave and rejoin) | **Goes with this.** Leaving must also run section 2 "going back" |
| PR 2364 (roles standard) | **Follows it:** the job changes without erasing |
| #2360 (what a box can do) | **Feeds** placement; not needed first |
| #2355, #2357, #2361 (setup and finding the hub) | No overlap |
| #2362 (promote a worker) | Later. A worker's cluster login belongs to one hub and dies with it |
| #2356 (hubs linking), PR 2363 (merged, screens) | No overlap |
| #2457 (storage box) | No overlap. A storage box should not get the worker mark |

No open pull request does this work (searched: k3s agent, worker cluster, flannel wireguard, taint, health gate agent, node.set_role, cluster ticket).

**Rejected as a whole: every worker keeps its own cluster and the hub steers several.** It needs no hub change, a stolen worker reaches less, and apps start without the hub. But installs, the app proxy and backups all speak to one cluster, and `FABRIC.md` F-R4 decided agents. **It is the fallback if WO-53's trial fails.**

## 9. Work orders, in build order
| Order | What | Waits for |
|---|---|---|
| WO-53 | The hub's cluster can listen on the mesh (off) | Its own trial |
| WO-54 | The fence: worker mark, admission rules, placement fields | WO-50 |
| WO-55 | The worker's k3s agent and the changeover (skipped until told) | nothing |
| WO-56 | The health gate accepts an agent | WO-55 |
| WO-57 | Your approval, the ticket, and the switch on | all of them |

## 10. Questions only Zeus can answer
1. **Which machine is the hub when this lands?** Your December 23 sketch moves it to the R530. Workers belong to one hub, and leave-and-rejoin is not built. *Recommendation:* decide first. Prove it on two lab VMs, then do it once, on the final hub.
2. **May a critical job depend on two machines?** An app on a worker needs the hub to be opened, and to start after a power cut. *Recommendation:* yes for apps you can miss for an hour; no for the house's DNS filter or anything needed while the hub is down.
3. **Is it acceptable that a stolen worker gives away the apps placed on it?** *Recommendation:* yes for machines in your home; machines anywhere else stay a leaf. Keep Vault, Photos and sign-in on the hub, as a fixed rule.

Before step 1 on the real hub: it has no backup destination today. Give it a USB disk first.
