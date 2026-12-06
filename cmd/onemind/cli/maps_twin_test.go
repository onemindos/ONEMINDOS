// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
)

func TestMapTwinPlaceShowAndUnplace(t *testing.T) {
	isolate(t)
	t.Setenv("ONEMIND_TOKEN", "fixture")
	var placed map[string]any
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		switch {
		case r.Method == http.MethodPut && r.URL.Path == "/v1/map/twin/places/box":
			if err := json.NewDecoder(r.Body).Decode(&placed); err != nil {
				t.Errorf("bad body %v", err)
			}
			jsonOut(w, 200, map[string]any{"key": "box", "lat": placed["lat"], "lon": placed["lon"], "source": "owner", "set_at": "2026-12-06T10:00:00Z"})
		case r.Method == http.MethodGet && r.URL.Path == "/v1/map/twin":
			jsonOut(w, 200, map[string]any{"places": []any{map[string]any{"key": "box", "lat": 40.7128, "lon": -74.006, "source": "owner", "set_at": "2026-12-06T10:00:00Z"}}})
		case r.Method == http.MethodDelete && r.URL.Path == "/v1/map/twin/places/node:nuc-1":
			w.WriteHeader(http.StatusNoContent)
		default:
			t.Errorf("unexpected %s %s", r.Method, r.URL.Path)
		}
	}))
	defer server.Close()

	put := run(t, "", false, "--hub", server.URL, "map", "twin", "place", "box", "--lat", "40.7128", "--lon", "-74.006")
	if put.code != 0 || placed["lat"] != 40.7128 || placed["lon"] != -74.006 || !strings.Contains(put.out, "Placed box") {
		t.Fatalf("place %+v %v", put, placed)
	}
	if bad := run(t, "", false, "--hub", server.URL, "map", "twin", "place", "box", "--lat", "40"); bad.code == 0 {
		t.Fatalf("a missing --lon must be refused: %+v", bad)
	}
	show := run(t, "", false, "--hub", server.URL, "map", "twin", "show")
	if show.code != 0 || !strings.Contains(show.out, "40.71280, -74.00600") {
		t.Fatalf("show %+v", show)
	}
	if noYes := run(t, "", false, "--hub", server.URL, "map", "twin", "unplace", "node:nuc-1"); noYes.code == 0 {
		t.Fatalf("unplace without --yes must be refused: %+v", noYes)
	}
	del := run(t, "", false, "--hub", server.URL, "map", "twin", "unplace", "node:nuc-1", "--yes")
	if del.code != 0 || !strings.Contains(del.out, "Took node:nuc-1 off the map") {
		t.Fatalf("unplace %+v", del)
	}
}

func TestAccountMapScenesShowAndSave(t *testing.T) {
	isolate(t)
	t.Setenv("ONEMIND_TOKEN", "fixture")
	doc := map[string]any{"scenes": []any{map[string]any{"id": "garage", "name": "Garage", "view": "plan"}}}
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/v1/me/map-scenes" {
			t.Errorf("unexpected route %s", r.URL.Path)
		}
		if r.Method == http.MethodPut {
			var sent map[string]any
			if err := json.NewDecoder(r.Body).Decode(&sent); err != nil || len(list(sent["scenes"])) != 1 {
				t.Errorf("wrong scenes %v, %v", sent, err)
			}
		}
		jsonOut(w, 200, doc)
	}))
	defer server.Close()

	show := run(t, "", false, "--hub", server.URL, "account", "map-scenes", "show")
	if show.code != 0 || !strings.Contains(show.out, "1 saved Map scenes") {
		t.Fatalf("show %+v", show)
	}
	body, _ := json.Marshal(doc)
	save := run(t, string(body), false, "--hub", server.URL, "account", "map-scenes", "save", "--file", "-")
	if save.code != 0 || !strings.Contains(save.out, "Saved 1 Map scenes") {
		t.Fatalf("save %+v", save)
	}
}
