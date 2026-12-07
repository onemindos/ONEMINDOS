# Networking and server base: what Debian 13 gives OneMind

Area: network managers, DNS, DHCP, web servers and proxies, certificates, monitoring, logs, databases, message buses, containers, virtual machines.
Evidence: package names, versions, sections and sizes come from the shared Debian index (trixie, trixie-backports, forky). Licences were read from each source package's `debian/copyright` on sources.debian.org. "Size" is installed size of the package itself, not its dependencies. This is research, not legal advice (said once, applies to the whole file).
Terms: *package* = one installable piece of software. *Kit* = a named set of packages a user can add. *Sysext* (systemd-sysext) = a signed add-on layer that lays extra files over the read-only system without rebuilding it; our image already has the guard for it (`os/rootfs/layers/base/usr/lib/onemind/sysext-guard`).

## (a) Answer first: what Debian 13 gives us natively here

1. **Almost everything a home or edge server needs is in Debian main, free-licensed**: DNS (unbound, knot-resolver, dnsmasq, bind9, nsd, pdns), DHCP (kea, dnsmasq), web (nginx, caddy, haproxy, apache2, lighttpd), time (chrony, ntpsec), VPN (wireguard-tools, openvpn, strongswan), databases (postgresql-17, mariadb-server, sqlite3, valkey-server), buses (mosquitto, rabbitmq-server, nats-server), containers (podman, containerd, docker.io), VMs (qemu, libvirt, incus, lxc), monitoring (prometheus, victoria-metrics, alertmanager, blackbox exporter).
2. **Our image already uses the right base pieces**: systemd-resolved, unbound, chrony, nftables, wireguard-tools, avahi, sqlite3, coturn, prometheus-node-exporter, network-manager (on NM boards), openssh-server, nut. What it lacks is the diagnostic toolbox (tcpdump, iperf3, dig, vnstat, lldpd) and every "run your own service" kit below.
3. **Four things we run are NOT from Debian today**: k3s, Tailscale client, Headscale, and NATS (we pin upstream v2.15.3; trixie ships 2.10.27, forky 2.15.1). Debian has no k3s, no Headscale, no Tailscale. Our pin file already records why for restic; NATS and the others should get the same "not_debian" note.
4. **Gaps people expect and Debian lacks**: Grafana, AdGuard Home, Pi-hole, Netdata, step-ca/step-cli, Traefik, CoreDNS, MinIO, Telegraf, Promtail/Vector/Alloy. We already ship Grafana and AdGuard Home as Market apps (`apps/grafana`, `apps/adguard-home`), which is the right path.
5. **One licence trap and one age trap inside Debian main**: `redis-server` in trixie is Redis 8, offered only under RSALv2 / SSPLv1 / AGPLv3 (not a permissive licence). Use `valkey-server` (BSD-3) instead. Debian's `loki` 2.4.7.4-12 is NOT Grafana Loki: its Description is "MCMC linkage analysis on general pedigrees" (a genetics tool). Grafana Loki is not in Debian 13 (see section e).

## (b) Add to the base image (small, universally useful)

All are section `main`. All except `dns-root-data` are absent from our image today (the index marks `dns-root-data` as already ours). Together about 5.4 MB for the ten rows below (no service is enabled by default).

