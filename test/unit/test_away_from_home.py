# SPDX-License-Identifier: Apache-2.0
"""WO-122: away from home, the hub closes its doors.

The rules (host-away.nft), the script that says which cards are home (onemind-away) and the units around it. The
script runs here for real, against stand-ins for nft, nmcli and flock that keep the firewall's list in a file. Real
packets are in test/net/host_firewall_scan.py (root on Linux) and in the firewall battery (AW checks, a booted image).
"""
import glob, os, re, shutil, subprocess, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LAYER = "os/rootfs/layers/networkmanager"
AWAY = f"{LAYER}/usr/lib/onemind/host-away.nft"
SCRIPT = f"{LAYER}/usr/lib/onemind/onemind-away"
UNITS = f"{LAYER}/usr/lib/systemd/system"
HOST = "os/rootfs/layers/onemind/usr/lib/onemind/host.nft"
SH = "/bin/dash" if os.path.exists("/bin/dash") else "/bin/sh"   # Debian's sh


def rd(p):
    with open(os.path.join(ROOT, p), encoding="utf-8") as f:
        return f.read()


def code(text):
    return "\n".join(l for l in text.splitlines() if l.strip() and not l.strip().startswith("#"))


def chain(name):
    body = re.search(rf"chain {name} \{{(.*?)\n  \}}", rd(AWAY), re.S).group(1)
    return [l.strip() for l in code(body).splitlines()]


class Rules(unittest.TestCase):
    def test_every_card_starts_closed(self):
        self.assertRegex(rd(AWAY), r"set home_cards \{ type ifname; \}")   # no members in the shipped file
        self.assertEqual(chain("away")[-1], "drop")

    def test_the_list_runs_before_the_port_forwards_of_apps(self):
        # dstnat is -100: k3s forwards an app's port there, and a forwarded packet never reaches "input".
        self.assertEqual(chain("away")[0], "type filter hook prerouting priority mangle; policy accept;")

    def test_what_stays_open_away_is_exactly_the_list_of_the_order(self):
        internal = [f'iifname "{n}" accept' for n in ("lo", "tailscale0", "flannel*", "cni0", "veth*")]
        self.assertEqual(chain("away")[1:], internal + [
            "iifname @home_cards accept",
            "ct state established ct direction reply accept",
            "meta l4proto icmp accept", "meta l4proto ipv6-icmp accept",
            "udp sport 67 udp dport 68 accept", "udp sport 547 udp dport 546 ip6 saddr fe80::/10 accept",
            "udp dport 41641 accept", "drop"])

    def test_it_goes_by_card_never_by_address(self):
        self.assertNotRegex(code(rd(AWAY)), r"@lan|\bip saddr|ip6 saddr (?!fe80::/10 accept)")

    def test_the_box_does_not_announce_itself_away(self):
        internal = [f'oifname "{n}" accept' for n in ("lo", "tailscale0", "flannel*", "cni0", "veth*")]
        self.assertEqual(chain("away_quiet"), ["type filter hook output priority filter; policy accept;"] + internal + [
            "oifname @home_cards accept", "udp dport { 137, 138, 1900, 3702, 5353, 5355 } drop"])

    def test_the_internal_networks_it_lets_through_are_none_that_networkmanager_connects(self):
        un = re.search(r"(?m)^unmanaged-devices=(.*)$", rd(f"{LAYER}/etc/NetworkManager/conf.d/10-onemind.conf")).group(1).split(";")
        names = set(re.findall(r'[io]ifname "([^"]+)"', rd(AWAY))) - {"lo"}
        self.assertEqual(len(names), 4)
        for n in names:
            self.assertIn(f"interface-name:{n}", un)

    def test_a_networkd_image_starts_with_nothing_closed(self):
        host = code(rd(HOST))
        self.assertEqual(host.splitlines()[-1], 'include "/usr/lib/onemind/host-away*.nft"')   # a pattern: no file, no error
        self.assertNotIn("home_cards", host)
        self.assertNotIn("prerouting", host)
        self.assertNotIn("hook output", host)
        shipped = [os.path.relpath(p, ROOT) for p in glob.glob(os.path.join(ROOT, "os", "**", "host-away*"), recursive=True)]
        self.assertEqual(shipped, [AWAY])                      # only in the layer that is copied on networkmanager boards
        c = rd("os/rootfs/Containerfile")
        self.assertEqual(c.count("cp -a /tmp/onemind/networkmanager/. /;"), 1)
        block = c[c.index("if grep -Eq '^network:[[:space:]]*networkmanager"):]
        self.assertLess(block.index("cp -a /tmp/onemind/networkmanager/. /;"), block.index("else echo networkd"))


