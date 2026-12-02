// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"strings"
	"testing"
)

func TestAppsKitsListsMembersAndOnlyReads(t *testing.T) {
	kit := map[string]any{"id": "offline-knowledge", "name": "Offline Knowledge", "ready": false, "apps": []any{
		map[string]any{"id": "kiwix", "optional": false, "status": "not_installed", "risk": "green", "in_catalog": true},
		map[string]any{"id": "kolibri", "optional": true, "status": "not_installed", "in_catalog": false},
	}}
	g := newRouteGW(t, map[string]func(map[string]any) (int, any){
		"GET /v1/kits":                   func(map[string]any) (int, any) { return 200, []any{kit} },
		"GET /v1/kits/offline-knowledge": func(map[string]any) (int, any) { return 200, kit },
		"GET /v1/kits/none":              func(map[string]any) (int, any) { return 200, []any{} },
	})
	for _, args := range [][]string{{"apps", "kits"}, {"apps", "kits", "offline-knowledge"}} {
		r := run(t, "", false, args...)
		if r.code != 0 || !strings.Contains(r.out, "kiwix") || !strings.Contains(r.out, "green") || !strings.Contains(r.out, "not in the catalogue") {
			t.Fatalf("%v: %+v", args, r)
		}
	}
	if n := len(g.sent("POST", "/v1/actions")); n != 0 {
		t.Fatalf("a kit listing filed %d requests", n)
	}
}
