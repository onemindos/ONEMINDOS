// SPDX-License-Identifier: Apache-2.0

package relay

import (
	"bytes"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"testing"
	"time"
)

// stack points networkStackFile at a temp file saying which network stack the board runs.
func stack(t *testing.T, name string) {
	t.Helper()
	p := filepath.Join(t.TempDir(), "network-stack")
	if err := os.WriteFile(p, []byte(name+"\n"), 0o644); err != nil {
		t.Fatal(err)
	}
	orig := networkStackFile
	networkStackFile = p
	t.Cleanup(func() { networkStackFile = orig })
}

// fakeWG records every host command and answers `wg show ... latest-handshakes` with the given handshake
// (zero: never). It returns the calls so far.
func fakeWG(t *testing.T, handshake *time.Time) *[]string {
	t.Helper()
	calls := []string{}
	orig := runCmd
	runCmd = func(name string, args ...string) (string, error) {
		calls = append(calls, name+" "+strings.Join(args, " "))
		if name == "wg" && args[len(args)-1] == "latest-handshakes" {
			ts := int64(0)
			if !handshake.IsZero() {
				ts = handshake.Unix()
			}
			return b64hex(t, rfcPub) + "\t" + strconv.FormatInt(ts, 10) + "\n", nil
		}
		return "", nil
	}
	t.Cleanup(func() { runCmd = orig })
	return &calls
}

func writeKey(t *testing.T, dir string) (path, priv string) {
	t.Helper()
	path, priv = filepath.Join(dir, "wg.key"), b64hex(t, rfcPriv)
	if err := os.WriteFile(path, []byte(priv+"\n"), 0o640); err != nil {
		t.Fatal(err)
	}
	return path, priv
}

func TestNMKeyfileHubSide(t *testing.T) {
	d := t.TempDir()
	key, priv := writeKey(t, d)
	l := hubSide(t, key)
	changed, err := l.RenderNM(filepath.Join(d, "nm"))
	if err != nil || !changed {
		t.Fatalf("RenderNM = %v, %v", changed, err)
	}
	path := filepath.Join(d, "nm", "om-relay.nmconnection")
	st, _ := os.Stat(path)
	if st.Mode().Perm() != 0o600 {
		t.Fatalf("keyfile mode %v, want 0600 (NetworkManager ignores a wider keyfile, and it holds the key)", st.Mode().Perm())
	}
	body, _ := os.ReadFile(path)
	for _, want := range []string{"type=wireguard", "interface-name=om-relay", "autoconnect=true", "autoconnect-retries=0",
		"private-key=" + priv, "private-key-flags=0", "[wireguard-peer." + b64hex(t, rfcPub) + "]", "endpoint=203.0.113.7:51821",
		"allowed-ips=192.0.2.1/32;", "persistent-keepalive=25", "method=manual", "address1=192.0.2.2/30",
		"never-default=true", "ignore-auto-dns=true"} {
		if !strings.Contains(string(body), want+"\n") {
			t.Fatalf("keyfile lacks %q:\n%s", want, body)
		}
	}
	if strings.Contains(string(body), "listen-port") {
		t.Fatal("the dialing hub side listens on no fixed port")
	}
	if changed, err := l.RenderNM(filepath.Join(d, "nm")); err != nil || changed {
		t.Fatalf("a second render of the same link must change nothing: %v, %v", changed, err)
	}
}

func TestNMKeyfileRefusesBadKeyAndBadLink(t *testing.T) {
	d := t.TempDir()
	key := filepath.Join(d, "wg.key")
	os.WriteFile(key, []byte("not a key\n"), 0o640)
	l := hubSide(t, key)
	if _, err := l.NMKeyfile(); err == nil {
		t.Fatal("a key file without a WireGuard key must be refused")
	}
	l = hubSide(t, filepath.Join(d, "missing"))
	if _, err := l.NMKeyfile(); err == nil || !strings.Contains(err.Error(), "relay link key") {
		t.Fatalf("a missing key must say how to make one: %v", err)
	}
	key, _ = writeKey(t, d)
	l = hubSide(t, key)
	l.AllowedIPs = []string{"0.0.0.0/0"}
	if _, err := l.NMKeyfile(); err == nil {
		t.Fatal("a link routing everything through the relay must be refused on NetworkManager too")
	}
	l = hubSide(t, key)
	l.Endpoint = "203.0.113.7:51821\nprivate-key=x"
	if _, err := l.NMKeyfile(); err == nil {
		t.Fatal("a line break in the endpoint must be refused (keyfile injection)")
	}
}

