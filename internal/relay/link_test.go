// SPDX-License-Identifier: Apache-2.0

package relay

import (
	"bytes"
	"encoding/base64"
	"encoding/hex"
	"errors"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"testing"
	"time"
)

// RFC 7748 §6.1: Alice's X25519 private and public key. WireGuard keys are these 32 bytes in base64.
const (
	rfcPriv = "77076d0a7318a57d3c16c17251b26645df4c2f87ebc0992ab177fba51db92c2a"
	rfcPub  = "8520f0098930a754748b7ddcb43ef75a0dbf3a0d26381af4eba4a98eaa9b4e6a"
)

func b64hex(t *testing.T, h string) string {
	b, err := hex.DecodeString(h)
	if err != nil {
		t.Fatal(err)
	}
	return base64.StdEncoding.EncodeToString(b)
}

// hubSide dials the relay (documentation addresses, RFC 5737).
func hubSide(t *testing.T, key string) Link {
	return Link{Address: "192.0.2.2/30", PeerKey: b64hex(t, rfcPub), Endpoint: "203.0.113.7:51821",
		AllowedIPs: []string{"192.0.2.1/32"}, Keepalive: 25, KeyFile: key}
}

func TestPublicKeyMatchesRFC7748(t *testing.T) {
	pub, err := PublicKey(b64hex(t, rfcPriv))
	if err != nil || pub != b64hex(t, rfcPub) {
		t.Fatalf("PublicKey = %q, %v; want %q (what `wg pubkey` prints)", pub, err, b64hex(t, rfcPub))
	}
	if _, err := PublicKey("not a key"); err == nil {
		t.Fatal("a bad key file must be refused")
	}
}

func TestEnsureKeyIsMadeOnceAndPrivate(t *testing.T) {
	path := filepath.Join(t.TempDir(), "relay", "wg.key")
	pub, err := EnsureKey(path)
	if err != nil || !validKey(pub) {
		t.Fatalf("EnsureKey = %q, %v", pub, err)
	}
	st, _ := os.Stat(path)
	if st.Mode().Perm() != 0o640 {
		t.Fatalf("key file mode %v, want 0640 (root:systemd-network reads it)", st.Mode().Perm())
	}
	if dst, _ := os.Stat(filepath.Dir(path)); dst.Mode().Perm() != 0o750 {
		t.Fatalf("key folder mode %v, want 0750 (networkd, running as systemd-network, must reach the key)", dst.Mode().Perm())
	}
	os.Chmod(path, 0o644)
	os.Chmod(filepath.Dir(path), 0o700)
	again, _ := EnsureKey(path)
	if again != pub {
		t.Fatal("a second call must keep the key, not make a new one")
	}
	if st, _ := os.Stat(path); st.Mode().Perm() != 0o640 {
		t.Fatalf("a world-readable key file must be narrowed to 0640, got %v", st.Mode().Perm())
	}
	if dst, _ := os.Stat(filepath.Dir(path)); dst.Mode().Perm() != 0o750 {
		t.Fatalf("a relay folder made 0700 by relay init must open to 0750 for networkd, got %v", dst.Mode().Perm())
	}
	raw, _ := os.ReadFile(path)
	if strings.Contains(hubSide(t, path).NetDev(), strings.TrimSpace(string(raw))) {
		t.Fatal("the private key must never be written into the .netdev")
	}
}

func TestRenderHubSide(t *testing.T) {
	dir := t.TempDir()
	l := hubSide(t, "/data/onemind/relay/wg.key")
	changed, err := l.Render(dir)
	if err != nil || !changed {
		t.Fatalf("Render = %v, %v", changed, err)
	}
	netdev, _ := os.ReadFile(filepath.Join(dir, "90-onemind-relay.netdev"))
	for _, line := range []string{"[NetDev]\nName=om-relay\nKind=wireguard\n", "PrivateKeyFile=/data/onemind/relay/wg.key\n",
		"[WireGuardPeer]\nPublicKey=" + b64hex(t, rfcPub) + "\n", "Endpoint=203.0.113.7:51821\n",
		"AllowedIPs=192.0.2.1/32\n", "PersistentKeepalive=25\n"} {
		if !strings.Contains(string(netdev), line) {
			t.Errorf(".netdev lacks %q:\n%s", line, netdev)
		}
	}
	if strings.Contains(string(netdev), "ListenPort=") {
		t.Error("the dialing side listens on no fixed port")
	}
	network, _ := os.ReadFile(filepath.Join(dir, "90-onemind-relay.network"))
	if string(network) != l.Network() || !strings.Contains(string(network), "[Match]\nName=om-relay\n\n[Network]\nAddress=192.0.2.2/30\n") {
		t.Fatalf(".network = %q", network)
	}
	for _, bad := range []string{"Gateway=", "DNS=", "DHCP="} {
		if strings.Contains(string(network), bad) {
			t.Errorf(".network must not route or resolve through the relay (%s)", bad)
		}
	}
	if changed, _ := l.Render(dir); changed {
		t.Fatal("rendering the same link twice must change nothing (no needless networkd reload)")
	}
	if !RemoveRendered(dir) || RemoveRendered(dir) {
		t.Fatal("RemoveRendered reports whether a file was there")
	}
}

