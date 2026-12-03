// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"net/http"
	"strings"
	"testing"
)

func TestNearbyOfferWaitsForTheRecipient(t *testing.T) {
	const path = "/v1/nearby-share"
	gateway := newRouteGW(t, map[string]func(map[string]any) (int, any){
		"POST " + path: func(map[string]any) (int, any) {
			return 200, map[string]any{"offers": []any{}}
		},
	})
	result := run(t, "", false, "nearby", "offer", "recipient", "shared", "/handbook.txt")
	if result.code != 0 || !strings.Contains(result.out, "recipient can review") {
		t.Fatalf("nearby offer: %+v", result)
	}
	result = run(t, "", false, "nearby", "offer", "recipient", "shared", "/handbook.txt")
	if result.code != 0 {
		t.Fatalf("nearby re-offer: %+v", result)
	}
	sent := gateway.sent(http.MethodPost, path)
	if len(sent) != 2 || sent[0].body["action"] != "offer" || sent[0].body["to"] != "recipient" {
		t.Fatalf("nearby offer: %+v", sent)
	}
	if keys := gateway.header(http.MethodPost, path, "Idempotency-Key"); len(keys) != 2 || keys[0] == "" || keys[1] == "" || keys[0] == keys[1] {
		t.Fatalf("nearby offer keys: %v", keys)
	}
	gateway.neverApproved(t)
}