class Wiring(unittest.TestCase):
    def test_networkmanager_calls_the_script_before_a_card_is_up_and_before_it_goes_down(self):
        d = os.path.join(ROOT, LAYER, "usr/lib/NetworkManager/dispatcher.d")
        want = os.path.realpath(os.path.join(ROOT, SCRIPT))
        for link in ("10-onemind-away", "pre-up.d/10-onemind-away", "pre-down.d/10-onemind-away"):
            p = os.path.join(d, link)
            self.assertTrue(os.path.islink(p), link)
            self.assertFalse(os.path.isabs(os.readlink(p)), link)
            self.assertEqual(os.path.realpath(p), want)
        self.assertEqual(os.stat(want).st_mode & 0o7777 & ~0o644, 0o111)   # NetworkManager refuses a writable or setuid script

    def test_the_image_enables_the_dispatcher_and_the_units_on_networkmanager_boards_only(self):
        c = rd("os/rootfs/Containerfile")
        line = "systemctl enable NetworkManager-dispatcher.service onemind-away.service onemind-away.path"
        self.assertEqual(c.count(line), 1)
        after = c[c.index('if [ "$(cat /usr/lib/onemind/network-stack)" = networkmanager ]; then'):]
        self.assertLess(after.index(line), after.index("else systemctl enable systemd-networkd.service"))

    def test_a_firewall_restart_a_start_and_a_changed_mark_run_it_again(self):
        s, p = rd(f"{UNITS}/onemind-away.service"), rd(f"{UNITS}/onemind-away.path")
        self.assertIn("ExecStart=/usr/lib/onemind/onemind-away --sync", s)
        self.assertIn("WantedBy=multi-user.target onemind-firewall.service", s)
        self.assertRegex(s, r"(?m)^After=onemind-firewall\.service NetworkManager\.service")
        self.assertIn("StartLimitIntervalSec=0", s)            # a start limit would switch the watcher off
        self.assertNotIn("RemainAfterExit", code(s))           # or it could not be started a second time
        for folder in ("/etc/NetworkManager/system-connections", "/run/NetworkManager/system-connections"):
            self.assertIn(f"PathChanged={folder}", p)
            self.assertIn(folder, re.search(r'(?m)^PROFILES="(.*)"$', rd(SCRIPT)).group(1).split())

    def test_recovery_mode_answers_as_before(self):
        d = rd(f"{UNITS}/onemind-recovery.service.d/10-networkmanager.conf")
        self.assertIn("After=onemind-firewall.service", d)
        for c in ("away", "away_quiet"):
            self.assertIn(f"ExecStartPre=-/usr/sbin/nft flush chain inet onemind_host {c}\n", d)
        self.assertIn("ConditionPathExists=!/run/onemind-recovery/status", rd(f"{UNITS}/onemind-away.service"))


