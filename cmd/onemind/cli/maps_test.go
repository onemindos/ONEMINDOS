// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"encoding/json"
	"io"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"testing"
)

func startMapsHub(t *testing.T) *[]string {
	t.Helper()
	isolate(t)
	var calls []string
	var mu sync.Mutex
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		mu.Lock()
		defer mu.Unlock()
		b, _ := io.ReadAll(r.Body)
		calls = append(calls, r.Method+" "+r.URL.RequestURI()+" "+string(b))
		switch {
		case r.URL.Path == "/v1/instance":
			jsonOut(w, 200, map[string]any{"name": "Box", "version": "0.1.0", "hub_node_id": "n"})
		case r.URL.Path == "/v1/map/packs" && r.URL.Query().Get("region") == "us-east":
			jsonOut(w, 200, map[string]any{"available_region": map[string]any{
				"id": "us-east", "region": "Eastern United States", "bytes": 980000001, "sha256": strings.Repeat("a", 64),
			}})
		case r.URL.Path == "/v1/map/packs" && r.URL.Query().Has("region"):
			jsonOut(w, 404, map[string]string{"error": "not_found", "message": "Map region not found"})
		case r.URL.Path == "/v1/map/packs":
			jsonOut(w, 200, map[string]any{"free_bytes": 20500000000, "packs": []any{map[string]any{"id": "eu-west", "region": "Western Europe", "bytes": 412000000, "installed_at": "2026-11-01T10:00:00Z"}}})
		case r.URL.Path == "/v1/map/regions":
			jsonOut(w, 200, map[string]any{"state": "ready", "url": "https://maps.example.test/regions.json", "key_sha256": strings.Repeat("b", 64),
				"regions": []any{map[string]any{"id": "us-east", "region": "Eastern United States", "bytes": 980000001, "sha256": strings.Repeat("a", 64), "installed": false}}})
		case r.URL.Path == "/v1/map/imports":
			jsonOut(w, 200, map[string]any{"folder": ".incoming", "files": []any{
				map[string]any{"name": "planet.pmtiles", "bytes": 75000000000, "format": "pmtiles", "ok": true},
				map[string]any{"name": "planet.mbtiles", "bytes": 80000000000, "format": "mbtiles", "ok": false, "problem": "convert it first"}}})
		case r.URL.Path == "/v1/map/places":
			jsonOut(w, 200, map[string]any{"state": "ready", "precision": "city", "street_level": false,
				"attribution": "Places: GeoNames (geonames.org), CC BY 4.0", "places": []any{map[string]any{
					"name": "Springfield", "admin1": "Illinois", "country": "US", "lat": 39.80172, "lon": -89.64371,
					"population": 114394, "label": "Springfield, Illinois, US"}}})
		case r.URL.Path == "/v1/sites":
			jsonOut(w, 200, []any{map[string]any{"id": "home", "name": "Family house", "floors": []any{1}, "areas": []any{1, 2}}})
		case r.Method == http.MethodPost && r.URL.Path == "/v1/actions":
			var in map[string]any
			_ = json.Unmarshal(b, &in)
			jsonOut(w, 201, map[string]any{"id": "act-3", "type": in["type"], "state": "awaiting_approval"})
		case r.URL.Path == "/v1/subjects":
			jsonOut(w, 200, map[string]any{"kinds": []any{map[string]any{"kind": "sensor", "stream": "SENSORS", "retention": map[string]any{"policy": "limits"},
				"subjects": []any{map[string]any{"publishers": []any{"app", "node"}}}}}})
		case r.URL.Path == "/v1/subjects/check":
			jsonOut(w, 200, map[string]any{"ok": r.URL.Query().Get("publisher") == "node", "reason": "checked", "kind": "sensor", "pattern": "om.sensor.>"})
		default:
			jsonOut(w, 404, map[string]string{"error": "not_found", "message": r.URL.Path})
		}
	}))
	t.Cleanup(srv.Close)
	t.Setenv("ONEMIND_HUB", srv.URL)
	t.Setenv("ONEMIND_TOKEN", ownerTok)
	return &calls
}

