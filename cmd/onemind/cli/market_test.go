// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"strings"
	"testing"
)

func TestMarketCatalogueAndUpdates(t *testing.T) {
	digest := "sha256:" + strings.Repeat("ab", 32)
	proposed := 0
	newRouteGW(t, map[string]func(map[string]any) (int, any){
		"GET /v1/market/catalogue": func(map[string]any) (int, any) {
			return 200, []any{map[string]any{"id": "ntfy", "version": "2.1.0", "signed_by": "channel", "licence_class": "L1",
				"images": []any{map[string]any{"ref": "docker.io/binwiederhier/ntfy", "tag": "v2.1.0", "digest": digest}}}}
		},
		"GET /v1/market/updates": func(map[string]any) (int, any) {
			return 200, []any{
				map[string]any{"app_id": "ntfy", "from_version": "2.0.0", "to_version": "2.1.0", "verdict": "ready", "action_id": nil},
				map[string]any{"app_id": "kuma", "from_version": "1.0.0", "to_version": "1.1.0", "verdict": "blocked", "reason": "scan is stale"},
			}
		},
		"POST /v1/market/updates/propose": func(map[string]any) (int, any) {
			proposed++
			return 200, map[string]any{"filed": []any{map[string]any{"app_id": "ntfy", "action_id": "act_1", "state": "awaiting_approval"}},
				"skipped": []any{map[string]any{"app_id": "kuma", "reason": "scan is stale"}}}
		},
	})
	for _, tc := range []struct {
		args []string
		want []string
	}{
		{[]string{"market", "catalogue"}, []string{"ntfy", "channel", "docker.io/binwiederhier/ntfy:v2.1.0@abababababab"}},
		{[]string{"market", "updates"}, []string{"ntfy", "2.0.0", "2.1.0", "ready", "blocked: scan is stale"}},
		{[]string{"market", "updates", "--propose"}, []string{"Requested the update of ntfy (act_1)", "Not requested: kuma (scan is stale)"}},
		{[]string{"market", "catalogue", "--json"}, []string{`"signed_by": "channel"`}},
	} {
		r := run(t, "", false, tc.args...)
		for _, want := range tc.want {
			if r.code != 0 || !strings.Contains(r.out, want) {
				t.Fatalf("%v: want %q in %+v", tc.args, want, r)
			}
		}
	}
	if proposed != 1 {
		t.Fatalf("propose called %d times", proposed)
	}
}