func TestRenderRelaySide(t *testing.T) {
	l := Link{Address: "192.0.2.1/30", PeerKey: b64hex(t, rfcPub), ListenPort: 51821, AllowedIPs: []string{"192.0.2.2/32"},
		KeyFile: "/data/onemind/relay/wg.key"}
	nd := l.NetDev()
	if !strings.Contains(nd, "ListenPort=51821\n") || strings.Contains(nd, "Endpoint=") || strings.Contains(nd, "PersistentKeepalive") {
		t.Fatalf("relay side .netdev:\n%s", nd)
	}
}

func TestValidateRefusesBadLinks(t *testing.T) {
	cases := map[string]func(*Link){
		"address":        func(l *Link) { l.Address = "192.0.2.2" },
		"peer key":       func(l *Link) { l.PeerKey = "short" },
		"neither side":   func(l *Link) { l.Endpoint, l.ListenPort = "", 0 },
		"endpoint":       func(l *Link) { l.Endpoint = "203.0.113.7" },
		"allowed empty":  func(l *Link) { l.AllowedIPs = nil },
		"route all":      func(l *Link) { l.AllowedIPs = []string{"0.0.0.0/0"} },
		"route all v6":   func(l *Link) { l.AllowedIPs = []string{"::/0"} },
		"relative key":   func(l *Link) { l.KeyFile = "wg.key" },
		"keepalive":      func(l *Link) { l.Keepalive = 99999 },
		"newline inject": func(l *Link) { l.Endpoint = "203.0.113.7:51821\nPostUp=x" },
		"key inject":     func(l *Link) { l.KeyFile = "/data/k\n[WireGuardPeer]" },
	}
	for name, mutate := range cases {
		l := hubSide(t, "/data/onemind/relay/wg.key")
		mutate(&l)
		if err := l.Validate(); err == nil {
			t.Errorf("%s: Validate accepted %+v", name, l)
		}
	}
	ok := hubSide(t, "/data/onemind/relay/wg.key")
	if err := ok.Validate(); err != nil {
		t.Fatal(err)
	}
}

func TestSaveLoadRoundTrip(t *testing.T) {
	path := filepath.Join(t.TempDir(), "link.json")
	l := hubSide(t, "/data/onemind/relay/wg.key")
	if err := l.Save(path); err != nil {
		t.Fatal(err)
	}
	got, err := LoadLink(path)
	if err != nil || got.NetDev() != l.NetDev() {
		t.Fatalf("LoadLink = %+v, %v", got, err)
	}
	os.WriteFile(path, []byte(`{"address":"192.0.2.2/30","extra":1}`), 0o600)
	if _, err := LoadLink(path); err == nil {
		t.Fatal("unknown fields must be refused")
	}
}

func TestParseWGAndDescribe(t *testing.T) {
	peer := b64hex(t, rfcPub)
	now := time.Unix(1_800_000_000, 0)
	hs := peer + "\t" + "1799999988\n"
	ep := peer + "\t203.0.113.7:51821\n"
	tr := peer + "\t1520\t2280\n"
	ps := ParseWG(hs, ep, tr)
	if len(ps) != 1 || ps[0].Endpoint != "203.0.113.7:51821" || ps[0].RxBytes != 1520 || ps[0].TxBytes != 2280 {
		t.Fatalf("ParseWG = %+v", ps)
	}
	if d := ps[0].Describe(now); !strings.Contains(d, "last handshake 12s ago (fresh)") || !strings.Contains(d, "at 203.0.113.7:51821") {
		t.Fatalf("Describe = %q", d)
	}
	if d := ps[0].Describe(now.Add(10 * time.Minute)); !strings.Contains(d, "stale") {
		t.Fatalf("an old handshake must read stale: %q", d)
	}
	never := ParseWG(peer+"\t0\n", peer+"\t(none)\n", peer+"\t0\t0\n")
	if d := never[0].Describe(now); !strings.Contains(d, "no handshake yet") || !strings.Contains(d, "no endpoint yet") {
		t.Fatalf("Describe = %q", d)
	}
}

