// SPDX-License-Identifier: Apache-2.0

package cli

import "testing"

func TestCamerasStatus(t *testing.T) {
	g := newRouteGW(t, map[string]func(map[string]any) (int, any){
		"GET /v1/builtin-apps": ok([]any{map[string]any{"id": "cameras"}}),
		"GET /v1/apps": ok([]any{
			map[string]any{"id": "frigate", "status": "not_installed", "installed": false, "tier": "blocked"},
		}),
	})
	result := run(t, "", false, "cameras", "status", "--json")
	status := obj(jsonOf(t, result.out))
	if result.code != 0 || status["market_blocked"] != true || status["status"] != "not_installed" {
		t.Fatalf("cameras status: %+v", result)
	}
	if len(g.sent("GET", "/v1/builtin-apps")) != 1 || len(g.sent("GET", "/v1/apps")) != 1 {
		t.Fatal("status did not use the scoped camera registry and the app catalog")
	}
}

func TestCamerasStatusRefusesWithoutRegistryAccess(t *testing.T) {
	g := newRouteGW(t, map[string]func(map[string]any) (int, any){
		"GET /v1/builtin-apps": ok([]any{}),
	})
	result := run(t, "", false, "cameras", "status")
	if result.code != ExitPermissionDenied || len(g.sent("GET", "/v1/apps")) != 0 {
		t.Fatalf("cameras status without access: %+v", result)
	}
}
