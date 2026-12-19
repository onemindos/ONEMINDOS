// SPDX-License-Identifier: Apache-2.0

package relay

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

func pairingText(t *testing.T) string {
	return PairingV2{Host: "relay.example.org", Port: 51821, Key: b64hex(t, rfcPub), URL: "https://relay.example.org"}.String()
}

func TestPairingV2RoundTripAndRefusals(t *testing.T) {
	p, err := ParsePairingV2(pairingText(t))
	if err != nil || p.Endpoint() != "relay.example.org:51821" || p.URL != "https://relay.example.org" {
		t.Fatalf("parse = %+v, %v", p, err)
	}
	if _, err := ParsePairingV2(PairingV2{Host: "2001:db8::1", Port: 51821, Key: b64hex(t, rfcPub), URL: "https://relay.example.org"}.String()); err == nil {
		t.Fatal("a documentation IPv6 address is not public")
	}
	if p4, err := ParsePairingV2(PairingV2{Host: "8.8.8.8", Port: 51821, Key: b64hex(t, rfcPub), URL: "https://relay.example.org:8443"}.String()); err != nil || p4.Endpoint() != "8.8.8.8:51821" {
		t.Fatalf("a public IPv4 address with a URL port must pass: %+v %v", p4, err)
	}
	if p6, err := ParsePairingV2(PairingV2{Host: "2606:4700::1111", Port: 51821, Key: b64hex(t, rfcPub), URL: "https://[2606:4700::1111]"}.String()); err != nil || p6.Endpoint() != "[2606:4700::1111]:51821" {
		t.Fatalf("a public IPv6 address must pass with brackets in the endpoint: %+v %v", p6, err)
	}
	good := PairingV2{Host: "203.0.113.7", Port: 51821, Key: b64hex(t, rfcPub), URL: "https://relay.example.org:8443"}
	if _, err := ParsePairingV2(good.String()); err == nil {
		t.Fatal("203.0.113.0/24 is a documentation range, not a public address")
	}
	bad := map[string]string{
		"private host":   PairingV2{Host: "192.168.1.9", Port: 51821, Key: b64hex(t, rfcPub), URL: "https://relay.example.org"}.String(),
		"mesh host":      PairingV2{Host: "100.64.0.9", Port: 51821, Key: b64hex(t, rfcPub), URL: "https://relay.example.org"}.String(),
		"home name":      PairingV2{Host: "relay.local", Port: 51821, Key: b64hex(t, rfcPub), URL: "https://relay.example.org"}.String(),
		"internal name":  PairingV2{Host: "hub.onemind.internal", Port: 51821, Key: b64hex(t, rfcPub), URL: "https://relay.example.org"}.String(),
		"port 0":         PairingV2{Host: "relay.example.org", Port: 0, Key: b64hex(t, rfcPub), URL: "https://relay.example.org"}.String(),
		"bad key":        PairingV2{Host: "relay.example.org", Port: 51821, Key: "nope", URL: "https://relay.example.org"}.String(),
		"http url":       PairingV2{Host: "relay.example.org", Port: 51821, Key: b64hex(t, rfcPub), URL: "http://relay.example.org"}.String(),
		"url with path":  PairingV2{Host: "relay.example.org", Port: 51821, Key: b64hex(t, rfcPub), URL: "https://relay.example.org/x"}.String(),
		"url user":       PairingV2{Host: "relay.example.org", Port: 51821, Key: b64hex(t, rfcPub), URL: "https://a@relay.example.org"}.String(),
		"private url":    PairingV2{Host: "relay.example.org", Port: 51821, Key: b64hex(t, rfcPub), URL: "https://10.0.0.1"}.String(),
		"extra field":    pairingText(t) + "&code=x",
		"repeated field": pairingText(t) + "&port=1",
		"v1 text":        "onemind-relay:v1?addr=8.8.8.8&fp=" + strings.Repeat("a", 64) + "&code=" + strings.Repeat("A", 32),
		"line break":     strings.Replace(pairingText(t), "relay.example.org", "relay.example.org%0Aendpoint", 1),
	}
	for name, s := range bad {
		if _, err := ParsePairingV2(s); err == nil {
			t.Errorf("%s: must be refused: %s", name, s)
		}
	}
}

func TestRelayPairPrintsAValidTextWithItsOwnKey(t *testing.T) {
	d := t.TempDir()
	var out, errb bytes.Buffer
	if code := RunCLI([]string{"pair", "--host", "relay.example.org", "--key", filepath.Join(d, "wg.key")}, &out, &errb); code != 0 {
		t.Fatalf("exit %d: %s", code, errb.String())
	}
	line := strings.TrimSpace(out.String()[strings.Index(out.String(), PairingSchemeV2):])
	p, err := ParsePairingV2(line)
	if err != nil || p.Port != DefaultLinkPort || p.URL != "https://relay.example.org" {
		t.Fatalf("printed %q: %+v %v", line, p, err)
	}
	raw, _ := os.ReadFile(filepath.Join(d, "wg.key"))
	if pub, _ := PublicKey(strings.TrimSpace(string(raw))); pub != p.Key {
		t.Fatal("the pairing text must carry the relay's own public key")
	}
	if strings.Contains(out.String(), strings.TrimSpace(string(raw))) {
		t.Fatal("pair must never print the private key")
	}
	if code := RunCLI([]string{"pair", "--host", "192.168.1.5", "--key", filepath.Join(d, "wg.key")}, &out, &errb); code == 0 {
		t.Fatal("a home address must be refused on the relay too")
	}
}