| Package | Version (trixie) | Component | Size MB | Licence | What it gives a OneMind box |
|---|---|---|---|---|---|
| tcpdump | 4.99.5-2 | net | 1.31 | BSD-3-Clause (Debian copyright says 3-clause; a few files are 4-clause BSD) | See packets when a device will not join the mesh or TAK link; the rescue console can capture to a file |
| iperf3 | 3.18-2+deb13u2 | net | 0.09 | BSD-3-clause-iperf (a BSD-3 variant) plus MIT, NCSA and some GPL-2/GPL-3+ files | One command measures LAN and mesh speed between two boxes; feeds a "network speed test" button |
| bind9-dnsutils | 1:9.20.30-1~deb13u1 | net | 0.51 | MPL-2.0 / ISC | `dig`, `nslookup`: proves whether DNS or the internet is the problem |
| traceroute | 1:2.1.6-1 | net | 0.16 | UNVERIFIED (not fetched) | Shows where a path breaks (pairs with mtr-tiny, already ours) |
| vnstat | 2.13-1 | net | 0.34 | GPL-2 | Tiny daily/monthly traffic counter per interface; answers "how much data did the LTE link use" |
| lldpd | 1.0.18-1+b1 | net | 0.59 | ISC / BSD-2/3-clause / MIT; one APSL-2 file, GPL-2+ in build scripts | Tells you which switch port the box is plugged into; useful for site installs |
| conntrack | 1:1.4.8-2 | net | 0.11 | GPL-2+ | Reads the firewall's connection table; helps debug our nftables host firewall |
| systemd-journal-remote | 257.13-1~deb13u1 | admin | 0.28 | LGPL-2.1+ (systemd source) | Ships a node's logs to the hub over the mesh without a log stack; fits "every machine reports to the hub" |
| systemd-container | 257.13-1~deb13u1 | admin | 1.98 | LGPL-2.1+ (systemd source) | `systemd-nspawn` and `machinectl`: lightweight containers, and the tool for building and testing sysext tool packs |
| dns-root-data | 2025080400~deb13u1 | misc | 0.02 | Expat / ICANN-Public | Already in our image; keep it listed explicitly so offline DNSSEC keeps working (not a new addition) |

Decision aids, not additions:
- **Keep unbound + systemd-resolved + chrony + nftables + avahi** as they are. They are the Debian-native choices and already wired (`unbound.service` is in the services registry; resolved has LLMNR/mDNS off so Avahi owns `.local`).
- **Do not add a second DNS server or firewall front-end** (firewalld, fail2ban, crowdsec) to the base. Our `host.nft` default-deny plus the SSH rate limit already cover this; crowdsec is 130.94 MB and talks to an outside community list by default, which breaks the "no outside account" rule.
- **Do not add nginx/apache2 to the base.** The edge is our own Go `onemind-edge` plus the gateway proxy (NETWORKING.md R4, R10). A second web server doubles the attack surface.

## (c) Kits for this area

Delivery words: **base image** = baked into the read-only image; **tool pack** = a signed systemd-sysext layer (installed or removed from the dashboard, no reflash); **offline pack** = the .deb files plus their dependencies on a USB or local mirror so install works with no internet; **app container** = runs under k3s through the Market.
Sizes below are `q.py size` totals for the direct packages only; dependencies add a little (noted where it matters).

### Kit 1: Local Network Services ("run my own network")
Use case: the box becomes the home router helper: DHCP and local names, a Wi-Fi access point for field devices, a private certificate authority for devices on the LAN.

| Package | Version | Licence |
|---|---|---|
| dnsmasq | 2.91-1+deb13u2 | GPL-2 or GPL-3 |
| hostapd | 2:2.10-24 | BSD-3-clause or GPL-2 |
| kea-dhcp4-server | 2.6.3-1+deb13u1 | MPL-2.0 (source isc-kea) |
| kea-ctrl-agent | 2.6.3-1+deb13u1 | MPL-2.0 |
| easy-rsa | 3.2.2-1 | GPL-2+ |
| bridge-utils | 1.7.1-4+b1 | UNVERIFIED (not fetched) |

Total about **5.0 MB** (`dnsmasq` 0.15 + hostapd 2.27 + kea 1.48 + 0.70 + easy-rsa 0.25 + bridge-utils 0.12; add 1.09 for the `dnsmasq-base` package it depends on). Delivery: **tool pack**, plus an **offline pack** of the same .debs. Notes: dnsmasq is enough for a home (DNS + DHCP + TFTP; the 1.09 MB binary lives in the `dnsmasq-base` package); Kea is for sites that need an API-driven DHCP server (Kea has a REST agent, our gateway can drive it). Pick one DHCP server at a time. NetworkManager can use dnsmasq-base for its own shared-connection mode (UNVERIFIED on our image), so the kit mostly adds control and persistence.