NFT = r'''#!/bin/sh
echo "$*" >>"$D/nft.log"
[ -e "$D/no-table" ] && exit 1
case "$*" in
  "list set inet onemind_host home_cards")
    printf 'table inet onemind_host {\n\tset home_cards {\n\t\ttype ifname\n'
    [ -s "$D/set" ] && printf '\t\telements = { %s }\n' "$(sed 's/.*/"&"/' "$D/set" | paste -sd, - | sed 's/,/, /g')"
    printf '\t}\n}\n' ;;
  "flush set inet onemind_host home_cards") [ -e "$D/no-flush" ] && exit 1; : >"$D/set" ;;
  "add element inet onemind_host home_cards { "*)
    [ -e "$D/no-add" ] && exit 1
    n=$(printf '%s' "$*" | cut -d'"' -f2); grep -qx "$n" "$D/set" || echo "$n" >>"$D/set" ;;
  "destroy element inet onemind_host home_cards { "*)
    [ -e "$D/no-destroy" ] && exit 1
    n=$(printf '%s' "$*" | cut -d'"' -f2); grep -vx "$n" "$D/set" >"$D/set.new"; mv "$D/set.new" "$D/set" ;;
  *) echo "unexpected: nft $*" >>"$D/unexpected"; exit 1 ;;
esac
'''
NMCLI = r'''#!/bin/sh
echo "$*" >>"$D/nmcli.log"
if [ -e "$D/nm-down" ]; then
  # "nm-down" holds how many more calls fail.
  n=$(cat "$D/nm-down"); if [ "$n" -gt 0 ]; then echo $((n - 1)) >"$D/nm-down"; exit 8; fi
fi
case "$*" in
  "-t -f DEVICE,STATE,CON-UUID device status")
    cat "$D/devices"
    if [ -e "$D/then" ]; then mv "$D/then" "$D/zones/u-net"; sleep 0.05; touch "$D/etc/saved"; fi ;;
  "-g connection.zone connection show uuid "*) cat "$D/zones/$6" 2>/dev/null || exit 10 ;;
  "--wait 0 device disconnect "*) ;;
  *) echo "unexpected: nmcli $*" >>"$D/unexpected"; exit 2 ;;
esac
'''


