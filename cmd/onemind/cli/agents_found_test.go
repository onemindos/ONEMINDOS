// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
)

func foundGW(t *testing.T, posted chan<- map[string]any) {
	isolate(t)
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		switch {
		case r.Method == http.MethodGet && r.URL.Path == "/v1/nodes":
			jsonOut(w, 200, []map[string]any{
				{"node_id": "box-1", "hostname": "studio", "presence": "online",
					"agents_found": []map[string]any{{"harness": "claude", "via": "login_shell"}, {"harness": "codex", "via": "path"}}},
				{"node_id": "box-2", "hostname": "nas", "presence": "offline"},
			})
		case r.Method == http.MethodGet && r.URL.Path == "/v1/instance":
			jsonOut(w, 200, map[string]any{"name": "fixture hub"})
		case r.Method == http.MethodPost && r.URL.Path == "/v1/actions":
			var body map[string]any
			_ = json.NewDecoder(r.Body).Decode(&body)
			posted <- body
			jsonOut(w, 201, map[string]any{"id": "act-fixture", "state": "awaiting_approval"})
		default:
			w.WriteHeader(http.StatusNotFound)
		}
	}))
	t.Cleanup(srv.Close)
	t.Setenv("ONEMIND_HUB", srv.URL)
	t.Setenv("ONEMIND_TOKEN", ownerTok)
}

func TestAgentsFoundListsWhatMachinesReport(t *testing.T) {
	foundGW(t, nil)
	r := run(t, "", false, "agents", "found")
	if r.code != 0 || !strings.Contains(r.out, "claude") || !strings.Contains(r.out, "studio") || !strings.Contains(r.out, "login_shell") || strings.Contains(r.out, "nas") {
		t.Fatalf("found %+v", r)
	}
	if r := run(t, "", false, "agents", "found", "--json"); r.code != 0 || !json.Valid([]byte(r.out)) || !strings.Contains(r.out, `"harness": "codex"`) {
		t.Fatalf("found json %+v", r)
	}
}

func TestAgentsConnectFilesAnApprovalOnlyForAReportedProgram(t *testing.T) {
	posted := make(chan map[string]any, 2)
	foundGW(t, posted)
	if r := run(t, "", false, "agents", "connect", "box-1", "gemini"); r.code == 0 || len(posted) != 0 {
		t.Fatalf("an unreported program must not be filed: %+v", r)
	}
	if r := run(t, "", false, "agents", "connect", "box-1", "rm"); r.code == 0 || len(posted) != 0 {
		t.Fatalf("an unknown harness must not be filed: %+v", r)
	}
	if r := run(t, "", false, "agents", "connect", "box-1", "claude", "--json"); r.code != 0 || !strings.Contains(r.out, "awaiting_approval") {
		t.Fatalf("connect %+v", r)
	}
	body := <-posted
	params, _ := json.Marshal(body["params"])
	if body["type"] != "agent.connect" || string(params) != `{"harness":"claude","node_id":"box-1"}` {
		t.Fatalf("unexpected request: %+v", body)
	}
}