### Kit 2: Data and Message Bus ("a database and a broker for my own apps")
Use case: apps and the owner's own projects need a real SQL database, a cache, and an MQTT broker for sensors.

| Package | Version | Licence |
|---|---|---|
| postgresql-17 | 17.12-0+deb13u1 | PostgreSQL licence (BSD-like) |
| postgresql-17-pgvector | 0.8.0-1 | PostgreSQL licence |
| pgbackrest | 2.55.1-1 | MIT |
| valkey-server (+ valkey-tools 6.80 MB, required) | 8.1.1+dfsg1-3+deb13u3 | BSD-3-clause |
| mosquitto | 2.0.21-1 | EPL-2.0 or EDL-1.0 (EDL = BSD-3) |
| mosquitto-clients | 2.0.21-1 | EPL-2.0 or EDL-1.0 |
| litecli | 1.15.0-2 | UNVERIFIED (not fetched) |

Total about **60.5 MB direct, about 67.3 MB with valkey-tools**. Delivery: **tool pack** for the daemons; **app container** for per-app databases (the repo already does this: firefly-iii runs `postgres:18.7-trixie` in its own pod, and `apps/mosquitto` exists). Rule of thumb: an app that brings its own database keeps it in its container; this kit is for the owner's own data work. pgvector gives the AI assistant vector search without a separate vector database. Extra option: `postgresql-17-timescaledb` 2.19.3+dfsg-1+deb13u1 (13.76 MB, Apache-2.0 and PostgreSQL in the Debian build) for sensor time series; see licence flags.

### Kit 3: Watch and Alert ("is my box healthy" with no cloud)
Use case: history graphs and alerts on the box itself, offline.

| Package | Version | Licence |
|---|---|---|
| prometheus | 2.53.3+ds1-2 | Apache-2.0 (and MIT parts) |
| prometheus-alertmanager | 0.28.1+ds-1 | Apache-2.0 |
| prometheus-blackbox-exporter | 0.26.0-1 | Apache-2.0 |
| prometheus-snmp-exporter | 0.28.0-1+b5 | Apache-2.0 |
| prometheus-node-exporter | 1.9.0-1+b4 | Apache-2.0 (already in our image) |

Total about **167 MB** direct (node-exporter excluded; it is already ours). Delivery: **tool pack** (or **app container** if Prometheus must be isolated); Grafana is not in Debian, so the dashboard graphs come from the `apps/grafana` Market app or from our own React screens reading Prometheus. Lighter alternative: `victoria-metrics` 1.112.0+ds1-2 (148.47 MB installed, Apache-2.0 / MIT / BSD-3). Grafana Loki is not in Debian (the package named `loki` is an unrelated genetics tool); for logs use `systemd-journal-remote` (base table above) instead.

### Kit 4: Containers and Virtual Machines ("a lab inside the box")
Use case: run ordinary OCI containers outside k3s, build images, and run full virtual machines (a Windows or Linux guest, a test OneMind box).

| Package | Version | Licence |
|---|---|---|
| podman | 5.4.2+ds1-2+b2 | Apache-2.0 / MIT / BSD-3 / LGPL-2.1+ |
| crun | 1.21-1 | GPL-3+ with libocispec exception; GPL-2+, LGPL-2.1+, Apache-2.0, ISC parts |
| netavark | 1.14.0-2 | Apache-2.0 |
| aardvark-dns | 1.14.0-3 | Apache-2.0 |
| passt | 0.0~git20250503.587980c-2+deb13u1 | GPL-2+ / BSD-3 |
| skopeo | 1.18.0+ds1-1+b5 | Apache-2.0 / MIT |
| podman-compose | 1.3.0-1 | UNVERIFIED (not fetched) |
| qemu-system-x86 | 1:10.0.13+ds-0+deb13u1 | GPL-2 (QEMU as a whole) |
| qemu-utils | 1:10.0.13+ds-0+deb13u1 | GPL-2 |
| ovmf | 2025.02-8+deb13u1 | BSD-2-Clause-Patent plus others (see licence flags) |
| swtpm | 0.7.1-1.5 | BSD-3-clause / CPL-1.0 |
| virtiofsd | 1.13.2-1+deb13u1 | Apache-2.0 and BSD-3-Clause |
| libvirt-daemon-system | 11.3.0-3+deb13u3 | LGPL-2.1+ / GPL-3.0+ |
| libvirt-clients | 11.3.0-3+deb13u3 | LGPL-2.1+ |