class Script(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="away-")
        self.addCleanup(shutil.rmtree, self.d)
        for sub in ("bin", "zones", "etc", "run"):
            os.mkdir(os.path.join(self.d, sub))
        self.put("set", "")
        self.put("devices", "")
        for name, body in (("nft", NFT), ("nmcli", NMCLI), ("flock", '#!/bin/sh\n[ ! -e "$D/no-lock" ]\n'),
                           ("timeout", '#!/bin/sh\nshift\nexec "$@"\n'), ("sleep", "#!/bin/sh\nexec /bin/sleep 0.01\n")):
            self.put(f"bin/{name}", body)
            os.chmod(os.path.join(self.d, "bin", name), 0o755)
        text = rd(SCRIPT)
        for old, new in (("/run/onemind-away.", f"{self.d}/run/away."), ("/etc/NetworkManager/system-connections", f"{self.d}/etc"),
                         ("/run/NetworkManager/system-connections", f"{self.d}/not-there")):
            self.assertIn(old, text)
            text = text.replace(old, new)
        self.put("script", text)

    def put(self, name, text):
        with open(os.path.join(self.d, name), "w") as f:
            f.write(text)

    def flag(self, name, on=True):
        p = os.path.join(self.d, name)
        self.put(name, "") if on else os.unlink(p)

    def read(self, name):
        try:
            with open(os.path.join(self.d, name)) as f:
                return f.read()
        except FileNotFoundError:
            return ""

    def zone(self, uuid, word):
        self.put(f"zones/{uuid}", word + "\n")

    def run_it(self, *args, **env):
        r = subprocess.run([SH, os.path.join(self.d, "script"), *args], capture_output=True, text=True, timeout=60,
                           env={"PATH": os.path.join(self.d, "bin") + ":/usr/bin:/bin", "D": self.d, **env})
        self.assertEqual(self.read("unexpected"), "")
        return r

    def event(self, card, what, uuid="u-net", **env):
        return self.run_it(card, what, CONNECTION_UUID=uuid, **env)

    @property
    def open(self):
        return self.read("set").split()

    # ---- events ----

    def test_home_and_no_mark_open_the_card_before_it_is_up(self):
        for word in ("", "home"):
            self.put("set", "")
            self.zone("u-net", word)
            self.assertEqual(self.event("eth0", "pre-up").returncode, 0)
            self.assertEqual(self.open, ["eth0"], repr(word))

    def test_away_and_every_doubt_keep_it_closed_and_the_log_says_so(self):
        for word, said in (("away", "not home"), ("Home", "unknown mark"), ("public", "unknown mark"), (None, "cannot be read")):
            for what in ("pre-up", "up", "reapply"):
                self.put("set", "eth0\nwlan0\n")               # even if it was open a moment ago
                if word is not None:
                    self.zone("u-net", word)
                r = self.event("wlan0", what, uuid="u-net" if word is not None else "u-gone")
                self.assertEqual(self.open, ["eth0"], f"{word} {what}")
                self.assertIn(said, r.stderr)

    def test_no_connection_at_all_is_not_home(self):
        r = self.run_it("eth0", "up")
        self.assertEqual(self.open, [])
        self.assertIn("counts as away", r.stderr)

    def test_a_card_somebody_set_up_by_hand_stays_closed(self):
        self.zone("u-net", "")
        r = self.event("eth0", "up", CONNECTION_EXTERNAL="1")
        self.assertEqual(self.open, [])
        self.assertIn("not connected by NetworkManager", r.stderr)

    def test_a_card_is_closed_before_and_after_it_goes_down(self):
        for what in ("pre-down", "down"):
            self.put("set", "eth0\nwlan0\n")
            self.event("wlan0", what)
            self.assertEqual(self.open, ["eth0"])
        self.assertNotIn("connection show", self.read("nmcli.log"))   # no question to NetworkManager on the way down

    def test_up_is_the_second_try(self):
        self.zone("u-net", "")
        self.flag("no-add")
        r = self.event("eth0", "pre-up")
        self.assertEqual(self.open, [])
        self.assertIn("eth0 is home, but the firewall did not take it", r.stderr)
        self.flag("no-add", False)
        self.event("eth0", "up")
        self.assertEqual(self.open, ["eth0"])

    def test_a_card_that_cannot_be_closed_closes_all_and_then_leaves_the_network(self):
        self.zone("u-net", "away")
        self.put("set", "eth0\nwlan0\n")
        self.flag("no-destroy")
        r = self.event("wlan0", "pre-up")
        self.assertEqual(self.open, [])
        self.assertIn("every card is closed now", r.stderr)
        self.put("set", "wlan0\n")
        self.flag("no-flush")
        r = self.event("wlan0", "pre-up")
        self.assertIn("--wait 0 device disconnect wlan0", self.read("nmcli.log"))
        self.assertIn("taken off the network", r.stderr)

    def test_without_the_lock_it_still_closes_but_never_opens(self):
        self.flag("no-lock")
        self.zone("u-net", "")
        r = self.event("eth0", "pre-up")
        self.assertEqual(self.open, [])
        self.assertIn("stay closed", r.stderr)
        self.zone("u-net", "away")
        self.put("set", "eth0\n")
        self.event("eth0", "up")
        self.assertEqual(self.open, [])

    def test_a_lock_file_that_cannot_be_made_does_not_stop_the_closing(self):
        shutil.rmtree(os.path.join(self.d, "run"))
        self.put("set", "eth0\n")
        self.assertEqual(self.event("eth0", "down").returncode, 0)
        self.assertEqual(self.open, [])

    def test_names_that_could_change_a_command_and_other_events_do_nothing(self):
        self.zone("u-net", "")
        for card in ('eth0" }; flush ruleset; #', "eth*", "a" * 16, "eth0:1", "lo", ""):
            self.event(card, "up")
        for what in ("hostname", "connectivity-change", "dhcp4-change", "vpn-up", ""):
            self.event("eth0", what)
        self.assertEqual(self.read("nft.log"), "")
        self.assertEqual(self.open, [])

    # ---- --sync ----

    def test_sync_makes_the_list_match_what_is_connected(self):
        self.put("devices", "eth0:connected:u-net\nwlan0:connected:u-away\neth1:connecting (getting IP configuration):u-net\n"
                            "eth2:connected (externally):u-x\neth3:connecting (checking IP connectivity):u-net\n"
                            "usb0:disconnected:\ncni0:unmanaged:\n")
        self.zone("u-net", "")
        self.zone("u-away", "away")
        # wlan0 was home until now, gone0 was unplugged, eth3 has just been opened by "pre-up".
        self.put("set", "wlan0\ngone0\neth3\neth2\n")
        r = self.run_it("--sync")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(sorted(self.open), ["eth0", "eth3"])
        self.assertIn("eth0 is home but was closed: opening its doors", r.stderr)
        self.assertIn("wlan0 is not home: closing its doors", r.stderr)
        self.put("nft.log", "")
        self.run_it("--sync")                                  # nothing to do: only looks
        self.assertEqual(set(self.read("nft.log").splitlines()), {"list set inet onemind_host home_cards"})

    def test_sync_goes_round_again_when_a_mark_changes_while_it_runs(self):
        self.put("devices", "eth0:connected:u-net\n")
        self.zone("u-net", "")
        self.put("then", "away\n")                              # saved right after the first look
        self.put("set", "")
        os.utime(os.path.join(self.d, "etc"), (1, 1))
        self.put("zones/u-other", "")
        r = self.run_it("--sync")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.open, [])
        self.assertGreaterEqual(self.read("nmcli.log").count("device status"), 2)

    def test_sync_waits_for_networkmanager_then_closes_everything(self):
        self.put("devices", "eth0:connected:u-net\n")
        self.zone("u-net", "")
        self.put("set", "eth0\n")
        self.put("nm-down", "3")
        self.assertEqual(self.run_it("--sync").returncode, 0)
        self.assertEqual(self.open, ["eth0"])                  # a restart of NetworkManager shuts nobody out
        self.put("nm-down", "1000")
        r = self.run_it("--sync")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(self.open, [])
        self.assertIn("every card counts as away", r.stderr)

    def test_sync_says_when_the_firewall_is_not_there(self):
        self.put("devices", "eth0:connected:u-net\n")
        self.flag("no-table")
        r = self.run_it("--sync")
        self.assertEqual(r.returncode, 1)
        self.assertIn("cannot be read", r.stderr)

    # ---- --check, for the health gate ----

    def check(self):
        before = self.open
        r = self.run_it("--check")
        self.assertEqual(self.open, before, "the check changes nothing")
        return r.returncode, r.stdout.strip()

    def test_check_fails_only_for_a_connected_home_card_that_is_closed(self):
        self.zone("u-net", "")
        self.zone("u-away", "away")
        self.put("devices", "eth0:connected:u-net\nwlan0:connected:u-away\neth1:connecting (getting IP configuration):u-net\neth2:unavailable:\n")
        self.assertEqual(self.check(), (1, "eth0 is connected at home but its doors are closed"))
        self.put("set", "eth0\n")
        self.assertEqual(self.check(), (0, ""))
        self.put("devices", "wlan0:connected:u-away\n")        # only away, or no network at all: healthy
        self.assertEqual(self.check(), (0, ""))
        self.put("devices", "")
        self.assertEqual(self.check(), (0, ""))

    def test_check_fails_when_nothing_can_be_read(self):
        self.zone("u-net", "")
        self.put("devices", "eth0:connected:u-gone\n")
        self.assertEqual(self.check()[0], 1)
        self.flag("no-table")
        self.assertIn("list of home cards", self.check()[1])
        self.put("nm-down", "9")
        self.assertIn("NetworkManager does not answer", self.check()[1])


