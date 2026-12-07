// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"testing"
)

func appRollbackGW(t *testing.T, verdict string) *routeGW {
	releases := map[string]any{
		"app_id": "kuma", "current_revision": 2, "can_roll_back": true, "reason": nil,
		"rollback_to":   map[string]any{"revision": 1, "version": "2.0.2"},
		"data_rollback": map[string]any{"available": true, "reason": nil},
		"auto_rollback": map[string]any{"mode": "notify", "unhealthy_minutes": 10},
		"releases": []any{
			map[string]any{"revision": 2, "version": "2.1.0", "installed_by": "app.update", "recorded_at": "2026-12-06T10:00:00Z", "current": true, "data_snapshot": nil, "rolled_back_at": nil},
			map[string]any{"revision": 1, "version": "2.0.2", "installed_by": "app.install", "recorded_at": "2026-12-01T10:00:00Z", "current": false,
				"data_snapshot": map[string]any{"available": true, "taken_at": "2026-12-06T09:59:00Z", "reason": nil}, "rolled_back_at": nil},
		},
	}
	plan := map[string]any{"type": "app.rollback", "app_id": "kuma", "risk": "sensitive", "policy_verdict": verdict,
		"reason": "the data from before the update cannot be restored: the data disk is not btrfs", "plan_sha256": "sha256:aa",
		"plan": map[string]any{"summary": "Roll Uptime Kuma back from 2.1.0 to 2.0.2", "warnings": []any{"Data: the app is stopped"}}}
	return newRouteGW(t, map[string]func(map[string]any) (int, any){
		"GET /v1/apps/kuma/releases": ok(releases),
		"POST /v1/plans":             ok(plan),
		"GET /v1/instance":           ok(map[string]any{"name": "box"}),
		"POST /v1/actions":           waitingAction,
	})
}

func TestAppsReleasesShowsWhatARollbackReturns(t *testing.T) {
	g := appRollbackGW(t, "needs_approval")
	r := run(t, "", false, "apps", "releases", "kuma")
	if r.code != 0 {
		t.Fatalf("%+v", r)
	}
	outHas(t, r.out, "2.1.0", "running", "kept 2026-12-06T09:59:00Z", "Rollback returns to 2.0.2 (revision 1)", "--restore-data", "notify")
	if n := len(g.sent("POST", "/v1/actions")); n != 0 {
		t.Fatalf("reading releases filed %d requests", n)
	}
}

func TestAppsRollbackFilesTheRequestWithItsChoices(t *testing.T) {
	g := appRollbackGW(t, "needs_approval")
	r := run(t, "", false, "apps", "rollback", "kuma", "--restore-data", "--to", "1", "--no-approve")
	if r.code != 0 {
		t.Fatalf("%+v", r)
	}
	outHas(t, r.out, "Requested action act_7", "app.rollback kuma (risk sensitive)", "Roll Uptime Kuma back", "Data: the app is stopped", "onemind actions approve act_7")
	plan := g.sent("POST", "/v1/plans")[0].body
	sent := g.sent("POST", "/v1/actions")[0].body
	for _, b := range []map[string]any{plan, sent} {
		p := b["params"].(map[string]any)
		if b["type"] != "app.rollback" || p["app_id"] != "kuma" || p["restore_data"] != true || p["to_revision"] != float64(1) {
			t.Fatalf("request body %+v", b)
		}
	}
	if len(g.sent("POST", "/v1/actions/act_7/approve")) != 0 {
		t.Fatal("--no-approve must not approve")
	}
}

func TestAppsRollbackRefusedPlanFilesNothing(t *testing.T) {
	g := appRollbackGW(t, "refused")
	r := run(t, "", false, "apps", "rollback", "kuma", "--restore-data", "--no-approve")
	if r.code != ExitConflict {
		t.Fatalf("want a conflict exit, got %+v", r)
	}
	outHas(t, r.errOut, "not btrfs")
	if n := len(g.sent("POST", "/v1/actions")); n != 0 {
		t.Fatalf("a refused plan filed %d requests", n)
	}
	if r := run(t, "", false, "apps", "rollback", "kuma"); r.code != ExitUsage {
		t.Fatalf("no terminal and no --yes/--no-approve: %+v", r)
	}
}

func TestUpdatePolicySetsTheAfterUpdateKnobs(t *testing.T) {
	g := newRouteGW(t, map[string]func(map[string]any) (int, any){
		"GET /v1/update-policy": ok(map[string]any{"window_id": "win_nightly", "cool_off_hours": 48, "same_major_only": true,
			"backoff_after_failures": 3, "ai_schedule": map[string]any{"enabled": false}, "after_update_unhealthy": "notify", "unhealthy_minutes": 10}),
		"PUT /v1/update-policy": ok(map[string]any{}),
	})
	outHas(t, run(t, "", false, "update", "policy", "show").out, "notify after 10 min")
	if r := run(t, "", false, "update", "policy", "set", "--after-update-unhealthy", "rollback", "--unhealthy-minutes", "5"); r.code != 0 {
		t.Fatalf("%+v", r)
	}
	b := g.sent("PUT", "/v1/update-policy")[0].body
	if b["after_update_unhealthy"] != "rollback" || b["unhealthy_minutes"] != float64(5) || b["cool_off_hours"] != float64(48) {
		t.Fatalf("policy body %+v", b)
	}
}
