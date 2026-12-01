// SPDX-License-Identifier: Apache-2.0

package cli

import "testing"

func TestDesktopMode(t *testing.T) {
	g := newRouteGW(t, map[string]func(map[string]any) (int, any){
		"GET /v1/instance/mode": ok(map[string]any{"mode": "calm"}),
		"PUT /v1/instance/mode": func(body map[string]any) (int, any) {
			if body["mode"] == "omni" {
				return 401, map[string]any{"error": "unauthenticated", "reason": "step_up_required", "message": "Confirm it is you"}
			}
			return 200, body
		},
	})
	outHas(t, run(t, "", false, "system", "mode").out, "calm")
	r := run(t, "", false, "system", "mode", "Night", "--json")
	if r.code != ExitOK || obj(jsonOf(t, r.out))["mode"] != "night" {
		t.Fatalf("switch Night %+v", r)
	}
	if r := run(t, "", false, "system", "mode", "omni"); r.code != ExitUsage || len(g.sent("PUT", "/v1/instance/mode")) != 1 {
		t.Fatalf("Omni without confirmation %+v", r)
	}
	r = run(t, "", false, "system", "mode", "omni", "--yes")
	if r.code != ExitUsage {
		t.Fatalf("Omni requiring step-up %+v", r)
	}
	outHas(t, r.errOut, "identity verification", "dashboard")
	outHas(t, run(t, "", false, "system", "mode", "end-omni").out, "end-omni")
}