class HealthGate(unittest.TestCase):
    """An update that shuts the box out of its home network is not healthy: "fail G6" ends in image-bad, the way back."""

    def verdict(self, check, stack, away):
        d = tempfile.mkdtemp(prefix="gate-")
        self.addCleanup(shutil.rmtree, d)
        lib = os.path.join(d, "usr/lib/onemind")
        os.makedirs(lib)
        with open(os.path.join(lib, "network-stack"), "w") as f:
            f.write(stack + "\n")
        if away is not None:
            with open(os.path.join(lib, "onemind-away"), "w") as f:
                f.write("#!/bin/sh\n[ \"$1\" = --check ] || exit 9\n" + away)
            os.chmod(os.path.join(lib, "onemind-away"), 0o755)
        text = rd(f"os/gate/{check}")
        part = text[text.index("#     And reachable at home (WO-122)"):text.rindex('\necho "ok (')]
        script = 'fail() { echo "fail G$1: $2"; exit 1; }\nR=' + d + "\n" + part.replace("cat /usr/", f"cat {d}/usr/").replace("$(/usr/", f"$({d}/usr/") + "\necho ok\n"
        return subprocess.run(["/bin/bash", "-c", script], capture_output=True, text=True, timeout=30).stdout.strip()

    def test_both_checks(self):
        for check in ("onemind-k3s-check", "onemind-leaf-check"):
            with self.subTest(check=check):
                self.assertEqual(self.verdict(check, "networkmanager", "exit 0\n"), "ok")
                self.assertEqual(self.verdict(check, "networkmanager", "echo 'eth0 is closed'; exit 1\n"), "fail G6: eth0 is closed")
                self.assertEqual(self.verdict(check, "networkmanager", None), "fail G6: the home doors check does not run")
                self.assertEqual(self.verdict(check, "networkd", None), "ok")   # nothing is closed there


if __name__ == "__main__":
    unittest.main()