// The founder's requirement for PR1: the private key never shows in logs, argv, the environment or the
// NetworkManager connection listing. Run the whole life of a link on a NetworkManager board and look.
func TestPrivateKeyNeverLeavesItsFiles(t *testing.T) {
	stack(t, "networkmanager")
	d := t.TempDir()
	hs := time.Now().Add(-10 * time.Second)
	calls := fakeWG(t, &hs)
	var out, errb bytes.Buffer
	common := []string{"--key", filepath.Join(d, "wg.key"), "--link", filepath.Join(d, "link.json"),
		"--nm-dir", filepath.Join(d, "nm"), "--state", filepath.Join(d, "check.json")}
	run := func(args ...string) {
		t.Helper()
		if code := RunCLI(append(args, common...), &out, &errb); code != 0 {
			t.Fatalf("%v: exit %d: %s", args, code, errb.String())
		}
	}
	run("link", "set", "--address", "192.0.2.2/30", "--peer-key", b64hex(t, rfcPub), "--endpoint", "203.0.113.7:51821", "--allowed", "192.0.2.1/32")
	run("link", "apply-nm")
	run("link", "check")
	if code := RunCLI([]string{"status", "--config", filepath.Join(d, "none.json")}, &out, &errb); code != 0 {
		t.Fatalf("status: %s", errb.String())
	}
	raw, err := os.ReadFile(filepath.Join(d, "wg.key"))
	if err != nil {
		t.Fatal(err)
	}
	priv := strings.TrimSpace(string(raw))
	// The key is in exactly two files: its own and NetworkManager's 0600 runtime keyfile.
	if nm, _ := os.ReadFile(filepath.Join(d, "nm", "om-relay.nmconnection")); !strings.Contains(string(nm), "private-key="+priv) {
		t.Fatal("NetworkManager's keyfile must carry the key (NetworkManager has no key-file option)")
	}
	for _, c := range *calls {
		if strings.Contains(c, priv) {
			t.Fatalf("the private key reached a command line: %q", c)
		}
		if strings.Contains(c, "dump") || strings.Contains(c, "show-secrets") || strings.HasPrefix(c, "nmcli -s") {
			t.Fatalf("a command that prints secrets was run: %q", c)
		}
	}
	joined := strings.Join(*calls, ";")
	for _, want := range []string{"nmcli connection load " + filepath.Join(d, "nm", "om-relay.nmconnection"), "nmcli connection up om-relay"} {
		if !strings.Contains(joined, want) {
			t.Fatalf("missing %q in %v", want, *calls)
		}
	}
	if strings.Contains(joined, "networkctl") {
		t.Fatalf("a NetworkManager board must not call networkctl: %v", *calls)
	}
	if strings.Contains(out.String()+errb.String(), priv) {
		t.Fatal("the private key reached the command's output (logs)")
	}
	for _, e := range os.Environ() {
		if strings.Contains(e, priv) {
			t.Fatalf("the private key reached the environment: %s", strings.SplitN(e, "=", 2)[0])
		}
	}
	if b, _ := os.ReadFile(filepath.Join(d, "link.json")); strings.Contains(string(b), priv) {
		t.Fatal("the saved link must name the key file, never hold the key")
	}
	if b, _ := os.ReadFile(filepath.Join(d, "check.json")); strings.Contains(string(b), priv) {
		t.Fatal("the check state must not hold the key")
	}
	// The listing: the key is system-owned (flags 0), which nmcli hides without --show-secrets, and no call
	// here can pass that flag.
	for _, bad := range [][]string{{"connection", "show", "-s", "om-relay"}, {"--show-secrets", "connection", "show"}, {"-a", "connection", "up"}} {
		if _, err := nmcli(bad...); err == nil {
			t.Fatalf("nmcli %v must be refused", bad)
		}
	}
	run("link", "remove")
	for _, p := range []string{"wg.key", "link.json", "check.json", filepath.Join("nm", "om-relay.nmconnection")} {
		if _, err := os.Stat(filepath.Join(d, p)); !os.IsNotExist(err) {
			t.Fatalf("remove left %s behind", p)
		}
	}
	if !strings.Contains(strings.Join(*calls, ";"), "nmcli connection delete om-relay") {
		t.Fatalf("remove must delete the NetworkManager connection: %v", *calls)
	}
}

func TestNoSourceAsksForSecrets(t *testing.T) {
	files, _ := filepath.Glob("*.go")
	for _, f := range files {
		if strings.HasSuffix(f, "_test.go") {
			continue
		}
		b, _ := os.ReadFile(f)
		for _, bad := range []string{`"dump"`, `"--show-secrets"`, `"-s"`} {
			if strings.Contains(string(b), bad) && f != "nm.go" {
				t.Fatalf("%s uses %s, which can print the private key", f, bad)
			}
		}
	}
}

func TestApplyNMOnlyOnNetworkManagerBoards(t *testing.T) {
	stack(t, "networkd")
	fakeWG(t, &time.Time{})
	var out, errb bytes.Buffer
	if code := RunCLI([]string{"link", "apply-nm", "--link", filepath.Join(t.TempDir(), "link.json")}, &out, &errb); code == 0 ||
		!strings.Contains(errb.String(), "systemd-networkd") {
		t.Fatalf("apply-nm on a networkd board must be refused clearly: %q", errb.String())
	}
}

func TestBackoffDoublesToThirtyMinutes(t *testing.T) {
	want := []time.Duration{0, time.Minute, 2 * time.Minute, 4 * time.Minute, 8 * time.Minute, 16 * time.Minute, 30 * time.Minute, 30 * time.Minute}
	for n, w := range want {
		if got := Backoff(n); got != w {
			t.Fatalf("Backoff(%d) = %s, want %s", n, got, w)
		}
	}
	if Backoff(1000) != BackoffMax {
		t.Fatal("the backoff must stay at its cap, never overflow")
	}
}

