// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"net/http"
	"strings"
	"testing"
)

func TestCallsStatusReadsOnlyRelayConfiguration(t *testing.T) {
	const path = "/v1/calls"
	gateway := newRouteGW(t, map[string]func(map[string]any) (int, any){
		"GET " + path: func(map[string]any) (int, any) {
			return 200, map[string]any{"configured": true}
		},
	})
	result := run(t, "", false, "calls", "status", "--json")
	if result.code != 0 || !strings.Contains(result.out, `"configured": true`) {
		t.Fatalf("calls status: %+v", result)
	}
	if sent := gateway.sent(http.MethodGet, path); len(sent) != 1 || sent[0].query != "summary=true" {
		t.Fatalf("calls status: %+v", sent)
	}
}