func TestMapPacksAndSitesList(t *testing.T) {
	startMapsHub(t)
	r := run(t, "", false, "map", "packs", "list")
	for _, want := range []string{"free for map packs: 20.5 GB", "eu-west", "Western Europe", "412 MB"} {
		if r.code != 0 || !strings.Contains(r.out, want) {
			t.Fatalf("missing %q: %+v", want, r)
		}
	}
	r = run(t, "", false, "map", "sites", "list")
	if r.code != 0 || !strings.Contains(r.out, "Family house") || !strings.Contains(r.out, "1") || !strings.Contains(r.out, "2") {
		t.Fatalf("sites %+v", r)
	}
}

func TestMapPackRequestsOnlyFileAnAction(t *testing.T) {
	calls := startMapsHub(t)
	if r := run(t, "", false, "map", "packs", "remove", "eu-west"); r.code != 0 || !strings.Contains(r.out, "act-3") {
		t.Fatalf("remove %+v", r)
	}
	if r := run(t, "", false, "map", "packs", "add", "us-east", "--reason", "trip"); r.code != 0 {
		t.Fatalf("add %+v", r)
	}
	var posts []string
	for _, c := range *calls {
		if strings.HasPrefix(c, "POST /v1/actions") {
			posts = append(posts, c)
		}
		if strings.Contains(c, "/approve") {
			t.Fatalf("the CLI must never approve: %v", *calls)
		}
	}
	if len(posts) != 2 || !strings.Contains(posts[0], `"type":"map.pack.remove"`) || !strings.Contains(posts[0], `"pack_id":"eu-west"`) ||
		!strings.Contains(posts[1], `"type":"map.pack.add"`) || !strings.Contains(posts[1], `"region_id":"us-east"`) || !strings.Contains(posts[1], `"reason":"trip"`) {
		t.Fatalf("posts %q", posts)
	}
}

func TestMapsFetchShowsSignedSizeAndRequestsApproval(t *testing.T) {
	calls := startMapsHub(t)
	r := run(t, "", false, "maps", "fetch", "us-east", "--preview", "--json")
	if r.code != 0 || !strings.Contains(r.out, `"bytes": 980000001`) {
		t.Fatalf("preview: %+v", r)
	}
	if r = run(t, "", false, "maps", "fetch", "unknown"); r.code == 0 {
		t.Fatalf("unknown region: %+v", r)
	}
	for _, call := range *calls {
		if strings.HasPrefix(call, "POST") {
			t.Fatalf("preview or a missing region filed an action: %q", call)
		}
	}

	r = run(t, "", false, "maps", "fetch", "us-east", "--reason", "offline trip")
	if r.code != 0 || !strings.Contains(r.out, "Eastern United States: 980000001 bytes\nMap pack download requested.") ||
		!strings.Contains(r.out, "onemind actions info act-3") {
		t.Fatalf("fetch: %+v", r)
	}
	last := (*calls)[len(*calls)-1]
	for _, want := range []string{"POST /v1/actions ", `"type":"map.pack.add"`, `"region_id":"us-east"`,
		`"expected_bytes":980000001`, `"expected_sha256":"` + strings.Repeat("a", 64) + `"`} {
		if !strings.Contains(last, want) {
			t.Fatalf("missing %q in %q", want, last)
		}
	}
}

