// SPDX-License-Identifier: Apache-2.0

package relay

import (
	"net/netip"
	"strings"
	"testing"
)

// The relay passes the internet on from its link address, so that address must never look like home, the mesh or
// an app pod to the hub (core/onemind_core/netpath.py reads RelayLinkNet as public).
func TestLinkAddressIsNeverHomeOrMesh(t *testing.T) {
	key := t.TempDir() + "/wg.key"
	for _, bad := range []string{"10.127.0.2/30", "192.168.1.50/24", "172.16.0.2/30", "100.100.1.2/30", "169.254.9.2/30",
		"127.0.0.2/8", "fd00::2/64", "fe80::2/64", "fd7a:115c:a1e0::2/64"} {
		l := hubSide(t, key)
		l.Address = bad
		if err := l.Validate(); err == nil || !strings.Contains(err.Error(), "home, mesh or loopback") {
			t.Fatalf("link address %s must be refused: %v", bad, err)
		}
	}
	for _, bad := range []string{"10.0.0.1/32", "192.168.0.0/16", "100.64.0.0/10"} {
		l := hubSide(t, key)
		l.AllowedIPs = []string{bad}
		if err := l.Validate(); err == nil {
			t.Fatalf("allowed IP %s must be refused", bad)
		}
	}
	l := hubSide(t, key)
	l.Address, l.AllowedIPs = HubLinkAddr, []string{strings.Replace(RelaySideAddr, "/30", "/32", 1)}
	if err := l.Validate(); err != nil {
		t.Fatalf("the standard hub side must pass: %v", err)
	}
}

func TestStandardLinkAddressesSitInTheLinkNet(t *testing.T) {
	net := netip.MustParsePrefix(RelayLinkNet)
	for _, a := range []string{HubLinkAddr, RelaySideAddr} {
		p := netip.MustParsePrefix(a)
		if !net.Contains(p.Addr()) || p.Bits() != net.Bits() {
			t.Fatalf("%s is not an address in %s", a, RelayLinkNet)
		}
	}
	if homeOrMesh(net) || net.Addr().IsGlobalUnicast() && !netip.MustParsePrefix("198.18.0.0/15").Contains(net.Addr()) {
		t.Fatalf("%s must stay outside home and mesh ranges, inside RFC 2544", RelayLinkNet)
	}
}