Total about **228 MB** direct. Delivery: **tool pack** (too big for the base). Needs KVM hardware (Dell AIO and R530 have it; Pi class boards mostly do not). Alternative to libvirt: `incus` 6.0.4-2+deb13u12 (incus-base 59.04 MB + incus-client 17.44 MB, Apache-2.0), which manages containers and VMs from one API and is a better fit for our gateway than libvirt's XML. Do not run both as the primary.

## (d) Coming in Debian 14 ("forky") or backports

| Package | trixie | trixie-backports | forky | Why it matters |
|---|---|---|---|---|
| nats-server | 2.10.27-1+b2 | none | 2.15.1-1 | We pin upstream 2.15.3; forky is close, so a Debian-native NATS is realistic after Debian 14 |
| network-manager | 1.52.1-1 | none | 1.58.1-1+b1 | Newer Wi-Fi/WireGuard handling |
| systemd-resolved | 257.13-1~deb13u1 | none | 262.2-1 | Follows systemd 262 |
| podman | 5.4.2+ds1-2+b2 | none | 5.8.10+ds1-1 | Major version gap |
| containerd | 1.7.24~ds1-6+deb13u1 | none | 2.1.9+ds1-5 | containerd 2.x |
| postgresql | 17 | none | 18 (postgresql-18 18.7-1) | Matches `postgres:18.7` our apps already pull |
| valkey-server | 8.1.1+dfsg1-3+deb13u3 | none | 9.1.4-1 | Newer Valkey |
| prometheus | 2.53.3+ds1-2 | none | 3.5.3+ds1-7 | Prometheus 3 |
| mosquitto | 2.0.21-1 | none | 2.1.4-1 | MQTT 2.1 |
| caddy | 2.6.2-12+deb13u1 | 2.11.2-1~bpo13+1 | 2.11.4-2 | Trixie's Caddy is old; backports fix it |
| incus | 6.0.4-2+deb13u12 | 7.0.2-3~bpo13+1 | 7.0.2-4 | Backports give Incus 7 |
| kea-dhcp4-server | 2.6.3-1+deb13u1 | 3.0.3-1~bpo13+1 | 3.0.4-2 | Kea 3.0 |
| qemu-system-x86 | 1:10.0.13+ds-0+deb13u1 | 1:11.1.3+ds-2~bpo13+1 | 1:11.1.3+ds-2 | QEMU 11 |
| libvirt-daemon | 11.3.0-3+deb13u3 | 12.9.0-1~bpo13+1 | 12.9.0-1 | libvirt 12 |
| wireguard-tools | 1.0.20210914-3 | 1.0.20250521-1~bpo13+1 | 1.0.20260223-2 | Fixes old tools; our image uses 2021 |
| lego | 4.9.1-2 | 4.35.2-3~bpo13+1 | 4.35.2-6 | ACME client |
| cockpit | 337-1+deb13u2 | 373-1~bpo13+1 | 373-1 | Web admin console |

Policy suggestion: stay on trixie for the base; use backports only for a named tool pack that needs it (incus, caddy, wireguard-tools), signed by us like any other pack.

## (e) Not in Debian 13 (people expect these)

Checked in trixie, trixie-backports and forky: all absent unless noted.

