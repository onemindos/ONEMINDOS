// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
)

func TestMapPositionSetAndGet(t *testing.T) {
	isolate(t)
	var sent map[string]any
	pos := map[string]any{"asset_id": "Cart_1", "kind": "device", "site_id": "yard", "x": 3, "y": 7, "z": 0,
		"lat": 40.0007, "lon": 170.0003, "heading_deg": 45, "accuracy_m": 0.5, "source": "survey", "age_s": 12}
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/v1/assets/Cart_1/position" || r.Header.Get("Authorization") != "Bearer "+ownerTok {
			jsonOut(w, 404, map[string]string{"error": "not_found", "message": "No position for this asset"})
			return
		}
		if r.Method == http.MethodPut {
			_ = json.NewDecoder(r.Body).Decode(&sent)
		}
		jsonOut(w, 200, pos)
	}))
	t.Cleanup(srv.Close)
	t.Setenv("ONEMIND_HUB", srv.URL)
	t.Setenv("ONEMIND_TOKEN", ownerTok)
	r := run(t, "", false, "map", "position", "set", "Cart_1", "--site", "yard", "--x", "3", "--y", "7", "--heading", "45",
		"--accuracy", "0.5", "--source", "survey", "--floor", "ground", "--time", "2026-12-06T12:00:00Z")
	if r.code != 0 || !strings.Contains(r.out, "Cart_1 (device) on yard") {
		t.Fatalf("set %+v", r)
	}
	want := map[string]any{"kind": "device", "site_id": "yard", "x": 3.0, "y": 7.0, "z": 0.0, "heading_deg": 45.0,
		"accuracy_m": 0.5, "source": "survey", "time": "2026-12-06T12:00:00Z", "floor_id": "ground"}
	for k, v := range want {
		if sent[k] != v {
			t.Fatalf("body %s = %v, want %v (%#v)", k, sent[k], v, sent)
		}
	}
	if _, ok := sent["area_id"]; ok {
		t.Fatalf("an unset area is not sent: %#v", sent)
	}
	if r := run(t, "", false, "map", "position", "set", "Cart_1", "--site", "yard", "--time", "noon"); r.code != ExitUsage {
		t.Fatalf("a bad time is refused before sending: %+v", r)
	}
	if r := run(t, "", false, "map", "position", "get", "Cart_1"); r.code != 0 || !strings.Contains(r.out, "12 s ago") {
		t.Fatalf("get %+v", r)
	}
	if r := run(t, "", false, "map", "position", "get", "Other"); r.code != ExitNotFound {
		t.Fatalf("missing %+v", r)
	}
}
