// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
)

func TestStudioListsTemplatesAndPlansWithoutRequestingInstallation(t *testing.T) {
	isolate(t)
	planned := make(chan map[string]any, 1)
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		switch r.Method + " " + r.URL.Path {
		case "GET /v1/studio/templates":
			jsonOut(w, 200, map[string]any{"templates": []any{map[string]any{"id": "private-web", "name": "Private web service"}}})
		case "POST /v1/studio/plan":
			var body map[string]any
			if err := json.NewDecoder(r.Body).Decode(&body); err != nil {
				t.Error(err)
			}
			planned <- body
			jsonOut(w, 200, map[string]any{"app_id": "test-web", "verdict": "ready", "revision": 1, "action_type": "app.install"})
		default:
			t.Errorf("unexpected request %s %s", r.Method, r.URL.Path)
			http.NotFound(w, r)
		}
	}))
	t.Cleanup(server.Close)
	t.Setenv("ONEMIND_HUB", server.URL)
	t.Setenv("ONEMIND_TOKEN", ownerTok)
	list := run(t, "", false, "studio", "templates")
	if list.code != 0 || !strings.Contains(list.out, "private-web") {
		t.Fatalf("templates %+v", list)
	}
	plan := run(t, "", false, "studio", "plan", "private-web", "test-web", "Test web", "--json")
	if plan.code != 0 || !strings.Contains(plan.out, `"verdict": "ready"`) {
		t.Fatalf("plan %+v", plan)
	}
	if body := <-planned; body["template"] != "private-web" || body["app_id"] != "test-web" {
		t.Fatalf("sent %v", body)
	}
}
