// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
)

func TestAppsBackupReadsTheCardAndWritesNothing(t *testing.T) {
	isolate(t)
	t.Setenv("ONEMIND_TOKEN", ownerTok)
	var methods []string
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		methods = append(methods, r.Method+" "+r.URL.Path)
		switch r.URL.Path {
		case "/v1/backups/apps/immich":
			jsonOut(w, 200, map[string]any{"app_id": "immich", "where": "machine", "node_id": "pi5", "state": "no_agent",
				"last_run_at": nil, "last_result": nil, "last_job_sent_at": "2026-12-02T09:59:00Z",
				"reason": "Machine pi5 reports no backup agent, so nothing is backed up yet."})
		case "/v1/backups/apps/notes":
			jsonOut(w, 200, map[string]any{"app_id": "notes", "where": "hub", "node_id": nil, "state": "hub", "reason": nil})
		default:
			jsonOut(w, 404, map[string]string{"error": "not_found", "message": r.URL.Path})
		}
	}))
	t.Cleanup(srv.Close)
	t.Setenv("ONEMIND_HUB", srv.URL)
	r := run(t, "", false, "apps", "backup", "immich")
	if r.code != 0 || !strings.Contains(r.out, "pi5") || !strings.Contains(r.out, "no_agent") || !strings.Contains(r.out, "reports no backup agent") {
		t.Fatalf("machine card %+v", r)
	}
	if r := run(t, "", false, "apps", "backup", "notes"); r.code != 0 || !strings.Contains(r.out, "the hub") {
		t.Fatalf("hub card %+v", r)
	}
	if r := run(t, "", false, "apps", "backup", "immich", "--json"); r.code != 0 || mustJSON2(t, r.out).(map[string]any)["node_id"] != "pi5" {
		t.Fatalf("json %+v", r)
	}
	if r := run(t, "", false, "apps", "backup", "nope"); r.code != ExitNotFound {
		t.Fatalf("unknown app %+v", r)
	}
	for _, m := range methods {
		if !strings.HasPrefix(m, "GET ") {
			t.Fatalf("a read made %q", m)
		}
	}
}
