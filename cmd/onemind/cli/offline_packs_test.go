// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
)

// packsHub answers like core/onemind_core/routers/offline_packs.py.
func packsHub(t *testing.T, got *[]string) {
	t.Helper()
	isolate(t)
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Header.Get("Authorization") != "Bearer "+ownerTok {
			jsonOut(w, 401, map[string]string{"error": "unauthenticated", "message": "no"})
			return
		}
		*got = append(*got, r.Method+" "+r.URL.Path)
		switch r.URL.Path {
		case "/v1/packs":
			jsonOut(w, 200, map[string]any{"dir": "/data/onemind/packs", "dir_exists": true, "trusted_keys": 1, "arch": "amd64", "message": nil,
				"packs": []any{
					map[string]any{"folder": "survival-books", "state": "signed", "kind": "knowledge", "total_bytes": 764000000,
						"message": "Signed by a trusted key and every size matches; check every file to finish."},
					map[string]any{"folder": "odd", "state": "unsigned", "message": "The pack has no signature (pack.json.sig), so it \x1b[31mcannot be trusted."}}})
		case "/v1/packs/survival-books":
			jsonOut(w, 200, map[string]any{"folder": "survival-books", "state": "file_mismatch", "message": "water.zim has different contents than the signed list; the pack cannot be used.",
				"files": []any{map[string]any{"path": "water.zim", "size": 21000000, "spdx": "CC-BY-SA-4.0", "state": "hash_differs"}}})
		default:
			jsonOut(w, 404, map[string]string{"error": "not_found", "message": "no offline pack folder with that name"})
		}
	}))
	t.Cleanup(srv.Close)
	t.Setenv("ONEMIND_HUB", srv.URL)
	t.Setenv("ONEMIND_TOKEN", ownerTok)
}

func TestStoragePacksListsEachPackWithItsState(t *testing.T) {
	var got []string
	packsHub(t, &got)
	r := run(t, "", false, "storage", "packs")
	if r.code != 0 {
		t.Fatalf("%+v", r)
	}
	for _, want := range []string{"Packs folder: /data/onemind/packs (pack-signing keys trusted by this OS: 1)", "survival-books", "knowledge", "0.76 GB",
		"signed - Signed by a trusted key", "unsigned - The pack has no signature (pack.json.sig), so it cannot be trusted."} {
		if !strings.Contains(r.out, want) {
			t.Errorf("missing %q in\n%s", want, r.out)
		}
	}
	if strings.Contains(r.out, "\x1b") {
		t.Errorf("terminal escape passed through:\n%q", r.out)
	}
	if len(got) != 1 || got[0] != "GET /v1/packs" {
		t.Errorf("requests %v", got)
	}
}

func TestStoragePacksFolderRunsTheFullCheckAndNamesTheBadFile(t *testing.T) {
	var got []string
	packsHub(t, &got)
	r := run(t, "", false, "storage", "packs", "survival-books")
	if r.code != 0 {
		t.Fatalf("%+v", r)
	}
	for _, want := range []string{"survival-books: file_mismatch - water.zim has different contents", "water.zim", "21000000", "CC-BY-SA-4.0", "hash_differs"} {
		if !strings.Contains(r.out, want) {
			t.Errorf("missing %q in\n%s", want, r.out)
		}
	}
	if r := run(t, "", false, "storage", "packs", "nope"); r.code == 0 {
		t.Errorf("an unknown pack must fail: %+v", r)
	}
	if r := run(t, "", false, "--json", "storage", "packs"); r.code != 0 || !strings.Contains(r.out, `"trusted_keys": 1`) {
		t.Errorf("--json: %+v", r)
	}
}
