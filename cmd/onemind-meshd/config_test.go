// SPDX-License-Identifier: Apache-2.0

package main

import (
	"bytes"
	"encoding/json"
	"io"
	"net/netip"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func validArgs() []string {
	return []string{"--login-server", "https://hub.onemind.internal:8444", "--state-dir", "/var/onemind/mesh", "--box", "100.64.0.1:8443"}
}

func without(args []string, flag string) []string {
	var out []string
	for i := 0; i < len(args); i++ {
		if args[i] == flag {
			i++
			continue
		}
		out = append(out, args[i])
	}
	return out
}

func TestNoLoginServerIsRefused(t *testing.T) {
	_, err := ParseArgs(without(validArgs(), "--login-server"), io.Discard)
	if err == nil || !strings.Contains(err.Error(), "no default") {
		t.Fatalf("want a refusal naming the missing default, got %v", err)
	}
	_, err = ParseArgs(append(without(validArgs(), "--login-server"), "--login-server", "  "), io.Discard)
	if err == nil {
		t.Fatal("a blank login server must be refused")
	}
}

func TestTheEnvironmentCannotSupplyTheControlURL(t *testing.T) {
	t.Setenv("TS_CONTROL_URL", "https://hub.onemind.internal:8444")
	t.Setenv("TS_AUTHKEY", "hskey-from-env")
	t.Setenv("ts_debug_anything", "1")
	if _, err := ParseArgs(without(validArgs(), "--login-server"), io.Discard); err == nil {
		t.Fatal("TS_CONTROL_URL must not stand in for --login-server")
	}
	ScrubEnv()
	for _, kv := range os.Environ() {
		if strings.HasPrefix(strings.ToUpper(kv), "TS_") {
			t.Errorf("ScrubEnv left %s", kv)
		}
	}
}

func TestTheDefaultControlURLIsImpossible(t *testing.T) {
	for _, bad := range []string{
		HardenedDefault, "https://controlplane.invalid:443", "https://anything.invalid",
		"https://controlplane.tailscale.com", "https://login.tailscale.com", "https://LOGIN.Tailscale.com.",
		"https://log.tailscale.io", "https://derp1.tailscale.com", "https://pkgs.tailscale.com",
		"https://box.tail1234." + "ts.net", "https://tailscale.net",
	} {
		if _, err := CheckLoginServer(bad); err == nil {
			t.Errorf("%s must be refused", bad)
		}
	}
}

func TestLoginServerShape(t *testing.T) {
	for in, want := range map[string]string{
		"https://hub.onemind.internal:8444":  "https://hub.onemind.internal:8444",
		"https://Hub.OneMind.Internal:8444/": "https://hub.onemind.internal:8444",
		"https://mesh.example.org":           "https://mesh.example.org",
		"https://192.0.2.10:8444":            "https://192.0.2.10:8444",
		"https://[2001:db8::1]:8444":         "https://[2001:db8::1]:8444",
		"https://not-tailscale.com.example":  "https://not-tailscale.com.example",
	} {
		got, err := CheckLoginServer(in)
		if err != nil || got != want {
			t.Errorf("CheckLoginServer(%q) = %q, %v; want %q", in, got, err, want)
		}
	}
	for _, bad := range []string{
		"http://hub.onemind.internal:8444", "hub.onemind.internal:8444", "https://", "https://:8444",
		"https://user" + "@hub.onemind.internal", "https://hub.onemind.internal/path", "https://hub.onemind.internal?x=1",
		"https://hub.onemind.internal#f", "https://hub.onemind.internal:0", "https://hub.onemind.internal:70000",
		"https://hub.onemind.internal:http", "--login-server=https://x", "https://hub.onemind.internal?",
	} {
		if _, err := CheckLoginServer(bad); err == nil {
			t.Errorf("%q must be refused", bad)
		}
	}
}

func TestBoxMustBeAMeshAddress(t *testing.T) {
	for in, want := range map[string]string{
		"100.64.0.1:8443":          "100.64.0.1:8443",
		"100.127.255.254:443":      "100.127.255.254:443",
		"[fd7a:115c:a1e0::5]:8443": "[fd7a:115c:a1e0::5]:8443",
		"[::ffff:100.64.0.1]:8443": "100.64.0.1:8443",
	} {
		got, err := CheckBox(in)
		if err != nil || got.String() != want {
			t.Errorf("CheckBox(%q) = %v, %v; want %s", in, got, err, want)
		}
	}
	for _, bad := range []string{
		"", "100.64.0.1", "100.64.0.1:0", "hub.onemind.internal:8443", "192.0.2.10:8443", "100.128.0.1:8443",
		"100.63.255.255:8443", "8.8.8.8:443", "[fd7a:115c:a1e1::1]:8443", "[fe80::1%en0]:8443", "127.0.0.1:8443",
	} {
		if _, err := CheckBox(bad); err == nil {
			t.Errorf("%q must be refused", bad)
		}
	}
}

func TestParseArgsRefusals(t *testing.T) {
	c, err := ParseArgs(validArgs(), io.Discard)
	if err != nil {
		t.Fatal(err)
	}
	if c.LoginServer != "https://hub.onemind.internal:8444" || c.Box != netip.MustParseAddrPort("100.64.0.1:8443") || c.BoxPort != 8443 || c.Hostname != "onemind-desktop" {
		t.Fatalf("parsed %+v", c)
	}
	c, err = ParseArgs(without(validArgs(), "--box"), io.Discard)
	if err != nil || c.Box.IsValid() || c.BoxPort != 443 {
		t.Fatalf("without --box the box is learned later, on port 443: %+v %v", c, err)
	}
	cases := map[string][]string{
		"no state dir":       without(validArgs(), "--state-dir"),
		"relative state dir": append(without(validArgs(), "--state-dir"), "--state-dir", "mesh"),
		"box outside mesh":   append(without(validArgs(), "--box"), "--box", "192.0.2.1:443"),
		"box port zero":      append(without(validArgs(), "--box"), "--box-port", "0"),
		"box port too big":   append(without(validArgs(), "--box"), "--box-port", "70000"),
		"bad hostname":       append(validArgs(), "--hostname", "Zeus Mac"),
		"relative key file":  append(validArgs(), "--auth-key-file", "key"),
		"relative ca file":   append(validArgs(), "--ca-file", "ca.pem"),
		"stray argument":     append(validArgs(), "up"),
		"unknown flag":       append(validArgs(), "--control-url", "https://x"),
	}
	for name, args := range cases {
		if _, err := ParseArgs(args, io.Discard); err == nil {
			t.Errorf("%s: must be refused", name)
		}
	}
}

func TestTheKeyFileIsReadOnceAndDeleted(t *testing.T) {
	dir := t.TempDir()
	f := filepath.Join(dir, "k")
	if err := os.WriteFile(f, []byte("hskey-auth-AbC_123\n"), 0o600); err != nil {
		t.Fatal(err)
	}
	k, err := ReadAuthKey(f)
	if err != nil || k != "hskey-auth-AbC_123" {
		t.Fatalf("got %q, %v", k, err)
	}
	if _, err := os.Stat(f); !os.IsNotExist(err) {
		t.Fatal("the key file must be gone after it was read")
	}
	if err := os.WriteFile(f, []byte("$(rm -rf /)"), 0o600); err != nil {
		t.Fatal(err)
	}
	if _, err := ReadAuthKey(f); err == nil {
		t.Fatal("a key the box did not mint must be refused")
	}
	if _, err := os.Stat(f); !os.IsNotExist(err) {
		t.Fatal("a refused key file must be deleted too")
	}
	if k, err := ReadAuthKey(""); err != nil || k != "" {
		t.Fatal("no key file means no key")
	}
}

// The repo build (main_stub.go) has no node: its self-test must fail, and a fully hardened set of facts
// must pass, so the self-test can tell the two apart.
func TestSelfTestTellsTheHardenedBuildApart(t *testing.T) {
	var out bytes.Buffer
	if SelfTest(&out, BuildFacts{}) == 0 {
		t.Fatal("the stub build must fail its self-test")
	}
	feats := map[string]bool{}
	for _, f := range OmittedFeatures {
		feats[f] = false
	}
	good := BuildFacts{Pinned: true, DefaultControlURL: HardenedDefault, Features: feats, IsTailscaleIP: IsMeshAddr}
	out.Reset()
	if SelfTest(&out, good) != 0 {
		t.Fatalf("hardened facts must pass:\n%s", out.String())
	}
	var res struct{ OK bool }
	if json.Unmarshal(out.Bytes(), &res) != nil || !res.OK {
		t.Fatalf("self-test output is not the JSON result: %s", out.String())
	}
	upstream := good
	upstream.DefaultControlURL = "https://controlplane.tailscale.com"
	if SelfTest(io.Discard, upstream) == 0 {
		t.Fatal("an unpatched default must fail")
	}
	logs := good
	logs.Features = map[string]bool{"logtail": true}
	if SelfTest(io.Discard, logs) == 0 {
		t.Fatal("log upload compiled in must fail")
	}
}
