# QEMU battery, host firewall: pass/fail criteria (pre-registered)

**Status:** PRE-REGISTERED. Written 2026-11-21 before the test that judges it (`test/qemu/firewall.py`) existed. Its sha256 at that moment is in `PREREGISTRATION.sha256` and in the commit that adds it, which comes before the code. Nothing here may change afterwards except typo fixes; any other change is a new, dated section at the end. Results never live here.

**Serves:** finish audit 07 item 2 (default-deny host firewall, `os/rootfs/layers/onemind/usr/lib/onemind/host.nft`), D-007. **Does not replace** `CRITERIA.md` or `CRITERIA-FIRSTBOOT.md`. A port scan from network namespaces with real nftables (`test/net/host_firewall_scan.py`) covers the same rules without a VM; this file covers the shipped image.

## 1. Setup and rules

- Two VMs boot the `x86_64-efi` fixture image (with the QEMU test overlay). The **box** has the first-boot hub seed (`role: hub`); the **scanner** has no seed, so it has no role and runs the setup wizard. They are joined by a second NIC on a QEMU socket link, apart from the user-mode NIC the harness drives them through.
- On that link each side gets two addresses: a LAN pair (`192.168.77.1` box, `192.168.77.2` scanner) and a public-looking pair (`198.51.100.1`, `198.51.100.2`, a documentation range, outside every private range in `host.nft`).
- **Scan:** from each scanner address, TCP connects and UDP datagrams are sent to the box's matching address for these ports. TCP: 22, 80, 443, 445, 4222, 6443, 7422, 7443, 8080, 8443, 8444, 10250. UDP: 3478, 5353, 8472, 9999, 41641, 51820.
- **Dropped** is judged on the box, not from the scanner's silence: before the scan the harness appends one counting rule per source, protocol and port at the end of the `input` chain (they are reached only by packets no earlier rule accepted). A port is dropped when its counter is above zero after the scan, reachable when it is zero. A scan that dropped nothing at all (link down) is a FAIL, never a pass.
- The box is scanned only after the gateway answers `/healthz` with 200, so the real services are listening.
- Timeouts (wall clock): box first-boot line 900 s, gateway `/healthz` 900 s, scanner shell 600 s, scan 300 s.
- A test that cannot run because of an environment limit is **BLOCKED** with the reason, never PASS. A harness bug may be re-run once and is named as such. Every verdict records the board, KVM or TCG, and the host CPU count.

## 2. Tests

| ID | Test | PASS if | FAIL if |
|---|---|---|---|
| FW1 | LAN source sees only the LAN list | From the LAN address the reachable set is exactly TCP 443, 7443, 8443, 8444 and UDP 3478, 5353, 41641; every other scanned port is dropped | Any other port reachable, or any of those unreachable |
| FW2 | Public source sees nothing | From the public address no scanned port is reachable | Any port reachable |
| FW3 | The cluster is listening and unreachable | On the box `ss` shows TCP 6443 and 10250 listening on a non-loopback wildcard address (k3s is up) and FW1 and FW2 report both dropped | A port not listening (the test would prove nothing), or reachable |
| FW4 | Wizard only on the LAN, only without a role | With the scanner's wizard active (`onemind-setup.service`, answering 200 on its loopback), the box's connection to the scanner's 8080 succeeds from the LAN address and fails from the public address. On the box (role hub, no wizard) 8080 is dropped from the LAN (FW1) | Wizard reachable from the public address, unreachable from the LAN, or not running |

## 3. Not covered (reported, never claimed)

- Pod-to-host traffic and the forward path (H-04), IPv6, and rules loaded from `/etc/onemind/host.local.nft` by an owner.
- Cloud boards' own `host.d` rule (22, 443, 8443 from anywhere): covered by `CRITERIA-CLOUD.md` C2/C3, which need SSH and HTTPS to answer.
- Real hardware NICs.

## 4. Amendment (2026-11-25): FWP1, printing (CUPS, TCP 631) is LAN-only (Step 3, claude/s3-printing)

