// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"crypto/ecdsa"
	"crypto/sha256"
	"crypto/x509"
	"encoding/base64"
	"encoding/hex"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"testing"
)

const contactTok = "omc_contact-token-0123456789"

// A stand-in for the 25d/25e/25f contact routes. It checks the proofs the way the gateway does (ECDSA P-256 over the
// domain-separated text) and answers only the contact token.
func contactGW(t *testing.T, role string) (*httptest.Server, *[]string) {
	var mu sync.Mutex
	var pub *ecdsa.PublicKey
	seen := []string{}
	verify := func(sig, msg string) bool {
		raw, err := b64url.DecodeString(sig)
		sum := sha256.Sum256([]byte(msg))
		return err == nil && pub != nil && ecdsa.VerifyASN1(pub, sum[:], raw)
	}
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		mu.Lock()
		defer mu.Unlock()
		var b map[string]any
		_ = json.NewDecoder(r.Body).Decode(&b)
		seen = append(seen, r.Method+" "+r.URL.Path+" auth="+r.Header.Get("Authorization"))
		base := "/v1/" + role
		if r.URL.Path == base+"/invites/inv_1/accept" {
			der, _ := b64url.DecodeString(str(b["public_key"]))
			k, err := x509.ParsePKIXPublicKey(der)
			pub, _ = k.(*ecdsa.PublicKey)
			fp := sha256.Sum256(der)
			nonce := sha256.Sum256([]byte("recovery-invite\nn0nce"))
			if err != nil || r.Header.Get("Authorization") != "" || b["key_kind"] != "software" ||
				!verify(str(b["proof"]), "onemind-recovery-accept-v1\ninv_1\n"+hex.EncodeToString(nonce[:])+"\nsha256:"+hex.EncodeToString(fp[:])) {
				jsonOut(w, 422, map[string]string{"error": "conflict", "message": "proof_invalid"})
				return
			}
			one := map[string]any{"contact_token": contactTok, "contact_secret": "s"}
			if role == "legacy" {
				one["access_key"] = "legacy-key-1"
			}
			jsonOut(w, 201, map[string]any{"contact_id": "rc_1", "owner_display_name": "Ana", "usable_at": "2026-12-02T00:00:00Z", "one_time": one})
			return
		}
		if r.Header.Get("Authorization") != "Bearer "+contactTok {
			jsonOut(w, 401, map[string]string{"error": "unauthenticated", "message": "contact token"})
			return
		}
		switch {
		case r.URL.Path == base+"/contact/notices":
			jsonOut(w, 200, []any{map[string]any{"id": "n1", "at": "2026-12-01T00:00:00Z", "event": "recovery.started"}})
		case r.URL.Path == base+"/contact/resign":
			jsonOut(w, 200, map[string]any{"contact_id": "rc_1", "state": "resigned"})
		case r.URL.Path == base+"/contact":
			jsonOut(w, 200, map[string]any{"contact_id": "rc_1", "state": "active", "owner_display_name": "Ana", "usable_at": "2026-12-02T00:00:00Z"})
		case r.URL.Path == "/v1/recovery/requests" && r.Method == http.MethodGet:
			jsonOut(w, 200, []any{map[string]any{"id": "rr_1", "state": "awaiting_contact", "owner_display_name": "Ana",
				"choices": []string{"17", "42", "88"}, "challenge": "chal"}})
		case r.URL.Path == "/v1/recovery/requests/rr_1/vouch":
			if !verify(str(b["signature"]), "onemind-recovery-vouch-v1\nrr_1\n42\nchal") || b["picked"] != "42" {
				jsonOut(w, 422, map[string]string{"error": "conflict", "message": "signature"})
				return
			}
			jsonOut(w, 200, map[string]any{"id": "rr_1", "state": "waiting", "not_before": "2026-12-03T00:00:00Z"})
		case r.URL.Path == "/v1/recovery/requests/rr_1/cancel":
			jsonOut(w, 200, map[string]any{"id": "rr_1", "state": "cancelled"})
		case r.URL.Path == "/v1/legacy/claims" && r.Method == http.MethodPost:
			cert, _ := base64.StdEncoding.DecodeString(str(b["certificate"]))
			if b["access_key"] != "legacy-key-1" || b["certificate_type"] != "application/pdf" || string(cert) != "%PDF-1.4 certificate" {
				jsonOut(w, 422, map[string]string{"error": "conflict", "message": "claim"})
				return
			}
			jsonOut(w, 201, map[string]any{"id": "lcl_1", "state": "waiting", "ends_at": "2027-01-01T00:00:00Z"})
		case r.URL.Path == "/v1/legacy/claims":
			jsonOut(w, 200, []any{map[string]any{"id": "lcl_1", "state": "granted", "ends_at": "2027-01-01T00:00:00Z", "access_until": "2028-01-01T00:00:00Z"}})
		case r.URL.Path == "/v1/legacy/claims/lcl_2/confirm":
			jsonOut(w, 200, map[string]any{"id": "lcl_2", "state": "granted"})
		case r.URL.Path == "/v1/legacy/export":
			jsonOut(w, 200, map[string]any{"claim_id": "lcl_1", "files": []any{map[string]any{"path": "a.txt", "size": 3}}, "total_bytes": 3, "access_until": "2028-01-01T00:00:00Z"})
		case r.URL.Path == "/v1/legacy/export/download":
			w.Header().Set("Content-Type", "application/x-tar")
			_, _ = w.Write([]byte("TARBYTES"))
		default:
			jsonOut(w, 404, map[string]string{"error": "not_found", "message": r.URL.Path})
		}
	}))
	t.Cleanup(srv.Close)
	isolate(t)
	t.Setenv("ONEMIND_HUB", srv.URL)
	t.Setenv("ONEMIND_TOKEN", ownerTok) // a signed-in owner's token must never reach the contact routes
	return srv, &seen
}