func newHostLink(t *testing.T, nm string) (*HostLink, *[]string, *time.Time) {
	t.Helper()
	stack(t, nm)
	d := t.TempDir()
	hs := time.Time{}
	fakeWG(t, &hs)
	units := []string{}
	h := &HostLink{LinkPath: filepath.Join(d, "link.json"), KeyPath: filepath.Join(d, "wg.key"),
		Now: func() time.Time { return time.Unix(2_000_000_000, 0) }}
	h.Restart = func(_ context.Context, unit string) error {
		units = append(units, unit)
		switch unit {
		case UnitApplyNM, UnitApplyNetworkd:
			_, err := EnsureKey(h.KeyPath) // what the unit does on the first apply
			return err
		case UnitRemove:
			os.Remove(h.LinkPath)
			os.Remove(h.KeyPath)
		}
		return nil
	}
	return h, &units, &hs
}

func TestHostLinkSetSavesTheStandardHubSide(t *testing.T) {
	for _, nm := range []string{"networkmanager", "networkd"} {
		h, units, _ := newHostLink(t, nm)
		v, err := h.Set(context.Background(), pairingText(t))
		if err != nil {
			t.Fatal(err)
		}
		want := map[string]string{"networkmanager": UnitApplyNM, "networkd": UnitApplyNetworkd}[nm]
		if strings.Join(*units, ",") != want {
			t.Fatalf("%s: units %v, want %s", nm, *units, want)
		}
		l, err := LoadLink(h.LinkPath)
		if err != nil {
			t.Fatal(err)
		}
		if l.Address != HubLinkAddr || l.Endpoint != "relay.example.org:51821" || l.Keepalive != 25 ||
			strings.Join(l.AllowedIPs, ",") != "198.18.255.253/32" || l.URL != "https://relay.example.org" || l.ListenPort != 0 {
			t.Fatalf("saved link %+v", l)
		}
		if v.State != "connecting" || !validKey(v.HubKey) || v.HubAddress != HubLinkAddr || v.RelayAddress != RelaySideAddr {
			t.Fatalf("view %+v", v)
		}
		raw, _ := os.ReadFile(h.KeyPath)
		b, _ := json.Marshal(v)
		if strings.Contains(string(b), strings.TrimSpace(string(raw))) {
			t.Fatal("the view must never carry the private key")
		}
	}
}

func TestHostLinkStates(t *testing.T) {
	h, _, hs := newHostLink(t, "networkmanager")
	if v := h.View(); v.State != "none" {
		t.Fatalf("no link: %+v", v)
	}
	h.Set(context.Background(), pairingText(t))
	*hs = h.Now().Add(-30 * time.Second)
	if v := h.View(); v.State != "on" || v.LastHandshake == "" {
		t.Fatalf("fresh handshake: %+v", v)
	}
	*hs = h.Now().Add(-10 * time.Minute)
	if v := h.View(); v.State != "connecting" || !strings.Contains(v.Detail, "quiet") || v.LastHandshake == "" {
		t.Fatalf("stale handshake: %+v", v)
	}
}

func TestHostLinkRefusesABadPairingWithoutSavingOrApplying(t *testing.T) {
	h, units, _ := newHostLink(t, "networkmanager")
	if _, err := h.Set(context.Background(), "onemind-relay:v2?host=192.168.1.9&port=51821&key=x&url=https://a.example.org"); err == nil {
		t.Fatal("must refuse")
	}
	if _, err := os.Stat(h.LinkPath); !os.IsNotExist(err) || len(*units) != 0 {
		t.Fatalf("nothing may be saved or applied: %v", *units)
	}
}

func TestHostLinkRemove(t *testing.T) {
	h, units, _ := newHostLink(t, "networkmanager")
	if err := h.Remove(context.Background()); err != nil || len(*units) != 0 {
		t.Fatalf("removing nothing is a no-op: %v %v", err, *units)
	}
	h.Set(context.Background(), pairingText(t))
	if err := h.Remove(context.Background()); err != nil {
		t.Fatal(err)
	}
	if (*units)[len(*units)-1] != UnitRemove || h.View().State != "none" {
		t.Fatalf("units %v view %+v", *units, h.View())
	}
	h.Set(context.Background(), pairingText(t))
	h.Restart = func(context.Context, string) error { return nil } // the unit ran but left the link behind
	if err := h.Remove(context.Background()); err == nil {
		t.Fatal("a link still saved after removal must be reported")
	}
	h.Restart = func(context.Context, string) error { return errors.New("exit status 1") }
	if err := h.Remove(context.Background()); err == nil {
		t.Fatal("a failed removal unit must be reported")
	}
}

// The host service has no CAP_NET_ADMIN, so `wg show` fails there: it reads the handshake the check saved.
func TestHostLinkReadsTheCheckWhenWgIsDenied(t *testing.T) {
	h, _, _ := newHostLink(t, "networkmanager")
	h.Set(context.Background(), pairingText(t))
	orig := runCmd
	runCmd = func(name string, args ...string) (string, error) {
		if name == "wg" {
			return "", errors.New("Unable to access interface: Operation not permitted")
		}
		return "", nil
	}
	t.Cleanup(func() { runCmd = orig })
	h.StatePath = filepath.Join(t.TempDir(), "check.json")
	if v := h.View(); v.State != "connecting" || v.LastHandshake != "" {
		t.Fatalf("no check yet: %+v", v)
	}
	saveCheckState(h.StatePath, CheckState{LastHandshake: h.Now().Add(-90 * time.Second), CheckedAt: h.Now()})
	if v := h.View(); v.State != "on" {
		t.Fatalf("the check saw a fresh handshake: %+v", v)
	}
	saveCheckState(h.StatePath, CheckState{LastHandshake: h.Now().Add(-20 * time.Minute), CheckedAt: h.Now()})
	if v := h.View(); v.State != "connecting" || v.LastHandshake == "" {
		t.Fatalf("stale: %+v", v)
	}
}
