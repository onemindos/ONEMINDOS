// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"crypto/aes"
	"crypto/cipher"
	"crypto/ecdh"
	"crypto/hkdf"
	"crypto/rand"
	"crypto/sha256"
	"encoding/base64"
	"encoding/json"
	"strings"
	"testing"
)

// openSealed opens a sealed envelope as the box would (appsecrets/crypto.py), for one context.
func openSealed(t *testing.T, box *ecdh.PrivateKey, sealed map[string]any, context string) map[string]any {
	t.Helper()
	epk, _ := base64.RawURLEncoding.DecodeString(str(sealed["epk"]))
	ct, _ := base64.RawURLEncoding.DecodeString(str(sealed["ct"]))
	pub, err := ecdh.X25519().NewPublicKey(epk)
	if err != nil {
		t.Fatal(err)
	}
	shared, err := box.ECDH(pub)
	if err != nil {
		t.Fatal(err)
	}
	sym, err := hkdf.Key(sha256.New, shared, append(epk, box.PublicKey().Bytes()...), "onemind sealed-input v1", 32)
	if err != nil {
		t.Fatal(err)
	}
	block, _ := aes.NewCipher(sym)
	gcm, _ := cipher.NewGCM(block)
	plain, err := gcm.Open(nil, ct[:12], ct[12:], []byte(context))
	if err != nil {
		t.Fatalf("sealed for another context: %v", err)
	}
	var out map[string]any
	if err := json.Unmarshal(plain, &out); err != nil {
		t.Fatal(err)
	}
	return out
}

func TestAICLISealsTheKeyFilesChangesAndSetsTheRule(t *testing.T) {
	box, err := ecdh.X25519().GenerateKey(rand.Reader)
	if err != nil {
		t.Fatal(err)
	}
	const fixture = "fixture-key-for-cli-tests-only"
	g := newRouteGW(t, map[string]func(map[string]any) (int, any){
		"GET /v1/secrets/public-key": func(map[string]any) (int, any) {
			return 200, map[string]string{"key": base64.RawURLEncoding.EncodeToString(box.PublicKey().Bytes()), "key_id": "fixture"}
		},
		"GET /v1/ai": func(map[string]any) (int, any) {
			return 200, map[string]any{"provider": "anthropic", "model": "claude-opus-5-5", "chat_enabled": false,
				"key_set": true, "key_last4": "only", "version": 3,
				"chat":  map[string]any{"message": "A key is stored. Turn Legacy chat on to use it."},
				"voice": map[string]any{"message": "No voice engine on this box."},
				"rule":  map[string]any{"on": false, "text": []any{"Legacy may start an app you already installed without asking."}}}
		},
		"POST /v1/ai/test": func(map[string]any) (int, any) {
			return 200, map[string]any{"ok": true, "message": "Connected: claude-opus-5-5",
				"models": []any{map[string]any{"id": "claude-opus-5-5", "display_name": "Claude Opus 5.5"}}}
		},
		"POST /v1/ai/settings": func(map[string]any) (int, any) {
			return 202, map[string]any{"id": "act_fixture", "state": "awaiting_approval"}
		},
		"PUT /v1/ai/rules": func(body map[string]any) (int, any) {
			return 200, map[string]any{"on": body["app_start"], "expires_at": "2027-01-05T00:00:00Z", "text": []any{"rule"}}
		},
	})
	if r := run(t, "", false, "ai", "show"); r.code != 0 || !strings.Contains(r.out, "ends in only") || !strings.Contains(r.out, "start apps without asking: off") {
		t.Fatalf("show: %+v", r)
	}
	if r := run(t, fixture+"\n", false, "ai", "test", "--key-stdin"); r.code != 0 || !strings.Contains(r.out, "Connected: claude-opus-5-5") {
		t.Fatalf("test: %+v", r)
	}
	if r := run(t, fixture+"\n", false, "ai", "set", "--key-stdin", "--chat", "on"); r.code != 0 || !strings.Contains(r.out, "Waiting for an owner") {
		t.Fatalf("set: %+v", r)
	}
	if r := run(t, "", false, "ai", "set", "--chat", "maybe"); r.code != ExitUsage {
		t.Fatalf("bad --chat: %+v", r)
	}
	if r := run(t, "", false, "ai", "rules", "--app-start", "on"); r.code != 0 || !strings.Contains(r.out, "on until 2027-01-05") {
		t.Fatalf("rules: %+v", r)
	}
	tested, filed := g.sent("POST", "/v1/ai/test"), g.sent("POST", "/v1/ai/settings")
	if len(tested) != 1 || len(filed) != 1 || filed[0].idem == "" {
		t.Fatalf("requests: %+v %+v", tested, filed)
	}
	body := filed[0].body
	if body["key"] != "set" || body["chat_enabled"] != true || body["expected_version"] != float64(3) || body["model"] != "claude-opus-5-5" {
		t.Fatalf("settings body: %+v", body)
	}
	for _, sent := range []map[string]any{tested[0].body, body} {
		raw, _ := json.Marshal(sent)
		if strings.Contains(string(raw), fixture) {
			t.Fatal("the key left the CLI unsealed")
		}
		form := openSealed(t, box, obj(sent["sealed"]), "onemind/app-secrets/@ai/anthropic")
		if str(obj(obj(form["values"])["provider"])["api_key"]) != fixture {
			t.Fatalf("sealed form: %+v", form)
		}
	}
	if rules := g.sent("PUT", "/v1/ai/rules"); len(rules) != 1 || rules[0].body["app_start"] != true || rules[0].idem == "" {
		t.Fatalf("rules request: %+v", rules)
	}
	g.neverApproved(t)
}