**Status:** PRE-REGISTERED before FWP1 was implemented in `firewall.py` or run, in the commit before the code that adds it. FW2, FW3 and FW4 above are unchanged. **FW1 changes in exactly one way:** the scan list gains TCP **631**, and the LAN-reachable TCP set becomes 443, **631**, 7443, 8443, 8444 (UDP unchanged). Every other port must still be dropped from the LAN, and nothing is reachable from the public address (FW2, unchanged). The sha256 of this file with this section is appended to `PREREGISTRATION.sha256`. **Serves:** the Step 3 printing lane: CUPS with driverless printing; the web admin and IPP port 631 open to the LAN and the mesh in `host.nft`, never to the internet; remote administration off by default.

The box's `cupsd` listens on every address (`Listen *:631`), so the firewall and CUPS's own access rules are both in play. FWP1 runs after FW4, from the scanner, against the box's real `cupsd` (the first-boot hub seed is the same as for FW1).

| ID | Test | PASS if | FAIL if |
|---|---|---|---|
| FWP1 | CUPS answers the LAN, never the public address, and never lets the LAN administer | From the LAN address `GET http://<box>:631/` returns HTTP 200 (a LAN client can reach the print service); from the LAN address `GET /admin`, `/admin/conf` and `/admin/log` each return HTTP 403 (remote administration is off); from the public address a connect to 631 does not open (no HTTP status, curl code 000); and the box's counters show 631 accepted from the LAN address and dropped from the public address (FW1 and FW2 judge the same counters) | 631 unreachable from the LAN, an admin page other than 403 from the LAN, any answer from the public address |

Required for this task's "done": FW1 to FWP1 PASS on x86_64-efi. It is written without having run QEMU on this lane's machine; a harness bug found on the first run may be fixed and re-run once, named as such, under section 1's rule.

## 5. Amendment (2026-12-01): chrony UDP 123 stays on the LAN (Lane B6)

**Status:** PRE-REGISTERED before the firewall or image changes. On Debian x86_64-efi, FW1 and FW2 also probe UDP 123. The packet must reach the LAN NTP port and must be dropped from the public source. Existing TCP/UDP expectations and all later checks are unchanged. The port classification check uses the firewall counters and does not assume that restricted QEMU networking provides an upstream time server.

## 6. Amendment (2026-12-25): the test link goes through NetworkManager, and AW1 to AW10, away from home (WO-122)

**Status:** PRE-REGISTERED before the harness was changed and before any run, in a commit of its own. **Serves:** WO-122. On NetworkManager images every network card now starts closed and opens when a connection with the home mark, or with no mark, comes up on it (`host-away.nft`).

**What changes for the tests above: how the link gets its addresses, nothing else.** Until now the harness told NetworkManager to leave the link card alone and set the addresses by hand. A card that no connection was made on is closed now, on purpose. On a NetworkManager image the harness sets the same addresses through a NetworkManager connection without a mark, which is what a card at home has. On a networkd image it sets them as before. The scanned ports, the counters, the pass conditions and the time limits of sections 1 to 5 and of `CRITERIA-FIREWALL-ALLOW.md` stay word for word.

**The old way stays as a proof.** One run of the helpers from before this change, on an image with `host-away.nft`, is kept in the text of the pull request. Expected there: every TCP connect from the scanner to the box times out, also to the ports of the LAN list, and the checks that need the link fail (FW1 to FW4, FWP1, FW6 and FW7), because nobody connected the card. The counters of FW1 read zero in that run (a packet that is dropped before `input` never reaches them), so the scanner's own lines are what counts in it.

**Setup of AW1 to AW10.** They run after FW8, on NetworkManager images only; on a networkd image each is BLOCKED with that reason. Both VMs get a third card, joined by a second socket link: the **away link**. The box's connection on it has `connection.zone away` and the address pair `192.168.78.1` and `192.168.78.2` (IPv6 `fd00:78::1` and `fd00:78::2`), so its range is one the LAN rules trust. The scanner has a fixed entry for the box's MAC address, so its packets reach the box before the box has an address. The first link is **home**.

