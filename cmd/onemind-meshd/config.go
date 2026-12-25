// SPDX-License-Identifier: Apache-2.0

// onemind-meshd is the mesh client inside the OneMind desktop app (D-044 point 4, issue #1648, follow-up
// of #1685): an embedded userspace node, built with tsnet from the same pinned and hardened Tailscale
// source as the box's own client (os/versions.lock.yaml onemind_layer.tailscale_source), so the app joins
// the owner's own Headscale with no Tailscale app, account or company server.
//
// This file and proxy.go hold everything that does not need the Tailscale source, so the repo's own
// `go test ./...` checks them. main_tsnet.go (build tag onemind_meshd) adds the node itself and is only
// compiled by cmd/onemind-meshd/build-meshd.sh inside the pinned upstream tree; main_stub.go is what a
// plain `go build` in this repo gives, and it refuses to run.
package main

import (
	"errors"
	"flag"
	"fmt"
	"io"
	"net"
	"net/netip"
	"net/url"
	"os"
	"path/filepath"
	"regexp"
	"strings"
)

// Config is what the desktop app passes on the command line. There is no default for the control
// server and no way to set it from the environment: the app names the paired box's Headscale every time.
type Config struct {
	LoginServer string         // the box's Headscale, https://host[:port], from POST /v1/mesh/devices/key control_url
	StateDir    string         // the node's state, under the app's own data folder
	Box         netip.AddrPort // the box's mesh address, when the app names it; else learned from the box's Headscale (BoxName)
	BoxPort     uint16         // the gateway's port on the mesh (443: the mesh policy lets people reach the hub on tcp:443)
	Hostname    string         // the name this computer shows on the mesh
	AuthKeyFile string         // the one-time key, in a file only this user can read; deleted once read
	CAFile      string         // the box CA (PEM), the only roots the node trusts where the OS allows it
	ControlVia  string         // the owner's relay (public name or IP): the login server's host is reached there (via.go)
	SelfTest    bool
}

// Mesh address ranges: the CGNAT block Headscale hands out and the Tailscale ULA block (the same two the
// box CA pins, core/onemind_core/ca.py MESH_NETS).
var meshNets = []netip.Prefix{netip.MustParsePrefix("100.64.0.0/10"), netip.MustParsePrefix("fd7a:115c:a1e0::/48")}

// BoxName is the box's own name on its mesh: Headscale's extra record (NETWORKING §10, onemind_firstboot.py
// mesh_extra_records) points it at the hub's mesh address, and the box certificate always carries it
// (core/onemind_core/ca.py gateway_names). The desktop app speaks TLS to this name through the proxy.
const BoxName = "hub.onemind.internal"

// Company control and log hosts. A login server under one of these is refused before the node starts
// (the hardening patch already maps the login/controlplane names to a dead default; this refuses the rest).
var companyDomains = []string{"tailscale.com", "tailscale.io", "tailscale.net", "ts.net"}

// The patched upstream default (os/rootfs/tailscale/onemind-hardening.patch). Naming it is refused too, so
// the node can never be told to use "the default".
const deadDefault = "controlplane.invalid"

var hostnameRE = regexp.MustCompile(`^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$`)

// The key Headscale mints: letters, digits, dashes and underscores (desktop/src-tauri/src/meshjoin.rs key_ok).
var keyRE = regexp.MustCompile(`^[A-Za-z0-9_-]{1,200}$`)

// IsMeshAddr reports whether a is inside the mesh ranges.
func IsMeshAddr(a netip.Addr) bool {
	a = a.Unmap()
	for _, p := range meshNets {
		if p.Contains(a) {
			return true
		}
	}
	return false
}

// CheckLoginServer accepts only https://host[:port]: no user, path, query or fragment, not a Tailscale
// company host, not the dead default. It returns the canonical form.
func CheckLoginServer(raw string) (string, error) {
	if strings.TrimSpace(raw) == "" {
		return "", errors.New("--login-server is required: the box's own Headscale (there is no default)")
	}
	u, err := url.Parse(raw)
	if err != nil || u.Scheme != "https" || u.Host == "" || u.Opaque != "" {
		return "", fmt.Errorf("--login-server must be https://host[:port], got %q", raw)
	}
	if u.User != nil || (u.Path != "" && u.Path != "/") || u.RawQuery != "" || u.Fragment != "" || u.ForceQuery {
		return "", fmt.Errorf("--login-server must be https://host[:port] with nothing else, got %q", raw)
	}
	host := strings.ToLower(strings.TrimSuffix(u.Hostname(), "."))
	if host == "" || strings.ContainsAny(host, " \t\r\n") {
		return "", fmt.Errorf("--login-server has no host: %q", raw)
	}
	if p := u.Port(); p != "" {
		if n, err := parsePort(p); err != nil || n == 0 {
			return "", fmt.Errorf("--login-server port is not valid: %q", raw)
		}
	}
	if host == deadDefault || strings.HasSuffix(host, ".invalid") {
		return "", errors.New("--login-server names the dead default control URL: give the box's Headscale")
	}
	for _, d := range companyDomains {
		if host == d || strings.HasSuffix(host, "."+d) {
			return "", fmt.Errorf("--login-server %s is a Tailscale company host: OneMind joins only the box's own Headscale (D-044)", host)
		}
	}
	out := "https://" + host
	if u.Port() != "" {
		out = "https://" + net.JoinHostPort(host, u.Port())
	}
	return out, nil
}