// The founder's requirement for PR1: the timer cannot loop fast while the relay is down. Fire the check
// every 10 seconds for a day with a dead relay and count how often the link is brought up again.
func TestCheckCannotLoopFastWhenRelayIsDown(t *testing.T) {
	for _, nm := range []bool{true, false} {
		d := t.TempDir()
		key, _ := writeKey(t, d)
		l := hubSide(t, key)
		linkPath, statePath := filepath.Join(d, "link.json"), filepath.Join(d, "check.json")
		if err := l.Save(linkPath); err != nil {
			t.Fatal(err)
		}
		never := time.Time{}
		calls := fakeWG(t, &never)
		start := time.Date(2026, 12, 14, 0, 0, 0, 0, time.UTC)
		var tries []time.Time
		var out bytes.Buffer
		for now := start; now.Before(start.Add(24 * time.Hour)); now = now.Add(10 * time.Second) {
			before := len(*calls)
			if err := checkLink(now, linkPath, statePath, nm, &out); err != nil {
				t.Fatal(err)
			}
			for _, c := range (*calls)[before:] {
				if strings.HasPrefix(c, "nmcli connection up") || strings.HasPrefix(c, "networkctl reload") {
					tries = append(tries, now)
				}
			}
		}
		for i := 1; i < len(tries); i++ {
			if gap := tries[i].Sub(tries[i-1]); gap < Backoff(i) {
				t.Fatalf("nm=%v: try %d came %s after the one before, want at least %s", nm, i+1, gap, Backoff(i))
			}
		}
		// 1+2+4+8+16 minutes, then every 30: 6 tries in the first hour or so, then 2 an hour.
		if len(tries) > 6+2*24 {
			t.Fatalf("nm=%v: %d tries in a day with the relay down; the backoff should allow at most %d", nm, len(tries), 6+2*24)
		}
		if len(tries) < 40 {
			t.Fatalf("nm=%v: only %d tries in a day; the check must keep trying (every 30 minutes at most)", nm, len(tries))
		}
		st := loadCheckState(statePath)
		if st.Failures != len(tries) {
			t.Fatalf("state says %d failures, saw %d tries", st.Failures, len(tries))
		}
	}
}

func TestCheckResetsWhenTheRelayIsBack(t *testing.T) {
	d := t.TempDir()
	key, _ := writeKey(t, d)
	l := hubSide(t, key)
	linkPath, statePath := filepath.Join(d, "link.json"), filepath.Join(d, "check.json")
	l.Save(linkPath)
	now := time.Date(2026, 12, 14, 0, 0, 0, 0, time.UTC)
	hs := now.Add(-10 * time.Minute)
	calls := fakeWG(t, &hs)
	var out bytes.Buffer
	checkLink(now, linkPath, statePath, true, &out)
	if st := loadCheckState(statePath); st.Failures != 1 || !st.NextTry.Equal(now.Add(time.Minute)) {
		t.Fatalf("stale handshake: state %+v", st)
	}
	if !strings.Contains(out.String(), "afresh") {
		t.Fatalf("out = %q", out.String())
	}
	hs = now.Add(50 * time.Second)
	n := len(*calls)
	out.Reset()
	checkLink(now.Add(time.Minute), linkPath, statePath, true, &out)
	if st := loadCheckState(statePath); st.Failures != 0 || !st.NextTry.IsZero() {
		t.Fatalf("a fresh handshake must reset the backoff: %+v", st)
	}
	for _, c := range (*calls)[n:] {
		if strings.HasPrefix(c, "nmcli connection up") {
			t.Fatal("a fresh link must be left alone")
		}
	}
	if !strings.Contains(out.String(), "is back") {
		t.Fatalf("out = %q", out.String())
	}
}

func TestCheckLeavesTheRelaySideAndNoLinkAlone(t *testing.T) {
	d := t.TempDir()
	calls := fakeWG(t, &time.Time{})
	var out bytes.Buffer
	if err := checkLink(time.Now(), filepath.Join(d, "none.json"), filepath.Join(d, "s.json"), true, &out); err != nil ||
		!strings.Contains(out.String(), "nothing to check") {
		t.Fatalf("no link: %v %q", err, out.String())
	}
	key, _ := writeKey(t, d)
	relay := Link{Address: "192.0.2.1/30", PeerKey: b64hex(t, rfcPub), ListenPort: 51821, AllowedIPs: []string{"192.0.2.2/32"}, KeyFile: key}
	relay.Save(filepath.Join(d, "link.json"))
	out.Reset()
	if err := checkLink(time.Now(), filepath.Join(d, "link.json"), filepath.Join(d, "s.json"), true, &out); err != nil || !strings.Contains(out.String(), "the hub dials it") {
		t.Fatalf("relay side: %v %q", err, out.String())
	}
	if len(*calls) != 0 {
		t.Fatalf("nothing may run on the relay side or with no link: %v", *calls)
	}
}
