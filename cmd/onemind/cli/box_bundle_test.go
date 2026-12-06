// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"crypto/sha256"
	"encoding/base64"
	"encoding/hex"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestBoxBundleCLI(t *testing.T) {
	isolate(t)
	key := strings.Repeat("AAAA-", 12) + "AAAA"
	passphrase := "a long export passphrase"
	sealed := []byte("ONEMIND-BOX-BUNDLE\nsealed")
	sum := sha256.Sum256(sealed)
	var seen []string
	hub := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		seen = append(seen, r.Method+" "+r.URL.Path)
		var body map[string]any
		if r.Body != nil {
			_ = json.NewDecoder(r.Body).Decode(&body)
		}
		switch r.Method + " " + r.URL.Path {
		case "POST /v1/box/exports":
			if body["recovery_key"] != key || body["passphrase"] != passphrase || r.Header.Get("Idempotency-Key") == "" {
				t.Errorf("export request body or key header wrong: %v", body)
			}
			jsonOut(w, 202, map[string]any{"id": "act-export", "type": "box.export.download", "state": "awaiting_approval"})
		case "GET /v1/box/exports/act-export/file":
			jsonOut(w, 200, map[string]any{"filename": "x.omb", "size": len(sealed), "sha256": hex.EncodeToString(sum[:]),
				"bundle": base64.StdEncoding.EncodeToString(sealed)})
		case "POST /v1/box/imports/inspect":
			if body["bundle"] != base64.StdEncoding.EncodeToString(sealed) || body["recovery_key"] != key || body["sections"] != nil {
				t.Errorf("inspect body wrong: %v", body)
			}
			jsonOut(w, 200, map[string]any{"bundle_sha256": "abc", "source": map[string]any{"box_name": "home-hub"},
				"plan": []any{map[string]any{"section": "box", "field": "box_name", "action": "change", "incoming": "home-hub"}}})
		case "POST /v1/box/imports":
			if body["recovery_key"] != key || r.Header.Get("Idempotency-Key") == "" {
				t.Errorf("import body wrong: %v", body)
			}
			if s, _ := body["sections"].([]any); len(s) != 1 || s[0] != "box" {
				t.Errorf("sections not sent: %v", body["sections"])
			}
			jsonOut(w, 202, map[string]any{"id": "act-import", "type": "box.import", "state": "awaiting_approval"})
		default:
			t.Errorf("unexpected request %s %s", r.Method, r.URL.Path)
			jsonOut(w, 404, nil)
		}
	}))
	defer hub.Close()
	t.Setenv("ONEMIND_HUB", hub.URL)
	t.Setenv("ONEMIND_TOKEN", ownerTok)

	if res := run(t, key+"\n", false, "box", "export", "--passphrase"); res.code == 0 {
		t.Fatal("a missing passphrase line must be refused before any request")
	}
	if res := run(t, key+"\nshort\n", false, "box", "export", "--passphrase"); res.code == 0 {
		t.Fatal("a short passphrase must be refused before any request")
	}
	res := run(t, key+"\n"+passphrase+"\n", false, "box", "export", "--passphrase")
	if res.code != 0 || !strings.Contains(res.out, "act-export") || strings.Contains(res.out+res.errOut, key) ||
		strings.Contains(res.out+res.errOut, passphrase) {
		t.Fatalf("export did not file a request without disclosure: %+v", res)
	}
	out := filepath.Join(t.TempDir(), "box.omb")
	res = run(t, "", false, "box", "download", "act-export", "--out", out)
	if res.code != 0 {
		t.Fatalf("download failed: %+v", res)
	}
	got, err := os.ReadFile(out)
	info, _ := os.Stat(out)
	if err != nil || string(got) != string(sealed) || info.Mode().Perm() != 0o600 {
		t.Fatal("download did not write the sealed file with mode 0600")
	}
	res = run(t, key+"\n", false, "box", "import", out, "--dry-run")
	if res.code != 0 || !strings.Contains(res.out, "home-hub") || strings.Contains(res.out, key) {
		t.Fatalf("dry run did not show the plan: %+v", res)
	}
	res = run(t, key+"\n", false, "box", "import", out, "--sections", "box")
	if res.code != 0 || !strings.Contains(res.out, "act-import") {
		t.Fatalf("import did not file a request: %+v", res)
	}
	if res := run(t, key+"\n", false, "box", "import", out, "--root", "nothex"); res.code == 0 {
		t.Fatal("a malformed root fingerprint must be refused")
	}
	want := []string{"POST /v1/box/exports", "GET /v1/box/exports/act-export/file", "POST /v1/box/imports/inspect", "POST /v1/box/imports"}
	if strings.Join(seen, ",") != strings.Join(want, ",") {
		t.Fatalf("requests = %v", seen)
	}
}