func inviteText(role string) string {
	body, _ := json.Marshal(map[string]any{"invite_id": "inv_1", "nonce": "n0nce", "role": role, "typ": "onemind-recovery-invite-v1"})
	return "omri1." + b64url.EncodeToString(body) + ".sig"
}

func TestRecoveryContactSide(t *testing.T) {
	_, seen := contactGW(t, "recovery")
	if r := run(t, "", false, "recovery", "contact", "status"); r.code != ExitNotFound || !strings.Contains(r.errOut, "accept an invite first") {
		t.Fatalf("before accept %+v", r)
	}
	if r := run(t, "", false, "recovery", "contact", "accept", inviteText("legacy")); r.code != ExitUsage || !strings.Contains(r.errOut, "legacy contact") {
		t.Fatalf("wrong role %+v", r)
	}
	r := run(t, "", false, "recovery", "contact", "accept", inviteText("recovery"), "--label", "laptop")
	if r.code != 0 || !strings.Contains(r.out, "recovery contact for Ana") || strings.Contains(r.out, contactTok) {
		t.Fatalf("accept %+v", r)
	}
	if r := run(t, "", false, "recovery", "contact", "accept", inviteText("recovery")); r.code != ExitUsage || !strings.Contains(r.errOut, "already") {
		t.Fatalf("second accept %+v", r)
	}
	if r := run(t, "", false, "recovery", "contact", "status"); r.code != 0 || !strings.Contains(r.out, "active") {
		t.Fatalf("status %+v", r)
	}
	if r := run(t, "", false, "recovery", "contact", "requests"); r.code != 0 || !strings.Contains(r.out, "rr_1") || !strings.Contains(r.out, "42") {
		t.Fatalf("requests %+v", r)
	}
	if r := run(t, "", false, "recovery", "contact", "vouch", "rr_1", "4"); r.code != ExitUsage {
		t.Fatalf("one digit must be refused %+v", r)
	}
	if r := run(t, "", false, "recovery", "contact", "vouch", "rr_1", "42"); r.code != 0 || !strings.Contains(r.out, "waiting") {
		t.Fatalf("vouch %+v", r)
	}
	if r := run(t, "", false, "recovery", "contact", "cancel", "rr_1"); r.code != 0 || !strings.Contains(r.out, "cancelled") {
		t.Fatalf("cancel %+v", r)
	}
	if r := run(t, "", false, "--json", "recovery", "contact", "notices"); r.code != 0 || !strings.Contains(r.out, "recovery.started") {
		t.Fatalf("notices %+v", r)
	}
	if r := run(t, "", false, "recovery", "contact", "resign"); r.code != 0 || !strings.Contains(r.out, "resigned") {
		t.Fatalf("resign %+v", r)
	}
	if r := run(t, "", false, "recovery", "contact", "status"); r.code != ExitNotFound {
		t.Fatalf("resigned contact keeps no credential %+v", r)
	}
	for _, line := range *seen {
		if strings.Contains(line, ownerTok) {
			t.Fatalf("the owner token reached a contact route: %s", line)
		}
	}
}