| Wanted | Native alternative or our path |
|---|---|
| k3s | Upstream release binary, pinned and sha256-checked (what we do). Debian has `kubectl` 1.32.3+ds-2, `kind`, `containerd`, `runc` 1.1.15+ds1-2+b4, but no k3s. Rebuilding k3s from source is possible but heavy; keep the pin |
| Tailscale client / Headscale | We build tailscale from source (BSD-3, D-044) and pin Headscale. Debian has only small helper libraries (`golang-github-tailscale-tscert-dev`, `golang-github-tailscale-hujson-dev`) and `python3-tailscale` (a Python client for the Tailscale cloud API, not the VPN client). Alternative inside Debian: `nebula` 1.9.3+dfsg-6 (MIT overlay network, 47.38 MB) or plain `wireguard-tools`; both would be a design change, not a drop-in |
| Grafana | Market app container (`apps/grafana`); or our own screens over Prometheus |
| AdGuard Home, Pi-hole | Market app (`apps/adguard-home`). Native route: unbound + a blocklist file; Debian has no maintained blocker (`dbab` is contrib, dnsmasq-based) |
| Grafana Loki (Debian's `loki` is a genetics tool, not this), Netdata, Telegraf, Promtail, Vector, Fluent Bit, Grafana Alloy, OpenTelemetry Collector | Use `prometheus-node-exporter` + `systemd-journal-remote`; or a vendor container if a customer insists |
| step-ca / step-cli (private CA with ACME) | `easy-rsa` 3.2.2-1 for manual CA; our gateway already runs a per-box CA (`core/onemind_core/ca.py`). Container or vendor binary if ACME for LAN devices is wanted |
| Traefik, Envoy, CoreDNS | `caddy`, `nginx`, `haproxy`, `unbound`/`knot-resolver` instead (all native) |
| MinIO, Garage, SeaweedFS (S3 storage) | Market container; Debian has `ceph` 18.2.7+ds-1+deb13u1 (heavy) and `rclone` 1.60.1+dfsg-4 as a client |
| Helm, k9s, natscli, cni-plugins, cri-o | Upstream binaries pinned in a "cluster tools" pack, or run inside a toolbox container |
| Terraform / OpenTofu | `ansible` 12.0.0+dfsg-0+deb13u1 (GPL-3+, 200.73 MB) is the native way; or keep config as code in our own (#1324) |
| Firecracker, Cloud Hypervisor, Kata | `qemu-system-x86` with `virtiofsd`, or `incus` VMs |
| EMQX, NanoMQ, VerneMQ (bigger MQTT brokers) | `mosquitto` (native) is enough for a home; `nats-server` already carries our own bus |
| Kafka, Redpanda | `rabbitmq-server` 4.0.5-6+deb13u2 for queues; NATS JetStream for streams |
| Litestream | `pgbackrest` (Postgres) and `restic` (files, already ours) |
| Redis (permissive) | `valkey-server` (BSD-3) |
| `systemd-networkd` and `systemd-sysext` as separate packages | The index shows no packages with these names; they ship inside the base `systemd` package (UNVERIFIED which binary package holds each binary). Our image already uses systemd-networkd on cloud boards and sysext on all |

## (f) Name traps

| Looks like | Actually | Note |
|---|---|---|
| `dnsutils` | Not in trixie | Use `bind9-dnsutils` (dig, nslookup) or `knot-dnsutils` (kdig) |
| `redis-server` | Redis 8 (5:8.0.2-3+deb13u3) under RSALv2 / SSPLv1 / AGPLv3 choice | Use `valkey-server` |
| `dhcpcd5` | Transitional dummy package | Real packages are `dhcpcd` and `dhcpcd-base` |
| `isc-dhcp-*` | Marked "(deprecated)" in the description | Use `kea` or `dnsmasq` |
| `ifupdown`, `ifupdown2`, `ifupdown-ng` | Three different tools, not versions of one | We use NetworkManager or networkd; none needed |
| `nginx-core / -light / -full / -extras` | Variants of nginx with different built-in modules | Not separate servers |
| `squid` vs `squid-openssl` | GnuTLS vs OpenSSL builds | Pick one, never both |
| `mariadb-server-10.5` | Transitional name, installs 11.8 | Real package `mariadb-server` 1:11.8.9+ds-0+deb13u1 |
| `lxc` vs `lxd` vs `incus` | `lxd` 5.0.2 is the old Canonical line, `incus` 6.0.4 is the community fork | Prefer `incus` |
| `knot` vs `knot-resolver` | Authoritative server vs caching resolver | Different jobs |
| `mosquitto` | The broker; clients are in `mosquitto-clients`, libraries in `libmosquitto1` | |
| `crowdsec` 1.4.6-10 | Very old for a security tool and 130.94 MB | Skip |
| `loki` | Genetics software ("MCMC linkage analysis on general pedigrees"), not the Grafana log system | Never install for logging |
| `alertmanager` | Not a package name | The package is `prometheus-alertmanager` |
| `prometheus-mqtt-exporter`, `golang-github-prometheus-prometheus-dev` | A small exporter and a source library, not the server | Server is `prometheus` |
| `systemd-boot` | A boot loader, not a boot manager for our A/B (RAUC) flow | Our image uses its own boot chain |

## (g) Licence flags for this area

| Item | Flag | Action |
|---|---|---|
| `redis-server` 5:8.0.2 | Source-available / AGPL options only (RSALv2, SSPLv1 or AGPLv3) | Do not ship; use Valkey (BSD-3) |
| `postgresql-17-timescaledb` | Debian build is Apache-2.0 plus PostgreSQL licence; upstream also has a non-open "Timescale License" for extra features, absent from the Debian build | Fine as shipped; do not import upstream add-ons |
| `ovmf` (UEFI firmware for VMs) | Mixed: BSD-2-Clause-Patent, OpenSSL, GPL-3, Apache-2.0 in the same package | Fine to ship as an unmodified Debian package; list it in the licence notice |
| `qemu-system-x86` | GPL-2, plus bundled firmware blobs under mixed licences | Ship unmodified from Debian; keep source offer |
| `mosquitto` | EPL-2.0 (weak copyleft) or EDL-1.0 (BSD-3). Choose EDL | Record the EDL choice |
| `haproxy` 3.0.11 | GPL-2+ with LGPL parts | Separate process only; never link into our Go code |
| `crun` | GPL-3+ with an exception for libocispec (plus GPL-2+, LGPL-2.1+, Apache-2.0, ISC files) | Separate binary; fine |
| `ansible` | GPL-3+ | Separate tool; do not copy its code into the gateway |
| `rabbitmq-server` | Expat, MPL-1.1, Apache-2.0, BSD-2-Clause (MPL-1.1 is file-level copyleft) | Fine as separate service |
| `mariadb-server` | GPL-2 (server), LGPL libraries | Separate process; prefer PostgreSQL for new work (BSD-like) |
| `nmap` | Custom "nmap-GPL-2" licence (extra conditions on redistribution and linking) | If used, ship as a separate, unmodified package; do not bundle in a product image without review |
| `pdns-server` | GPL-2+ / GPL-2 with OpenSSL exception | Fine as separate service |
| `strongswan`, `openvpn` | GPL-2/3 (openvpn also has an OpenSSL exception) | Separate processes |
| `chrony`, `dnsmasq`, `nftables`, `easy-rsa`, `mtr`, `vnstat`, `conntrack` | GPL-2 / 3 | Separate processes, as they run today |
| `network-manager`, `iwd` (LGPL-2.1+), `systemd` (LGPL-2.1+) | LGPL | Dynamic use only |
| `tor` | BSD-3-style, but running a Tor relay has legal duties in some countries | Client use only by default |
| Wi-Fi and NIC firmware (separate area) | non-free-firmware | Already tracked in `os/rootfs/firmware/licences.txt`; none of the packages above needs `non-free` |
| `caddy`, `prometheus*`, `nats-server`, `containerd`, `podman`, `etcd-server` (the name `etcd` is not a package), `skopeo`, `kubectl` | Apache-2.0 (podman and caddy also carry BSD/MIT parts) | Compatible with our Apache-2.0 repo |
| AGPL | None in the recommended set. `valkey` is BSD-3; the only AGPL path here is Redis 8 | Keep it out |
| Patent-encumbered codecs | None in this area | n/a |

## (h) How it plugs into OneMind

| Existing OneMind piece | Uses | What the front end needs |
|---|---|---|
| Services registry (`services.yaml`, "Services" screen, `onemind services list`) | Every daemon in a kit gets one entry (plain name, risk level, restartable) and a test fails if a unit lacks one | A card per service with Start/Stop and "what it does", already built; kits just add rows |
| Gateway approvals + capability gateway | Installing or removing a tool pack is an owner approval with passkey, like opening a firewall port | An "Add-ons" screen: kit name, size, licence badge, offline/online, Install button |
| Host firewall (`host.nft`, owner_lan / owner_mesh sets) | Kit services (Mosquitto 1883, Postgres 5432, Kea) stay closed until the owner opens a port from the dashboard | A "Open to my LAN / mesh" toggle per service with a confirm-or-revert timer (already the pattern) |
| NATS bus + `onemindd` node agent | `systemd-journal-remote` and node-exporter data ride the mesh to the hub; vnstat and lldpd give node facts for the device card | Node detail page: traffic counters, switch port, link speed test button (iperf3) |
| Market (k3s apps) | Grafana, AdGuard Home, Mosquitto, Postgres-per-app stay containers | "Installed from Debian" vs "App" label on the same Add-ons list |
| Mesh / reach (Headscale, relay) | Stays our build; Nebula is only a documented alternative | None |
| Per-box CA (`ca.py`) | `easy-rsa` is for manual CA exports only | A "Certificates" page: box CA, expiry, export for a new phone |
| Backups (restic, snapshots) | `pgbackrest` backs up the Kit 2 database; restic stays for files | Backup screen lists Kit 2 as a destination |
| Rescue console (7443) | tcpdump, dig, traceroute available offline | A "Network checks" panel that runs fixed, read-only checks and shows plain results |
| AI assistant (Legacy) | Read-only network and metrics queries via Prometheus and journal; pgvector for memory. Never changes firewall or DNS without approval | A "Ask about my network" view that shows the exact command and result |

## (i) Five ordered next steps

1. **Add the section (b) tools to the base image package list** (`os/rootfs/packages/debian-common.txt`): tcpdump, iperf3, bind9-dnsutils, traceroute, vnstat, lldpd, conntrack, systemd-journal-remote, systemd-container. About 5.4 MB (dns-root-data already ours, so list it only as a comment), no new services enabled. One PR, with the existing image boot test.
2. **Record the "not Debian" reasons** in `os/versions.lock.yaml` for NATS, k3s, Tailscale and Headscale (same `not_debian:` shape used for restic), and add a note to re-check NATS when Debian 14 ships 2.15.x (forky has 2.15.1-1). Docs-only, no behaviour change.
3. **Build the sysext tool-pack path with one pilot kit**: Kit 1 (5.1 MB, lowest risk) built with the existing `sysext-guard`, signed, installed from the dashboard through an approval. This proves the delivery mechanism, the services-registry rows and the licence badge before the larger kits.
4. **Ship Kit 2 (Data and Bus) next, with Valkey not Redis**, and write the licence notice list for it (PostgreSQL, EDL-1.0, BSD-3, MIT). Add the `pgbackrest` destination to the Backups screen. Then Kit 3 (monitoring) once the Add-ons screen exists.
5. **Decide Kit 4's engine with Zeus**: Incus (one API, fits our gateway, backports give v7) or podman + libvirt (more familiar, bigger). This is a product choice; flag it, do not assume. Robotics and simulation workloads that need VMs stay catalog-only (parked).

Checked against the Debian 13 index: 112 packages checked, 12 corrected.