// fakeHost records host tool calls and answers `wg show` like a link with a fresh handshake.
func fakeHost(t *testing.T, wgErr error) *[]string {
	calls := []string{}
	orig := runCmd
	runCmd = func(name string, args ...string) (string, error) {
		calls = append(calls, name+" "+strings.Join(args, " "))
		if name == "wg" {
			if wgErr != nil {
				return "", wgErr
			}
			peer := b64hex(t, rfcPub)
			switch args[len(args)-1] {
			case "latest-handshakes":
				return peer + "\t" + strconv.FormatInt(time.Now().Unix()-5, 10) + "\n", nil
			case "endpoints":
				return peer + "\t203.0.113.7:51821\n", nil
			case "transfer":
				return peer + "\t100\t200\n", nil
			}
		}
		return "", nil
	}
	t.Cleanup(func() { runCmd = orig })
	return &calls
}

func TestCLISetRendersAndReloads(t *testing.T) {
	calls := fakeHost(t, nil)
	d := t.TempDir()
	stack := filepath.Join(d, "network-stack")
	os.WriteFile(stack, []byte("networkd\n"), 0o644)
	orig := networkStackFile
	networkStackFile = stack
	t.Cleanup(func() { networkStackFile = orig })
	var out, errb bytes.Buffer
	args := []string{"link", "set", "--key", filepath.Join(d, "wg.key"), "--link", filepath.Join(d, "link.json"), "--dir", filepath.Join(d, "net"),
		"--address", "192.0.2.2/30", "--peer-key", b64hex(t, rfcPub), "--endpoint", "203.0.113.7:51821", "--allowed", "192.0.2.1/32"}
	if code := RunCLI(args, &out, &errb); code != 0 {
		t.Fatalf("exit %d: %s", code, errb.String())
	}
	nd, _ := os.ReadFile(filepath.Join(d, "net", "90-onemind-relay.netdev"))
	if !strings.Contains(string(nd), "PersistentKeepalive=25") {
		t.Fatalf("the dialing side gets keepalive 25 by default:\n%s", nd)
	}
	if !strings.Contains(out.String(), "public key") || !strings.Contains(strings.Join(*calls, ";"), "networkctl reload") {
		t.Fatalf("out %q calls %v", out.String(), *calls)
	}
	os.WriteFile(stack, []byte("networkmanager\n"), 0o644)
	if code := RunCLI([]string{"link", "apply", "--link", filepath.Join(d, "link.json"), "--dir", filepath.Join(d, "net")}, &out, &errb); code == 0 ||
		!strings.Contains(errb.String(), "NetworkManager") {
		t.Fatalf("a NetworkManager board must be refused clearly: %q", errb.String())
	}
}

func TestLinkStatusLines(t *testing.T) {
	d := t.TempDir()
	path := filepath.Join(d, "link.json")
	var out bytes.Buffer
	linkStatus(&out, time.Now(), path)
	if out.String() != "WireGuard link: none on this machine.\n" {
		t.Fatalf("status = %q", out.String())
	}
	l := hubSide(t, filepath.Join(d, "wg.key"))
	if err := l.Save(path); err != nil {
		t.Fatal(err)
	}
	calls := fakeHost(t, nil)
	out.Reset()
	linkStatus(&out, time.Now(), path)
	if !strings.Contains(out.String(), "WireGuard link om-relay: peer ") || !strings.Contains(out.String(), "(fresh)") {
		t.Fatalf("status = %q", out.String())
	}
	if strings.Contains(strings.Join(*calls, ";"), "dump") {
		t.Fatal("status must never call `wg show dump`: it prints the private key")
	}
	fakeHost(t, errors.New("exit status 1"))
	out.Reset()
	linkStatus(&out, time.Now(), path)
	if !strings.Contains(out.String(), "wireguard-tools installed?") {
		t.Fatalf("status = %q", out.String())
	}
}
