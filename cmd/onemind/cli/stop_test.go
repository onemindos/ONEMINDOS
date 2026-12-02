// SPDX-License-Identifier: Apache-2.0

package cli

import "testing"

func TestStopCommands(t *testing.T) {
	view := func(active bool) map[string]any {
		return map[string]any{"id": "stop_1", "scope": map[string]any{"kind": "category", "id": "apps"}, "level": "pause",
			"duration": "1h", "active": active, "targets": []any{
				map[string]any{"kind": "app", "id": "notes", "status": "confirmed", "detail": "Scaled to zero"},
				map[string]any{"kind": "action", "id": "act_1", "status": "unconfirmed", "detail": "The gateway did not verify that execution stopped"},
			}}
	}
	verified := false
	g := newRouteGW(t, map[string]func(map[string]any) (int, any){
		"GET /v1/stop":  ok([]any{view(true)}),
		"POST /v1/stop": func(map[string]any) (int, any) { return 200, view(true) },
		"DELETE /v1/stop/stop_1": func(map[string]any) (int, any) {
			if !verified {
				return 401, map[string]any{"error": "unauthenticated", "reason": "step_up_required", "message": "Confirm it is you"}
			}
			return 200, view(false)
		},
	})

	outHas(t, run(t, "", false, "stop", "list").out, "stop_1", "category:apps", "active", "1/2")

	// Without a terminal the command refuses to apply a Stop it was not told to apply.
	if r := run(t, "", false, "stop", "apply", "--scope", "category:apps", "--for", "1h"); r.code != ExitUsage || len(g.sent("POST", "/v1/stop")) != 0 {
		t.Fatalf("apply without confirmation %+v", r)
	}
	for _, bad := range []string{"everything:now", "category", "room:lab"} {
		if r := run(t, "", false, "stop", "apply", "--scope", bad, "--yes"); r.code != ExitUsage {
			t.Fatalf("scope %q accepted: %+v", bad, r)
		}
	}
	r := run(t, "", false, "stop", "apply", "--scope", "started-by:agent-1", "--level", "safe-state", "--yes")
	if r.code != ExitOK {
		t.Fatalf("apply %+v", r)
	}
	outHas(t, r.out, "confirmed 1 of 2", "notes", "unconfirmed")
	sent := g.sent("POST", "/v1/stop")
	if len(sent) != 1 || sent[0].idem == "" {
		t.Fatalf("apply must send one request with an Idempotency-Key: %+v", sent)
	}
	scope := obj(sent[0].body["scope"])
	if scope["kind"] != "started_by" || scope["id"] != "agent-1" || sent[0].body["level"] != "safe_state" || sent[0].body["duration"] != "until_resumed" {
		t.Fatalf("apply body %+v", sent[0].body)
	}

	r = run(t, "", false, "stop", "resume", "stop_1")
	if r.code != ExitUsage {
		t.Fatalf("resume needing verification %+v", r)
	}
	outHas(t, r.errOut, "identity verification", "dashboard")
	verified = true
	r = run(t, "", false, "stop", "resume", "stop_1", "--json")
	if r.code != ExitOK || obj(jsonOf(t, r.out))["active"] != false {
		t.Fatalf("resume %+v", r)
	}
}
