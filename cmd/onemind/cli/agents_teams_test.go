// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
)

// A recording stand-in for the gateway's team routes (MH-17): the CLI must send the right method, path and body.
func teamsGW(t *testing.T, seen *[]string) *httptest.Server {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Header.Get("Authorization") != "Bearer "+ownerTok {
			jsonOut(w, 401, map[string]string{"error": "unauthenticated", "message": "unknown token"})
			return
		}
		var b map[string]any
		_ = json.NewDecoder(r.Body).Decode(&b)
		enc, _ := json.Marshal(b)
		*seen = append(*seen, r.Method+" "+r.URL.Path+" "+string(enc))
		team := map[string]any{"name": "ops", "controller": "agent:lead", "scopes": []string{"nodes:read"},
			"members":       []map[string]any{{"id": "agent:worker", "scopes": []string{"nodes:read"}, "budget_per_day": 5, "used_24h": 1, "session": "s1"}},
			"pending_hires": []map[string]any{{"member": "agent:late", "action_id": "act1"}}, "sessions": []any{}}
		switch {
		case r.URL.Path == "/v1/instance":
			w.Header().Set("Date", "Mon, 30 Nov 2026 12:00:00 GMT")
			jsonOut(w, 200, map[string]any{"name": "Fixture hub"})
		case r.URL.Path == "/v1/actions":
			jsonOut(w, 201, map[string]any{"id": "act2", "state": "awaiting_approval"})
		case r.URL.Path == "/v1/agents/teams":
			jsonOut(w, 200, map[string]any{"teams": []any{team}})
		case r.Method == http.MethodDelete && r.URL.Path == "/v1/agents/teams/ops":
			jsonOut(w, 200, map[string]any{"name": "ops", "deleted": true})
		default:
			jsonOut(w, 200, team)
		}
	}))
	t.Cleanup(srv.Close)
	return srv
}

func TestAgentsTeamsCommands(t *testing.T) {
	isolate(t)
	var seen []string
	srv := teamsGW(t, &seen)
	t.Setenv("ONEMIND_HUB", srv.URL)
	t.Setenv("ONEMIND_TOKEN", ownerTok)

	r := run(t, "", false, "agents", "teams", "list")
	if r.code != 0 || !strings.Contains(r.out, "ops: led by agent:lead") || !strings.Contains(r.out, "session s1") ||
		!strings.Contains(r.out, "waiting for your approval: agent:late") {
		t.Fatalf("list %+v", r)
	}
	if r := run(t, "", false, "agents", "teams", "set", "ops", "--controller", "agent:lead", "--scope", "nodes:read"); r.code != 0 {
		t.Fatalf("set %+v", r)
	}
	if r := run(t, "", false, "agents", "teams", "set", "ops"); r.code == 0 {
		t.Fatalf("set without controller must be a usage error: %+v", r)
	}
	if r := run(t, "", false, "agents", "teams", "budget", "ops", "agent:worker", "--budget", "0"); r.code != 0 {
		t.Fatalf("budget %+v", r)
	}
	if r := run(t, "", false, "agents", "teams", "remove", "ops", "agent:worker"); r.code != 0 {
		t.Fatalf("remove %+v", r)
	}
	r = run(t, "", false, "agents", "teams", "hire", "ops", "agent:late", "--scope", "nodes:read", "--session", "s1")
	if r.code != 0 || !strings.Contains(r.out, "Approval id: act2") {
		t.Fatalf("hire %+v", r)
	}
	if r := run(t, "", false, "agents", "teams", "delete", "ops"); r.code != 0 || !strings.Contains(r.out, "dissolved") {
		t.Fatalf("delete %+v", r)
	}
	want := []string{
		"PUT /v1/agents/teams/ops {\"controller\":\"agent:lead\",\"scopes\":[\"nodes:read\"]}",
		"PUT /v1/agents/teams/ops/members/agent:worker/budget {\"budget_per_day\":0}",
		"DELETE /v1/agents/teams/ops/members/agent:worker null",
		"DELETE /v1/agents/teams/ops null",
	}
	joined := strings.Join(seen, "\n")
	for _, w := range want {
		if !strings.Contains(joined, w) {
			t.Errorf("missing request %q in:\n%s", w, joined)
		}
	}
	if !strings.Contains(joined, "\"type\":\"agent.team.hire\"") || !strings.Contains(joined, "\"budget_per_day\":100") {
		t.Errorf("hire body wrong:\n%s", joined)
	}
}
