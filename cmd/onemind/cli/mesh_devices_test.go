// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

// fakeDeviceHub serves /v1/mesh/devices* like the gateway (core mesh_devices.py): an approved key is
// collected once, by the person who asked, and a device is removed by an owner.
type fakeDeviceHub struct {
	adds      []map[string]any
	collected int
	removed   []string
	revoked   []string
	unkeyed   []string // writes that came without an Idempotency-Key header
}

const testMeshKey = "test-mesh-key-made-up-for-this-test"

func (h *fakeDeviceHub) serve(w http.ResponseWriter, r *http.Request) {
	who := map[string]string{"Bearer " + ownerTok: "owner", "Bearer " + agentTok: "hermes"}[r.Header.Get("Authorization")]
	switch {
	case who == "":
		jsonOut(w, 401, map[string]string{"error": "unauthenticated", "message": "unknown token"})
	case r.Method != http.MethodGet && r.Header.Get("Idempotency-Key") == "" && !h.noteUnkeyed(r):
	case who != "owner":
		jsonOut(w, 403, map[string]string{"error": "permission_denied", "message": "agent/agent may not request mesh.device.add"})
	case r.Method == http.MethodPost && r.URL.Path == "/v1/mesh/devices":
		var b map[string]any
		_ = json.NewDecoder(r.Body).Decode(&b)
		h.adds = append(h.adds, b)
		jsonOut(w, 202, map[string]any{"id": "act_1", "type": "mesh.device.add", "state": "awaiting_approval",
			"plan": map[string]any{"summary": `Add the device "Pixel" to the mesh for owner.`,
				"steps": []string{"Mint one key for owner: single use, valid 10 minutes."}}})
	case r.Method == http.MethodGet && r.URL.Path == "/v1/mesh/devices":
		jsonOut(w, 200, map[string]any{"mesh": "on", "control": "up",
			"devices":      []map[string]any{{"id": "7", "label": "owner-phone", "person_id": "owner", "online": true, "mine": true}},
			"pending_keys": []map[string]any{{"action_id": "act_1", "label": "Pixel", "expires_at": "2026-12-02T10:10:00Z"}}})
	case r.Method == http.MethodPost && r.URL.Path == "/v1/mesh/devices/key":
		h.collected++
		if h.collected > 1 {
			jsonOut(w, 404, map[string]string{"error": "not_found", "message": "No key is waiting for this request.", "reason": "mesh_key_gone"})
			return
		}
		jsonOut(w, 200, map[string]any{"action_id": "act_1", "label": "Pixel", "user": "person-owner",
			"control_url": "https://control.onemind.internal:8444", "auth_key": testMeshKey, "expires_at": "2026-12-02T10:10:00Z"})
	case r.Method == http.MethodDelete && strings.HasPrefix(r.URL.Path, "/v1/mesh/devices/key/"):
		h.revoked = append(h.revoked, strings.TrimPrefix(r.URL.Path, "/v1/mesh/devices/key/"))
		w.WriteHeader(204)
	case r.Method == http.MethodDelete && strings.HasPrefix(r.URL.Path, "/v1/mesh/devices/"):
		h.removed = append(h.removed, strings.TrimPrefix(r.URL.Path, "/v1/mesh/devices/"))
		w.WriteHeader(204)
	default:
		jsonOut(w, 404, map[string]string{"error": "not_found", "message": "no such resource"})
	}
}

// noteUnkeyed records a write sent without an Idempotency-Key and lets it through (false), so the test can
// list every such write at the end.
func (h *fakeDeviceHub) noteUnkeyed(r *http.Request) bool {
	h.unkeyed = append(h.unkeyed, r.Method+" "+r.URL.Path)
	return false
}

