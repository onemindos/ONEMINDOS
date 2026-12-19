// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
)

// fakeReachHub serves /v1/mesh/reach like the gateway's Remote access owner API (core reach.py).
type fakeReachHub struct {
	posts   []map[string]any
	tests   int
	unkeyed []string
}

const testPairing = "onemind-relay:v2?host=relay.example.net&port=51821&key=x&url=https%3A%2F%2Frelay.example.net"

func (h *fakeReachHub) serve(w http.ResponseWriter, r *http.Request) {
	who := map[string]string{"Bearer " + ownerTok: "owner", "Bearer " + agentTok: "hermes"}[r.Header.Get("Authorization")]
	if r.Method != http.MethodGet && r.Header.Get("Idempotency-Key") == "" {
		h.unkeyed = append(h.unkeyed, r.Method+" "+r.URL.Path)
	}
	switch {
	case who == "":
		jsonOut(w, 401, map[string]string{"error": "unauthenticated", "message": "unknown token"})
	case who != "owner" && r.Method != http.MethodGet:
		jsonOut(w, 403, map[string]string{"error": "permission_denied", "message": "agent/hermes may not change how this box is reached"})
	case r.Method == http.MethodGet && r.URL.Path == "/v1/mesh/reach":
		jsonOut(w, 200, map[string]any{"mode": "relay", "away": map[string]any{"relay": "https://relay.example.net", "domain": nil},
			"status": map[string]any{"state": "on", "detail": "The link to your relay is up.", "last_handshake": "2026-12-14T05:00:00Z", "last_check_passed": nil}})
	case r.Method == http.MethodPost && r.URL.Path == "/v1/mesh/reach/test":
		h.tests++
		jsonOut(w, 200, map[string]any{"result": "blocked", "detail": "At least one piece is missing; see each check.",
			"checks": []map[string]any{{"id": "firewall", "state": "fail", "text": "closed"}}, "proof": "a phone on mobile data"})
	case r.Method == http.MethodPost && r.URL.Path == "/v1/mesh/reach":
		var b map[string]any
		_ = json.NewDecoder(r.Body).Decode(&b)
		h.posts = append(h.posts, b)
		if b["mode"] == "off" {
			jsonOut(w, 200, map[string]any{"mode": "off", "status": map[string]any{"state": "off", "detail": "Remote access is off."},
				"closed": map[string]any{"router": map[string]any{"state": "removed", "detail": "gone"}}})
			return
		}
		jsonOut(w, 202, map[string]any{"id": "act_9", "type": "mesh.reach.set", "state": "awaiting_approval",
			"plan": map[string]any{"summary": "Reach this box from anywhere.", "steps": []string{"step one"}}})
	default:
		jsonOut(w, 404, map[string]string{"error": "not_found", "message": "no such resource"})
	}
}

func TestRemoteAccessCLIUsesTheOwnerAPI(t *testing.T) {
	isolate(t)
	h := &fakeReachHub{}
	srv := httptest.NewServer(http.HandlerFunc(h.serve))
	defer srv.Close()
	t.Setenv("ONEMIND_HUB", srv.URL)
	t.Setenv("ONEMIND_TOKEN", ownerTok)

	r := run(t, "", false, "mesh", "remote-access")
	if r.code != 0 || !strings.Contains(r.out, "Remote access: on, through your own relay") ||
		!strings.Contains(r.out, "last handshake with your relay: 2026-12-14T05:00:00Z") {
		t.Fatalf("show: %+v", r)
	}
	r = run(t, "", false, "mesh", "remote-access", "--router-port")
	if r.code != 0 || !strings.Contains(r.out, "act_9: awaiting_approval") || !strings.Contains(r.out, "passkey") {
		t.Fatalf("router port: %+v", r)
	}
	r = run(t, testPairing+"\n", false, "mesh", "remote-access", "--relay", "-")
	if r.code != 0 || h.posts[1]["mode"] != "relay" || h.posts[1]["relay_pairing"] != testPairing {
		t.Fatalf("relay from stdin: %+v %v", r, h.posts)
	}
	r = run(t, "", false, "mesh", "remote-access", "--off")
	if r.code != 0 || h.posts[2]["mode"] != "off" || !strings.Contains(r.out, "closed router: removed") {
		t.Fatalf("off: %+v", r)
	}
	if r = run(t, "", false, "mesh", "remote-access", "--test"); r.code != 0 || h.tests != 1 || !strings.Contains(r.out, "live test: blocked") {
		t.Fatalf("test: %+v", r)
	}
	if r = run(t, "", false, "mesh", "remote-access", "--off", "--router-port"); r.code != ExitUsage {
		t.Fatalf("two methods at once: %+v", r)
	}
	if len(h.unkeyed) != 0 {
		t.Fatalf("writes without an Idempotency-Key: %v", h.unkeyed)
	}
	t.Setenv("ONEMIND_TOKEN", agentTok)
	if r = run(t, "", false, "mesh", "remote-access", "--router-port"); r.code == 0 {
		t.Fatalf("an agent's token must be refused by the API: %+v", r)
	}
}