**What got in is judged on the box.** A table of the harness's own (`onemind_awtest`) notes, for the away card, every new packet that arrives (before `host-away.nft` drops anything) and every one that is still there after it. Both lists cover packets for the box itself and packets that k3s forwards to an app. An away check in which nothing arrived is a FAIL, never a pass. In the reboot of AW6 that table does not exist; there the scanner decides: an answer, a refused connection and an answered datagram all count as "got in".

While AW3 to AW8 run, these doors are open at home: 22 and 445 through the rule lines of their own units, 39094 as a confirmed owner rule (each with a listener of the harness if nothing listens there), and node port 30053 of k3s, which forwards to the DNS pod of the image: an app with its own port on the box.

| ID | Test | PASS if | FAIL if |
|---|---|---|---|
| AW1 | No open moment | The scanner sends to TCP 443, 8443 and 30053 and UDP 5353 of the away address, without a pause, from before the box connects until 10 s after it is up. Packets arrived before the box had the address, between the address and "connected", and after it, and none got past the away list | One got past, or one of the three spans saw no packet |
| AW2 | Home opens by itself, and how long it takes | The home connection is taken down and up. The time from "the address is there" to "the card is open" is reported and is at most 5 s, and the scanner then reaches 443 | Longer, or 443 stays closed |
| AW3 | Only the mesh port | From the away side, over IPv4 and over IPv6: all 65535 TCP ports and UDP 67, 123, 137, 138, 1900, 3478, 3479, 3702, 5353, 5355, 8472, 9999, 41641, 51820, 51821. All 65535 TCP ports arrived. What got past is UDP 41641 and nothing else. The scanner has no TCP answer at all | Anything else got past, a TCP answer, or a port that never arrived after two tries |
| AW4 | Home is what it was | With the away card connected, a scan of the TCP ports of section 1 and of 30053 and 39094 from the home side finds what it found before the away card was connected | Any difference |
| AW5 | The same address range | The away connection is moved to `192.168.77.11` and `192.168.77.12`, inside the range of the home link. The TCP ports of section 1 and the box's home address, sent over the away link: nothing got past; the home side still reaches 443 | Anything got past, or home closed |
| AW6 | It lasts | While the scanner sends without a pause: `onemind-firewall.service` restarts, then `NetworkManager.service` restarts, then the box restarts. Nothing gets in on the away card, from the first to the last packet. After each one the away card is still closed and home reaches 443 again, at the latest 60 s after the service, or the gateway after the restart of the box, is up | Anything got in, or home stays closed |
| AW7 | The mark changes while it is connected | With `nmcli connection modify`: the mark is taken away, and the away side reaches 443; it is set to `away` again, and at most 5 s later nothing new gets past, and a connection that was open is cut | Still open after 5 s, or the open connection goes on |
| AW8 | Without the script, and a card that comes back | `/usr/lib/onemind/onemind-away` is hidden, the away connection goes down and up: nothing gets past. The script is back; the card is taken from its driver and given back, as when a USB card is plugged in: nothing gets past from the moment it is there | Anything got past |
| AW9 | It says so, and an update would go back | `GET /v1/network` on the host's socket says home and open for the home card, away and closed for the away card. After the home card is taken out of the list by hand it says home and closed, and `onemind-k3s-check` prints `fail G6:` with the card's name; `systemctl start onemind-away.service` opens it again and the check prints `ok` | Any of these not so |
| AW10 | The box keeps quiet | For 40 s after avahi restarts, a listener on each link counts frames from the box with UDP destination port 137, 138, 1900, 3702, 5353 or 5355: none on the away link, at least one with 5353 on the home link | One on the away link, or none at home |

**Not covered:** a real Wi-Fi card and access point, a real USB card, a hostPort (it takes the same way as the node port), recovery mode, DHCP on the away link, and the mesh itself.