func TestMeshDeviceAddListKeyRemove(t *testing.T) {
	isolate(t)
	h := &fakeDeviceHub{}
	srv := httptest.NewServer(http.HandlerFunc(h.serve))
	defer srv.Close()
	t.Setenv("ONEMIND_HUB", srv.URL)
	t.Setenv("ONEMIND_TOKEN", ownerTok)

	if r := run(t, "", false, "mesh", "device", "add"); r.code != ExitUsage {
		t.Fatalf("add without a label: %+v", r)
	}
	r := run(t, "", false, "mesh", "device", "add", "--label", "Pixel")
	if r.code != 0 || !strings.Contains(r.out, "act_1: awaiting_approval") || !strings.Contains(r.out, "onemind mesh device key act_1") {
		t.Fatalf("add: %+v", r)
	}
	if b := h.adds[0]; b["label"] != "Pixel" || b["method"] != nil || b["person_id"] != nil || b["idempotency_key"] != nil {
		t.Fatalf("add body %v", b)
	}
	r = run(t, "", false, "mesh", "device", "add", "--label", "iPhone", "--auth-id", "pending-iphone", "--for", "adult")
	if b := h.adds[1]; r.code != 0 || b["method"] != "register" || b["auth_id"] != "pending-iphone" || b["person_id"] != "adult" {
		t.Fatalf("register: %+v %v", r, b)
	}

	r = run(t, "", false, "mesh", "device", "list")
	if r.code != 0 || !strings.Contains(r.out, "owner-phone") || !strings.Contains(r.out, "key waiting for you: Pixel") {
		t.Fatalf("list: %+v", r)
	}

	// --key-file: the key lands in a new 0600 file and is not printed
	path := filepath.Join(t.TempDir(), "mesh.key")
	r = run(t, "", false, "mesh", "device", "key", "act_1", "--key-file", path)
	if r.code != 0 || strings.Contains(r.out, testMeshKey) || !strings.Contains(r.out, "--auth-key file:"+path) {
		t.Fatalf("key to file: %+v", r)
	}
	st, err := os.Stat(path)
	got, _ := os.ReadFile(path)
	if err != nil || st.Mode().Perm() != 0o600 || string(got) != testMeshKey {
		t.Fatalf("key file %v %v %q", err, st, got)
	}
	// once only: the second collection fails and the file that would have held it is not left behind
	second := filepath.Join(t.TempDir(), "again.key")
	if r := run(t, "", false, "mesh", "device", "key", "act_1", "--key-file", second); r.code == 0 {
		t.Fatalf("second collection: %+v", r)
	}
	if _, err := os.Stat(second); !os.IsNotExist(err) {
		t.Fatalf("empty key file left behind: %v", err)
	}
	if r := run(t, "", false, "mesh", "device", "key", "act_2", "--key-file", path); r.code != ExitUsage {
		t.Fatalf("existing key file must not be overwritten: %+v", r)
	}

	if r := run(t, "", false, "mesh", "device", "revoke", "act_1"); r.code != 0 || len(h.revoked) != 1 || h.revoked[0] != "act_1" {
		t.Fatalf("revoke: %+v %v", r, h.revoked)
	}
	if r := run(t, "", false, "mesh", "device", "remove", "7"); r.code != 0 || len(h.removed) != 1 || h.removed[0] != "7" {
		t.Fatalf("remove: %+v %v", r, h.removed)
	}
	if len(h.unkeyed) != 0 {
		t.Fatalf("writes without an Idempotency-Key: %v", h.unkeyed)
	}
	// an agent is refused by the hub, and the CLI says so
	t.Setenv("ONEMIND_TOKEN", agentTok)
	if r := run(t, "", false, "mesh", "device", "add", "--label", "Pixel"); r.code == 0 || !strings.Contains(r.errOut, "may not") {
		t.Fatalf("agent add: %+v", r)
	}
}

func TestMeshDeviceKeyPrintsTheKeyOnce(t *testing.T) {
	isolate(t)
	h := &fakeDeviceHub{}
	srv := httptest.NewServer(http.HandlerFunc(h.serve))
	defer srv.Close()
	t.Setenv("ONEMIND_HUB", srv.URL)
	t.Setenv("ONEMIND_TOKEN", ownerTok)
	r := run(t, "", false, "mesh", "device", "key", "act_1")
	if r.code != 0 || !strings.Contains(r.out, testMeshKey) || !strings.Contains(r.out, "shown only this once") ||
		!strings.Contains(r.out, "https://control.onemind.internal:8444") {
		t.Fatalf("key: %+v", r)
	}
}