func TestSubjectsListAndCheck(t *testing.T) {
	calls := startMapsHub(t)
	r := run(t, "", false, "subjects", "list")
	if r.code != 0 || !strings.Contains(r.out, "sensor") || !strings.Contains(r.out, "node,app") || !strings.Contains(r.out, "SENSORS") {
		t.Fatalf("list %+v", r)
	}
	r = run(t, "", false, "subjects", "check", "om.sensor.x", "--publisher", "node", "--owner-id", "n1")
	if r.code != 0 || !strings.Contains(r.out, "allowed") || strings.Contains(r.out, "not allowed") {
		t.Fatalf("check %+v", r)
	}
	if got := (*calls)[len(*calls)-1]; !strings.Contains(got, "owner_id=n1") || !strings.Contains(got, "publisher=node") {
		t.Fatalf("query %q", got)
	}
	if r := run(t, "", false, "subjects", "check", "om.sensor.x", "--publisher", "app"); r.code != 0 || !strings.Contains(r.out, "not allowed") {
		t.Fatalf("a refusal is an answer, not an error: %+v", r)
	}
	if r := run(t, "", false, "subjects", "check", "x", "--publisher", "robot"); r.code == 0 {
		t.Fatalf("an unknown publisher is refused: %+v", r)
	}
}

func TestMapRegionsImportsAndCatalogue(t *testing.T) {
	calls := startMapsHub(t)
	r := run(t, "", false, "maps", "regions")
	for _, want := range []string{"us-east", "Eastern United States", "0.98 GB", "maps.example.test"} {
		if r.code != 0 || !strings.Contains(r.out, want) {
			t.Fatalf("regions missing %q: %+v", want, r)
		}
	}
	r = run(t, "", false, "maps", "import")
	if r.code != 0 || !strings.Contains(r.out, "planet.pmtiles") || !strings.Contains(r.out, "convert it first") || !strings.Contains(r.out, ".incoming") {
		t.Fatalf("import list: %+v", r)
	}
	if r = run(t, "", false, "maps", "import", "planet.pmtiles", "--id", "planet", "--name", "World"); r.code != 0 || !strings.Contains(r.out, "act-3") {
		t.Fatalf("import: %+v", r)
	}
	key := filepath.Join(t.TempDir(), "regions.pub")
	if err := os.WriteFile(key, []byte("-----BEGIN PUBLIC KEY-----\nabc\n-----END PUBLIC KEY-----\n"), 0o600); err != nil {
		t.Fatal(err)
	}
	if r = run(t, "", false, "maps", "catalogue", "set", "--url", "https://maps.example.test/regions.json", "--public-key-file", key); r.code != 0 {
		t.Fatalf("catalogue set: %+v", r)
	}
	if r = run(t, "", false, "maps", "catalogue", "set", "--public-key-file", filepath.Join(t.TempDir(), "missing.pub")); r.code == 0 {
		t.Fatalf("an unreadable key file must be refused: %+v", r)
	}
	var posts []string
	for _, c := range *calls {
		if strings.HasPrefix(c, "POST /v1/actions") {
			posts = append(posts, c)
		}
		if strings.Contains(c, "/approve") {
			t.Fatalf("the CLI must never approve: %v", *calls)
		}
	}
	if len(posts) != 2 || !strings.Contains(posts[0], `"type":"map.pack.import"`) || !strings.Contains(posts[0], `"file":"planet.pmtiles"`) ||
		!strings.Contains(posts[0], `"id":"planet"`) || !strings.Contains(posts[0], `"region":"World"`) ||
		!strings.Contains(posts[1], `"type":"map.catalogue.set"`) || !strings.Contains(posts[1], `"url":"https://maps.example.test/regions.json"`) ||
		!strings.Contains(posts[1], "BEGIN PUBLIC KEY") {
		t.Fatalf("posts %q", posts)
	}
}

func TestMapPlacesFindsATownOffline(t *testing.T) {
	calls := startMapsHub(t)
	r := run(t, "", false, "map", "places", "Springfield, IL", "--limit", "3")
	for _, want := range []string{"Springfield, Illinois, US", "39.80172, -89.64371", "GeoNames"} {
		if r.code != 0 || !strings.Contains(r.out, want) {
			t.Fatalf("missing %q: %+v", want, r)
		}
	}
	found := false
	for _, c := range *calls {
		found = found || strings.HasPrefix(c, "GET /v1/map/places?limit=3&q=Springfield%2C+IL ")
	}
	if !found {
		t.Fatalf("calls %q", *calls)
	}
}
