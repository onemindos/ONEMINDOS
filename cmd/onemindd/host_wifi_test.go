// SPDX-License-Identifier: Apache-2.0

package main

import (
	"slices"
	"testing"

	"github.com/onemindos/onemindos/internal/firewall"
)

func TestWiFiHomeMembershipFromLiveRulesShape(t *testing.T) {
	raw := []byte(`{"nftables":[
	  {"table":{"family":"inet","name":"onemind_host"}},
	  {"set":{"family":"inet","table":"onemind_host","name":"home_cards","type":"ifname","elem":["eth-fixture","wlan-fixture"]}},
	  {"chain":{"family":"inet","table":"onemind_host","name":"away","hook":"prerouting","policy":"accept"}},
	  {"rule":{"family":"inet","table":"onemind_host","chain":"away","expr":[{"match":{"op":"==","left":{"meta":{"key":"iifname"}},"right":"@home_cards"}},{"accept":null}]}},
	  {"rule":{"family":"inet","table":"onemind_host","chain":"away","expr":[{"drop":null}]}}
	]}`)
	view, err := firewall.Parse(raw)
	if err != nil {
		t.Fatal(err)
	}
	cards, known := wifiHomeMembership(view)
	if !known || !slices.Contains(cards, "wlan-fixture") || slices.Contains(cards, "wlan-away") {
		t.Fatalf("unexpected interface membership: %v %v", cards, known)
	}
	view.Truncated = 1
	if _, known := wifiHomeMembership(view); known {
		t.Fatal("trusted incomplete firewall readback")
	}
}
