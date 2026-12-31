// SPDX-License-Identifier: Apache-2.0

package firewall

import (
	"reflect"
	"strings"
	"testing"
)

// The lists of host-away.nft (WO-122) in the shapes of libnftables-json(5), written by hand: the machine this was
// written on has no nft. The lab run compares it with what nft prints.
const awayRuleset = `{"nftables":[
 {"table":{"family":"inet","name":"onemind_host"}},
 {"set":{"family":"inet","name":"home_cards","table":"onemind_host","type":"ifname","elem":["eth0","wlan0"]}},
 {"chain":{"family":"inet","table":"onemind_host","name":"away","type":"filter","hook":"prerouting","prio":-150,"policy":"accept"}},
 {"chain":{"family":"inet","table":"onemind_host","name":"away_quiet","type":"filter","hook":"output","prio":0,"policy":"accept"}},
 {"rule":{"family":"inet","table":"onemind_host","chain":"away","expr":[
   {"match":{"op":"==","left":{"meta":{"key":"iifname"}},"right":"@home_cards"}},{"accept":null}]}},
 {"rule":{"family":"inet","table":"onemind_host","chain":"away","expr":[
   {"match":{"op":"in","left":{"ct":{"key":"state"}},"right":"established"}},
   {"match":{"op":"==","left":{"ct":{"key":"direction"}},"right":"reply"}},{"accept":null}]}},
 {"rule":{"family":"inet","table":"onemind_host","chain":"away","expr":[{"drop":null}]}},
 {"rule":{"family":"inet","table":"onemind_host","chain":"away_quiet","expr":[
   {"match":{"op":"==","left":{"meta":{"key":"oifname"}},"right":"@home_cards"}},{"accept":null}]}},
 {"rule":{"family":"inet","table":"onemind_host","chain":"away_quiet","expr":[
   {"match":{"op":"==","left":{"payload":{"protocol":"udp","field":"dport"}},"right":{"set":[137,5353]}}},{"drop":null}]}}
]}`

func TestAwayListsAreUnderstoodAndSayWhichCardsAreOpen(t *testing.T) {
	v, err := Parse([]byte(awayRuleset))
	if err != nil {
		t.Fatal(err)
	}
	want := [][]Rule{
		{{Verdict: "accept", Iif: "@home_cards", Understood: true},
			{Verdict: "accept", Ct: []string{"established"}, CtDir: "reply", Understood: true},
			{Verdict: "drop", Understood: true}},
		{{Verdict: "accept", Oif: "@home_cards", Understood: true},
			{Verdict: "drop", Proto: "udp", Dport: []string{"137", "5353"}, Understood: true}},
	}
	for i, w := range want {
		if got := v.Host.Chains[i].Rules; !reflect.DeepEqual(got, w) {
			t.Fatalf("%s\n got %+v\nwant %+v", v.Host.Chains[i].Name, got, w)
		}
	}
	if cards, ok := v.HomeCards(); !ok || !reflect.DeepEqual(cards, []string{"eth0", "wlan0"}) {
		t.Fatalf("%v %v", cards, ok)
	}
	if v.Truncated != 0 {
		t.Fatalf("truncated %d", v.Truncated)
	}
}

func TestHomeCardsSaysNothingWhenNoCardIsClosed(t *testing.T) {
	flushed := strings.Replace(awayRuleset, `"chain":"away","expr":[{"drop":null}]`, `"chain":"away","expr":[{"accept":null}]`, 1)
	for name, raw := range map[string]string{
		"a networkd image":                  ruleset,
		"recovery mode (the list is empty)": flushed,
		"no table":                          `{"nftables":[]}`,
	} {
		v, err := Parse([]byte(raw))
		if err != nil {
			t.Fatal(err)
		}
		if cards, ok := v.HomeCards(); ok {
			t.Fatalf("%s: %v", name, cards)
		}
	}
}
