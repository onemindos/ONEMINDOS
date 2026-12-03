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

func TestCallsDialAndEndSendOneSignalEach(t *testing.T) {
	const path = "/v1/calls"
	gateway := newRouteGW(t, map[string]func(map[string]any) (int, any){
		"POST " + path: func(map[string]any) (int, any) { return 200, map[string]any{"configured": true} },
	})
	if r := run(t, "", false, "calls", "dial", "ana", "--mode", "video", "--json"); r.code != 0 {
		t.Fatalf("calls dial: %+v", r)
	}
	id := "7d4f1c1e-2c1b-4a4e-9a55-0d6f5d1b7a10"
	if r := run(t, "", false, "calls", "end", id); r.code != 0 || !strings.Contains(r.out, "Call end sent.") {
		t.Fatalf("calls end: %+v", r)
	}
	sent := gateway.sent(http.MethodPost, path)
	if len(sent) != 2 || sent[0].body["action"] != "dial" || sent[0].body["to"] != "ana" || sent[0].body["mode"] != "video" ||
		sent[1].body["action"] != "end" || sent[1].body["id"] != id || sent[0].idem == "" || sent[0].idem == sent[1].idem {
		t.Fatalf("calls signals: %+v", sent)
	}
}

func TestCallsDialRejectsAnUnknownMode(t *testing.T) {
	newRouteGW(t, map[string]func(map[string]any) (int, any){})
	if r := run(t, "", false, "calls", "dial", "ana", "--mode", "hologram"); r.code == 0 {
		t.Fatalf("calls dial accepted a bad mode: %+v", r)
	}
}
