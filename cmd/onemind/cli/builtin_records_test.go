// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"net/http"
	"strings"
	"testing"
)

func TestBuiltinRecordsDiscoverAppAndReadItsRecords(t *testing.T) {
	record := map[string]any{"id": "rec-1", "kind": "note", "title": "Packing list", "body": "extra layers", "version": 1}
	const records = "/v1/builtin-apps/sample/records"
	g := newRouteGW(t, map[string]func(map[string]any) (int, any){
		"GET /v1/builtin-apps": func(map[string]any) (int, any) {
			return 200, []any{map[string]any{"id": "sample", "name": "Sample app", "cli_group": "sample", "state": "records"}}
		},
		"GET " + records: func(map[string]any) (int, any) {
			return 200, []any{record}
		},
		"GET /v1/builtin-apps/notes/records/rec-1": func(map[string]any) (int, any) {
			return 200, record
		},
		"GET " + records + "/rec-1/history": func(map[string]any) (int, any) {
			return 200, []any{record}
		},
	})
	for _, tc := range []struct {
		args []string
		want string
	}{
		{[]string{"apps", "registry"}, "apps records list sample"},
		{[]string{"apps", "records", "search", "sample", "packing", "list", "--cursor", "next", "--json"}, `"title": "Packing list"`},
		{[]string{"notes", "records", "get", "rec-1"}, "extra layers"},
		{[]string{"apps", "records", "history", "sample", "rec-1"}, "Packing list"},
	} {
		if r := run(t, "", false, tc.args...); r.code != 0 || !strings.Contains(r.out, tc.want) {
			t.Fatalf("%v: %+v", tc.args, r)
		}
	}
	if sent := g.sent(http.MethodGet, records); len(sent) != 1 || sent[0].query != "cursor=next&limit=50&q=packing+list" {
		t.Fatalf("search: %+v", sent)
	}
}

func TestBuiltinRecordChangesOnlyFileApprovalRequests(t *testing.T) {
	const requests = "/v1/builtin-apps/notes/record-requests"
	g := newRouteGW(t, map[string]func(map[string]any) (int, any){
		"POST " + requests: func(map[string]any) (int, any) {
			return 201, map[string]any{"id": "act-1", "state": "awaiting_approval"}
		},
	})
	for _, tc := range []struct {
		args  []string
		input string
	}{
		{[]string{"notes", "records", "create", "--file", "-"}, `{"kind":"note","title":"Packing list","body":"extra layers"}`},
		{[]string{"notes", "records", "update", "rec-1", "--file", "-"}, `{"kind":"note","title":"Revised","body":"","version":1}`},
		{[]string{"notes", "records", "delete", "rec-1", "--version", "2"}, ""},
	} {
		if r := run(t, tc.input, false, tc.args...); r.code != 0 || !strings.Contains(r.out, "Waiting for an owner") {
			t.Fatalf("%v: %+v", tc.args, r)
		}
	}
	sent := g.sent(http.MethodPost, requests)
	if len(sent) != 3 || sent[0].body["change"] != "create" || sent[1].body["change"] != "update" ||
		sent[2].body["change"] != "delete" || sent[0].body["record_id"] != nil ||
		obj(sent[0].body["record"])["title"] != "Packing list" || sent[1].body["record_id"] != "rec-1" ||
		obj(sent[1].body["record"])["version"] != float64(1) || sent[2].body["version"] != float64(2) {
		t.Fatalf("requests: %+v", sent)
	}
	for _, key := range g.header(http.MethodPost, requests, "Idempotency-Key") {
		if key == "" {
			t.Fatal("request did not carry an idempotency key")
		}
	}
	g.neverApproved(t)
}

func TestAppsRegistryAllListsEveryKind(t *testing.T) {
	newRouteGW(t, map[string]func(map[string]any) (int, any){
		"GET /v1/app-registry": func(map[string]any) (int, any) {
			return 200, []any{
				map[string]any{"id": "notes", "name": "Notes", "kind": "builtin", "open": map[string]any{"route": "/notes"}, "cli": "notes"},
				map[string]any{"id": "ntfy", "name": "ntfy", "kind": "market", "open": map[string]any{"route": "/installed/ntfy"}, "cli": "apps info ntfy"},
				map[string]any{"id": "com.brave.Browser", "name": "Brave", "kind": "desktop", "open": map[string]any{"flatpak": "com.brave.Browser"}, "cli": "desktop-app launch com.brave.Browser"},
			}
		},
	})
	r := run(t, "", false, "apps", "registry", "--all")
	for _, want := range []string{"builtin", "/installed/ntfy", "apps info ntfy", "flatpak com.brave.Browser", "desktop-app launch com.brave.Browser"} {
		if r.code != 0 || !strings.Contains(r.out, want) {
			t.Fatalf("want %q in %+v", want, r)
		}
	}
}
