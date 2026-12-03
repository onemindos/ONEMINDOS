// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"strings"
	"testing"
)

func TestParseBBox(t *testing.T) {
	b, err := parseBBox("6, 45.8,10.5,47.8")
	if err != nil || b != [4]float64{6, 45.8, 10.5, 47.8} {
		t.Fatalf("good box: %v %v", b, err)
	}
	for _, bad := range []string{"", "1,2,3", "a,b,c,d", "10,0,-10,5", "0,0,0,5", "0,10,5,10", "-181,0,5,5",
		"0,-91,5,5", "0,0,5,91", "NaN,0,5,5", "0,0,Inf,5", "170,-10,-170,10", "1,2,3,4,5"} {
		if _, err := parseBBox(bad); err == nil {
			t.Errorf("%q should be refused", bad)
		}
	}
}

func TestMapRegionAddFilesAnExtractRequestAndNeverApproves(t *testing.T) {
	calls := startMapsHub(t)
	r := run(t, "", false, "map", "region", "add", "switzerland", "--maxzoom", "12", "--verify-source", "--reason", "hike")
	if r.code != 0 || !strings.Contains(r.out, "onemind actions info act-3") {
		t.Fatalf("name: %+v", r)
	}
	r = run(t, "", false, "map", "region", "add", "6,45.8,10.5,47.8", "--id", "alps")
	if r.code != 0 {
		t.Fatalf("bbox: %+v", r)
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
	if len(posts) != 2 {
		t.Fatalf("posts %q", posts)
	}
	for _, want := range []string{`"type":"map.pack.extract"`, `"name":"switzerland"`, `"maxzoom":12`, `"verify_source":true`, `"reason":"hike"`} {
		if !strings.Contains(posts[0], want) {
			t.Errorf("missing %s in %s", want, posts[0])
		}
	}
	for _, want := range []string{`"bbox":[6,45.8,10.5,47.8]`, `"pack_id":"alps"`, `"maxzoom":15`} {
		if !strings.Contains(posts[1], want) {
			t.Errorf("missing %s in %s", want, posts[1])
		}
	}
}

func TestMapRegionAddRefusesBadInputBeforeCallingTheHub(t *testing.T) {
	calls := startMapsHub(t)
	for _, args := range [][]string{
		{"10,0,-10,5"}, {"Bad Name"}, {"../x"}, {"switzerland", "--id", "x"}, {"switzerland", "--maxzoom", "16"},
	} {
		if r := run(t, "", false, append([]string{"map", "region", "add"}, args...)...); r.code == 0 {
			t.Errorf("%v should fail: %+v", args, r)
		}
	}
	for _, c := range *calls {
		if strings.HasPrefix(c, "POST") {
			t.Fatalf("a refused request filed an action: %q", c)
		}
	}
}
