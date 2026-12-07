// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"strings"
	"testing"
)

func TestAppsAutoUpdateStatusOnOff(t *testing.T) {
	view := func(on bool) map[string]any {
		v := map[string]any{"on": on, "forever": false, "window": map[string]any{"id": "win_nightly", "name": "nightly"},
			"text": []any{"OneMind updates the apps its catalogue marks as safe to update on their own."},
			"apps": []any{
				map[string]any{"app_id": "vaultwarden", "name": "Vaultwarden", "eligible": true, "reason": nil},
				map[string]any{"app_id": "whoami", "name": "whoami", "eligible": false, "reason": "not_marked_auto"},
			}}
		if on {
			v["policy_id"], v["expires_at"], v["state"] = "pol_auto", "2027-05-10T00:00:00Z", "active"
		}
		return v
	}
	g := newRouteGW(t, map[string]func(map[string]any) (int, any){
		"GET /v1/update-policy/auto-update": func(map[string]any) (int, any) { return 200, view(false) },
		"PUT /v1/update-policy/auto-update": func(body map[string]any) (int, any) { return 200, view(body["on"] == true) },
	})
	r := run(t, "", false, "apps", "autoupdate", "status")
	if r.code != 0 || !strings.Contains(r.out, "OneMind catalogue: off") || !strings.Contains(r.out, "updates by itself") ||
		!strings.Contains(r.out, "the catalogue does not mark it safe to update on its own") {
		t.Fatalf("status: %+v", r)
	}
	if r = run(t, "", false, "apps", "autoupdate", "on"); r.code != 0 ||
		!strings.Contains(r.out, "on until 2027-05-10T00:00:00Z (standing approval pol_auto)") {
		t.Fatalf("on: %+v", r)
	}
	if r = run(t, "", false, "apps", "autoupdate", "off"); r.code != 0 || !strings.Contains(r.out, "OneMind catalogue: off") {
		t.Fatalf("off: %+v", r)
	}
	puts := g.sent("PUT", "/v1/update-policy/auto-update")
	if len(puts) != 2 || puts[0].body["on"] != true || puts[1].body["on"] != false || puts[0].idem == "" || puts[1].idem == "" {
		t.Fatalf("requests: %+v", puts)
	}
	if r = run(t, "", false, "apps", "autoupdate", "maybe"); r.code == 0 {
		t.Fatalf("unknown subcommand accepted: %+v", r)
	}
	g.neverApproved(t)
}