func TestLegacyContactSide(t *testing.T) {
	_, _ = contactGW(t, "legacy")
	r := run(t, "", false, "legacy", "contact", "accept", inviteText("legacy"))
	if r.code != 0 || !strings.Contains(r.out, "legacy-key-1") || !strings.Contains(r.out, "shown once") {
		t.Fatalf("accept %+v", r)
	}
	cfg := os.Getenv("XDG_CONFIG_HOME")
	if st, err := os.Stat(filepath.Join(cfg, "onemind", "contact", "legacy.json")); err != nil || st.Mode().Perm() != 0o600 {
		t.Fatalf("credential file %v %v", st, err)
	}
	if raw, _ := os.ReadFile(filepath.Join(cfg, "onemind", "contact", "legacy.json")); strings.Contains(string(raw), "legacy-key-1") {
		t.Fatalf("the legacy access key must not be saved: %s", raw)
	}
	cert := filepath.Join(t.TempDir(), "certificate.pdf")
	if err := os.WriteFile(cert, []byte("%PDF-1.4 certificate"), 0o600); err != nil {
		t.Fatal(err)
	}
	if r := run(t, "", false, "legacy", "contact", "claim"); r.code != ExitUsage {
		t.Fatalf("claim needs a certificate %+v", r)
	}
	if r := run(t, "", false, "legacy", "contact", "claim", "--certificate", cert); r.code != ExitUsage || !strings.Contains(r.errOut, "--access-key") {
		t.Fatalf("claim must ask for the access key, it is not saved: %+v", r)
	}
	if r := run(t, "", false, "legacy", "contact", "claim", "--certificate", cert, "--access-key", "legacy-key-1"); r.code != 0 || !strings.Contains(r.out, "lcl_1") {
		t.Fatalf("claim %+v", r)
	}
	if r := run(t, "", false, "legacy", "contact", "claims"); r.code != 0 || !strings.Contains(r.out, "granted") {
		t.Fatalf("claims %+v", r)
	}
	if r := run(t, "", false, "legacy", "contact", "confirm", "lcl_2"); r.code != 0 || !strings.Contains(r.out, "granted") {
		t.Fatalf("confirm %+v", r)
	}
	if r := run(t, "", false, "legacy", "contact", "export"); r.code != 0 || !strings.Contains(r.out, "1 files") {
		t.Fatalf("manifest %+v", r)
	}
	out := filepath.Join(t.TempDir(), "export.tar")
	if r := run(t, "", false, "legacy", "contact", "export", "--out", out); r.code != 0 || !strings.Contains(r.out, "Saved 8 bytes") {
		t.Fatalf("download %+v", r)
	}
	if got, _ := os.ReadFile(out); string(got) != "TARBYTES" {
		t.Fatalf("export file %q", got)
	}
	if r := run(t, "", false, "legacy", "contact", "export", "--out", out); r.code == 0 {
		t.Fatal("an existing file must not be overwritten")
	}
	if r := run(t, "", false, "legacy", "contact", "notices"); r.code != 0 || !strings.Contains(r.out, "recovery.started") {
		t.Fatalf("notices %+v", r)
	}
	if r := run(t, "", false, "legacy", "contact", "resign"); r.code != 0 || !strings.Contains(r.out, "resigned") {
		t.Fatalf("resign %+v", r)
	}
}
