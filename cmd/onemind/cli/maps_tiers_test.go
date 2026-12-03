// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"strings"
	"testing"
)

func TestMapTierRequestsAreFiledAndNeverApproved(t *testing.T) {
	calls := startMapsHub(t)
	h := strings.Repeat("ab", 32)
	for _, args := range [][]string{
		{"map", "planet", "add", "--bytes", "123", "--sha256", h, "--reason", "big box"},
		{"map", "peer", "fetch", "https://box-b.example.test", "alps", "--bytes", "5", "--sha256", h},
		{"map", "tak", "export", "alps"},
	} {
		if r := run(t, "", false, args...); r.code != 0 || !strings.Contains(r.out, "onemind actions info act-3") {
			t.Fatalf("%v: %+v", args, r)
		}
	}
	var posts []string
	for _, c := range *calls {
		if strings.Contains(c, "/approve") {
			t.Fatalf("the CLI must never approve: %v", *calls)
		}
		if strings.HasPrefix(c, "POST /v1/actions") {
			posts = append(posts, c)
		}
	}
	want := [][]string{
		{`"type":"map.pack.planet"`, `"expected_bytes":123`, `"expected_sha256":"` + h + `"`, `"reason":"big box"`},
		{`"type":"map.pack.fetch_peer"`, `"peer":"https://box-b.example.test"`, `"pack_id":"alps"`, `"expected_bytes":5`},
		{`"type":"map.pack.tak_export"`, `"pack_id":"alps"`},
	}
	if len(posts) != 3 {
		t.Fatalf("posts %q", posts)
	}
	for i, ws := range want {
		for _, w := range ws {
			if !strings.Contains(posts[i], w) {
				t.Errorf("missing %s in %s", w, posts[i])
			}
		}
	}
}

func TestMapTierRefusesBadInputBeforeCallingTheHub(t *testing.T) {
	calls := startMapsHub(t)
	h := strings.Repeat("ab", 32)
	for _, args := range [][]string{
		{"planet", "add"}, {"planet", "add", "--bytes", "5", "--sha256", "XYZ"},
		{"peer", "fetch", "http://box.example.test", "alps", "--bytes", "5", "--sha256", h},
		{"peer", "fetch", "https://box.example.test", "Bad Id", "--bytes", "5", "--sha256", h},
		{"peer", "fetch", "https://box.example.test", "alps", "--sha256", h},
		{"tak", "export", "../x"},
	} {
		if r := run(t, "", false, append([]string{"map"}, args...)...); r.code == 0 {
			t.Errorf("%v should fail: %+v", args, r)
		}
	}
	for _, c := range *calls {
		if strings.HasPrefix(c, "POST") {
			t.Fatalf("a refused request filed an action: %q", c)
		}
	}
}
