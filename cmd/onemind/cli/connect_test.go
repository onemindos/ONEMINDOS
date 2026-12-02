// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"crypto/ecdh"
	"crypto/rand"
	"encoding/base64"
	"encoding/json"
	"io"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
)

func TestConnectTodoistSealsKeyBeforeSending(t *testing.T) {
	isolate(t)
	box, err := ecdh.X25519().GenerateKey(rand.Reader)
	if err != nil {
		t.Fatal(err)
	}
	fixture := "synthetic-connector-test-value"
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		switch r.Method + " " + r.URL.Path {
		case "GET /v1/secrets/public-key":
			jsonOut(w, 200, map[string]string{"key": base64.RawURLEncoding.EncodeToString(box.PublicKey().Bytes()), "key_id": "fixture"})
		case "POST /v1/connectors/todoist/start":
			body, err := io.ReadAll(r.Body)
			if err != nil || strings.Contains(string(body), fixture) || r.Header.Get("Idempotency-Key") == "" {
				t.Error("request was not sealed and keyed")
			}
			var form struct{ Sealed map[string]string }
			if json.Unmarshal(body, &form) != nil || form.Sealed["alg"] != "X25519-AES256GCM" || form.Sealed["kid"] != "fixture" || form.Sealed["ct"] == "" {
				t.Error("missing sealing envelope")
			}
			jsonOut(w, 200, map[string]any{"provider": "todoist", "connected": true, "move_offer": true})
		default:
			t.Errorf("unexpected request %s %s", r.Method, r.URL.Path)
			http.NotFound(w, r)
		}
	}))
	t.Cleanup(server.Close)
	t.Setenv("ONEMIND_HUB", server.URL)
	t.Setenv("ONEMIND_TOKEN", ownerTok)
	got := run(t, fixture+"\n", false, "connect", "todoist", "--key-stdin", "--json")
	if got.code != 0 || strings.Contains(got.out+got.errOut, fixture) || !strings.Contains(got.out, `"connected": true`) {
		t.Fatal("expected a connected status and no plaintext secret")
	}
}
