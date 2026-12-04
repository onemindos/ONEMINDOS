// SPDX-License-Identifier: Apache-2.0

package main

import (
	"encoding/json"
	"io"
	"net/netip"
)

// OmittedFeatures are the upstream features the pinned build drops, one per ts_omit_* tag in
// os/versions.lock.yaml tailscale_source.tags (pin_test.go keeps the two lists equal).
var OmittedFeatures = []string{"logtail", "netlog", "clientupdate", "captiveportal", "useproxy", "flashappliance", "oauthkey", "identityfederation"}

// HardenedDefault is the patched ipn.DefaultControlURL (os/rootfs/tailscale/onemind-hardening.patch).
const HardenedDefault = "https://" + deadDefault

// BuildFacts is what a binary knows about how it was built; main_tsnet.go reads it from the upstream
// packages it was compiled with, main_stub.go says it has none.
type BuildFacts struct {
	Pinned            bool                  // built by build-meshd.sh inside the pinned upstream tree
	DefaultControlURL string                // upstream ipn.DefaultControlURL as compiled in
	Features          map[string]bool       // feature name -> compiled in
	IsTailscaleIP     func(netip.Addr) bool // upstream tsaddr.IsTailscaleIP, to cross-check our ranges
}

type check struct {
	Name string `json:"name"`
	OK   bool   `json:"ok"`
}

// SelfTest checks the build and the refusals, prints one JSON object and returns the exit code.
func SelfTest(w io.Writer, f BuildFacts) int {
	var cs []check
	add := func(name string, ok bool) { cs = append(cs, check{name, ok}) }
	add("built from the pinned, patched source", f.Pinned)
	add("no default control plane (patched)", f.DefaultControlURL == HardenedDefault)
	for _, name := range OmittedFeatures {
		on, known := f.Features[name]
		add("feature "+name+" compiled out", known && !on)
	}
	refused := func(raw string) bool { _, err := CheckLoginServer(raw); return err != nil }
	add("refuses no login server", refused(""))
	add("refuses the default control URL", refused(f.DefaultControlURL) && refused(HardenedDefault))
	add("refuses company control hosts", refused("https://controlplane.tailscale.com") && refused("https://login.tailscale.com") && refused("https://x."+"ts.net"))
	add("refuses plain http", refused("http://hub.onemind.internal:8444"))
	_, accErr := CheckLoginServer("https://hub.onemind.internal:8444")
	add("accepts the box's own Headscale", accErr == nil)
	_, boxErr := CheckBox("192.0.2.1:8443")
	add("proxy target must be a mesh address", boxErr != nil)
	agree := f.IsTailscaleIP != nil
	for _, s := range []string{"100.64.0.1", "100.127.255.254", "fd7a:115c:a1e0::1", "100.63.255.255", "100.128.0.0", "192.0.2.1", "fd7a:115c:a1e1::1"} {
		a := netip.MustParseAddr(s)
		agree = agree && f.IsTailscaleIP(a) == IsMeshAddr(a)
	}
	add("mesh ranges agree with upstream", agree)
	ok := true
	for _, c := range cs {
		ok = ok && c.OK
	}
	b, _ := json.MarshalIndent(struct {
		OK     bool    `json:"ok"`
		Checks []check `json:"checks"`
	}{ok, cs}, "", "  ")
	_, _ = w.Write(append(b, '\n'))
	if ok {
		return 0
	}
	return 1
}
