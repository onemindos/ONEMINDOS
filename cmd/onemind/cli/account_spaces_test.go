// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
)

func TestAccountSpacesSavesWithTheExportedRevision(t *testing.T) {
	isolate(t)
	t.Setenv("ONEMIND_TOKEN", "fixture")
	doc := map[string]any{"version": 1, "active_space_id": "home", "spaces": []any{}}
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/v1/me/spaces" {
			t.Errorf("unexpected route %s", r.URL.Path)
		}
		if r.Method == http.MethodPut {
			var sent map[string]any
			if err := json.NewDecoder(r.Body).Decode(&sent); err != nil || sent["active_space_id"] != "home" || r.Header.Get("If-Match") != `"rev"` {
				t.Errorf("wrong Spaces replacement %v, %v", sent, err)
			}
		}
		w.Header().Set("ETag", `"rev"`)
		jsonOut(w, 200, doc)
	}))
	defer server.Close()

	show := run(t, "", false, "--hub", server.URL, "account", "spaces", "show", "--json", "--etag")
	if show.code != 0 || strings.TrimSpace(show.errOut) != `"rev"` || !strings.Contains(show.out, "active_space_id") {
		t.Fatalf("show %+v", show)
	}
	save := run(t, show.out, false, "--hub", server.URL, "account", "spaces", "save", "--file", "-", "--if-match", `"rev"`, "--json")
	if save.code != 0 || !strings.Contains(save.out, "active_space_id") {
		t.Fatalf("save %+v", save)
	}
}