// CheckBox accepts only a mesh IP and a port: the proxy dials nothing else, never a name and never an
// address outside the mesh.
func CheckBox(raw string) (netip.AddrPort, error) {
	ap, err := netip.ParseAddrPort(strings.TrimSpace(raw))
	if err != nil || ap.Port() == 0 {
		return netip.AddrPort{}, fmt.Errorf("--box must be the box's mesh ip:port (such as 100.64.0.1:8443), got %q", raw)
	}
	if !IsMeshAddr(ap.Addr()) || ap.Addr().Zone() != "" {
		return netip.AddrPort{}, fmt.Errorf("--box %s is not a mesh address (100.64.0.0/10 or fd7a:115c:a1e0::/48)", raw)
	}
	return netip.AddrPortFrom(ap.Addr().Unmap(), ap.Port()), nil
}

func parsePort(p string) (int, error) {
	n := 0
	if len(p) == 0 || len(p) > 5 {
		return 0, errors.New("bad port")
	}
	for _, c := range p {
		if c < '0' || c > '9' {
			return 0, errors.New("bad port")
		}
		n = n*10 + int(c-'0')
	}
	if n > 65535 {
		return 0, errors.New("bad port")
	}
	return n, nil
}

// ParseArgs reads the command line. Every refusal happens here, before anything touches the network.
func ParseArgs(args []string, stderr io.Writer) (Config, error) {
	fs := flag.NewFlagSet("onemind-meshd", flag.ContinueOnError)
	fs.SetOutput(stderr)
	var c Config
	var login, box string
	var boxPort uint
	fs.StringVar(&login, "login-server", "", "the box's own Headscale, https://host[:port] (required, no default)")
	fs.StringVar(&c.StateDir, "state-dir", "", "absolute folder for the node's state, under the app's data folder (required)")
	fs.StringVar(&box, "box", "", "the box's mesh ip:port; default: what the box's Headscale says hub.onemind.internal is, on --box-port")
	fs.UintVar(&boxPort, "box-port", 443, "the box gateway's port on the mesh")
	fs.StringVar(&c.Hostname, "hostname", "onemind-desktop", "the name this computer shows on the mesh")
	fs.StringVar(&c.AuthKeyFile, "auth-key-file", "", "file with the one-time join key (read once, then deleted)")
	fs.StringVar(&c.CAFile, "ca-file", "", "the box CA in PEM, the only roots trusted where the OS allows it")
	fs.StringVar(&c.ControlVia, "control-via", "", "the owner's relay, a public name or IP: reach the login server's host there, pinned to --ca-file")
	fs.BoolVar(&c.SelfTest, "selftest", false, "check this build's hardening and refusals, print the result and exit")
	if err := fs.Parse(args); err != nil {
		return Config{}, err
	}
	if fs.NArg() != 0 {
		return Config{}, fmt.Errorf("unexpected arguments: %q", fs.Args())
	}
	if c.SelfTest {
		return c, nil
	}
	var err error
	if c.LoginServer, err = CheckLoginServer(login); err != nil {
		return Config{}, err
	}
	if box != "" {
		if c.Box, err = CheckBox(box); err != nil {
			return Config{}, err
		}
		boxPort = uint(c.Box.Port())
	}
	if boxPort == 0 || boxPort > 65535 {
		return Config{}, fmt.Errorf("--box-port must be 1-65535, got %d", boxPort)
	}
	c.BoxPort = uint16(boxPort)
	if c.StateDir == "" || !filepath.IsAbs(c.StateDir) {
		return Config{}, errors.New("--state-dir must be an absolute folder under the app's data folder")
	}
	c.StateDir = filepath.Clean(c.StateDir)
	if !hostnameRE.MatchString(c.Hostname) {
		return Config{}, fmt.Errorf("--hostname must be one lower-case DNS label, got %q", c.Hostname)
	}
	for _, p := range []struct{ flag, v string }{{"--auth-key-file", c.AuthKeyFile}, {"--ca-file", c.CAFile}} {
		if p.v != "" && !filepath.IsAbs(p.v) {
			return Config{}, fmt.Errorf("%s must be an absolute path", p.flag)
		}
	}
	if c.ControlVia != "" {
		if c.ControlVia, err = CheckControlVia(c.ControlVia); err != nil {
			return Config{}, err
		}
		if c.CAFile == "" {
			return Config{}, errors.New("--control-via needs --ca-file: the relay is checked against the box CA only")
		}
	}
	return c, nil
}

// ReadAuthKey reads the one-time key and deletes the file whatever happens, so the key never stays on
// disk longer than the start of the node. An empty path means "no key": the node uses its saved state.
func ReadAuthKey(path string) (string, error) {
	if path == "" {
		return "", nil
	}
	raw, err := os.ReadFile(path)
	_ = os.Remove(path)
	if err != nil {
		return "", fmt.Errorf("reading the join key: %w", err)
	}
	k := strings.TrimSpace(string(raw))
	if !keyRE.MatchString(k) {
		return "", errors.New("the join key file does not hold a key the box minted")
	}
	return k, nil
}

// ScrubEnv removes every TS_* variable, so nothing outside the command line can steer the node: upstream
// reads TS_CONTROL_URL, TS_AUTHKEY, TS_CLIENT_SECRET and dozens of TS_DEBUG_* knobs from the environment.
func ScrubEnv() {
	for _, kv := range os.Environ() {
		if k, _, _ := strings.Cut(kv, "="); strings.HasPrefix(strings.ToUpper(k), "TS_") {
			_ = os.Unsetenv(k)
		}
	}
}
