// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"encoding/json"
	"io"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync"
	"testing"
)

// oneRecGW is a recorded gateway: canned answers and a log of requests. (fleet_windows_test.go has a similar one,
// but its _windows file name makes Go build it on Windows only.)
type oneRecGW struct {
	mu  sync.Mutex
	log []rec
}

func newOneRecGW(t *testing.T, serve func(w http.ResponseWriter, r *http.Request, body map[string]any)) *oneRecGW {
	g := &oneRecGW{}
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		g.mu.Lock()
		defer g.mu.Unlock()
		var body map[string]any
		if raw, _ := io.ReadAll(r.Body); len(raw) > 0 {
			_ = json.Unmarshal(raw, &body)
		}
		g.log = append(g.log, rec{r.Method, r.URL.Path, r.URL.RawQuery, body, r.Header.Get("Idempotency-Key")})
		serve(w, r, body)
	}))
	t.Cleanup(srv.Close)
	t.Setenv("ONEMIND_HUB", srv.URL)
	return g
}

func (g *oneRecGW) requests(method, path string) []rec {
	g.mu.Lock()
	defer g.mu.Unlock()
	var out []rec
	for _, r := range g.log {
		if r.method == method && r.path == path {
			out = append(out, r)
		}
	}
	return out
}

// fleetMcpGW answers like core/onemind_core/routers/fleet.py and routers/mcp.py (OneFleet and OneMCP).
func fleetMcpGW(t *testing.T) *oneRecGW {
	isolate(t)
	t.Setenv("ONEMIND_TOKEN", ownerTok)
	return newOneRecGW(t, func(w http.ResponseWriter, r *http.Request, body map[string]any) {
		switch p := r.URL.Path; {
		case p == "/v1/instance":
			jsonOut(w, 200, map[string]any{"name": "box", "version": "0.1.0", "hub_node_id": "hub"})
		case p == "/v1/fleet":
			jsonOut(w, 200, map[string]any{
				"members": []any{
					map[string]any{"id": "node:w1", "kind": "node", "name": "box-w1", "health": "online",
						"os":      map[string]any{"version": "1.2.0", "available_version": "1.3.0"},
						"rollout": map[string]any{"id": "rol_a", "state": "offered"},
						"actions": []any{map[string]any{"id": "os.update.install", "label": "Update to 1.3.0", "kind": "request",
							"type": "os.update.install", "params": map[string]any{"node_id": "w1", "version": "1.3.0"}}}},
					map[string]any{"id": "vm:web", "kind": "vm", "name": "web", "health": "online",
						"actions": []any{map[string]any{"id": "machine.delete", "label": "Delete", "kind": "request", "type": "machine.delete",
							"params": map[string]any{"name": "web", "confirm": ""}, "confirm": "confirm"}}},
					map[string]any{"id": "device:d1", "kind": "integration_device", "name": "Rover", "health": "offline",
						"location": map[string]any{"latitude": 40.7128, "longitude": -74.006, "source": "device"},
						"actions":  []any{map[string]any{"id": "device.remove", "label": "Remove this device", "kind": "direct", "method": "DELETE", "path": "/v1/integration-devices/d1"}}},
				},
				"sources": []any{map[string]any{"name": "mesh", "state": "off"}},
			})
		case p == "/v1/actions":
			jsonOut(w, 201, map[string]any{"id": "act_9", "type": body["type"], "params": body["params"], "state": "awaiting_approval"})
		case p == "/v1/integration-devices/d1" && r.Method == http.MethodDelete:
			w.WriteHeader(204)
		case p == "/v1/mcp/overview":
			jsonOut(w, 200, map[string]any{
				"tools": []any{map[string]any{"name": "list_nodes", "source": "core", "effect": "read", "scope": "nodes:read", "enabled": true, "available": true},
					map[string]any{"name": "get_node", "source": "core", "effect": "read", "scope": "nodes:read", "enabled": false, "available": true}},
				"agents":      []any{map[string]any{"id": "hermes", "source": "file", "tools": []any{"list_nodes"}}},
				"kill_switch": true,
			})
		case p == "/v1/mcp/calls":
			jsonOut(w, 200, []any{map[string]any{"seq": 9, "ts": "2026-12-06T10:00:00Z", "event": "mcp.call", "agent": "hermes", "tool": "list_nodes", "outcome": "ok"}})
		case p == "/v1/mcp/tools/list_nodes/disable":
			jsonOut(w, 200, map[string]any{"tool": "list_nodes", "enabled": false})
		case p == "/v1/mcp/tools/get_node/enable":
			jsonOut(w, 202, map[string]any{"id": "act_on", "type": "mcp.tool.enable", "state": "awaiting_approval"})
		default:
			jsonOut(w, 404, map[string]string{"error": "not_found", "message": p})
		}
	})
}

func TestFleetListShowAndDo(t *testing.T) {
	g := fleetMcpGW(t)
	r := run(t, "", false, "fleet", "list")
	if r.code != 0 || !strings.Contains(r.out, "box-w1") || !strings.Contains(r.out, "1.3.0 on offer") || !strings.Contains(r.out, "40.7128,-74.0060") ||
		!strings.Contains(r.out, "offered") || !strings.Contains(r.out, "Not listed: mesh off") {
		t.Fatalf("list %+v", r)
	}
	if r := run(t, "", false, "fleet", "list", "--kind", "vm"); r.code != 0 || strings.Contains(r.out, "box-w1") || !strings.Contains(r.out, "web") {
		t.Fatalf("list --kind %+v", r)
	}
	if r := run(t, "", false, "fleet", "show", "node:w1"); r.code != 0 || !strings.Contains(r.out, "os.update.install") {
		t.Fatalf("show %+v", r)
	}
	if r := run(t, "", false, "fleet", "show", "node:nope"); r.code != ExitNotFound {
		t.Fatalf("show missing %+v", r)
	}
	// A request is only filed: the CLI never approves.
	if r := run(t, "", false, "fleet", "do", "node:w1", "os.update.install"); r.code != 0 || !strings.Contains(r.out, "act_9") {
		t.Fatalf("do request %+v", r)
	}
	filed := g.requests(http.MethodPost, "/v1/actions")
	if len(filed) != 1 || filed[0].body["type"] != "os.update.install" || obj(filed[0].body["params"])["node_id"] != "w1" {
		t.Fatalf("filed %+v", filed)
	}
	// Erasing needs the typed name, sent as the gateway's confirm field.
	if r := run(t, "", false, "fleet", "do", "vm:web", "machine.delete"); r.code != ExitUsage {
		t.Fatalf("delete without confirm %+v", r)
	}
	if r := run(t, "", false, "fleet", "do", "vm:web", "machine.delete", "--confirm", "web"); r.code != 0 {
		t.Fatalf("delete %+v", r)
	}
	if got := obj(g.requests(http.MethodPost, "/v1/actions")[1].body["params"]); got["confirm"] != "web" || got["name"] != "web" {
		t.Fatalf("delete params %+v", got)
	}
	// A direct action makes the device's own call.
	if r := run(t, "", false, "fleet", "do", "device:d1", "device.remove"); r.code != 0 || !strings.Contains(r.out, "done") {
		t.Fatalf("direct %+v", r)
	}
	if len(g.requests(http.MethodDelete, "/v1/integration-devices/d1")) != 1 {
		t.Fatal("the direct action did not reach the device route")
	}
	if r := run(t, "", false, "fleet", "do", "device:d1", "approve"); r.code != ExitNotFound {
		t.Fatalf("unknown action %+v", r)
	}
	for _, rq := range g.log {
		if strings.Contains(rq.path, "approve") {
			t.Fatalf("the CLI must never approve: %+v", rq)
		}
	}
}

func TestMcpOwnerCommands(t *testing.T) {
	g := fleetMcpGW(t)
	if r := run(t, "", false, "mcp", "tools"); r.code != 0 || !strings.Contains(r.out, "list_nodes") || !strings.Contains(r.out, "off") {
		t.Fatalf("tools %+v", r)
	}
	if r := run(t, "", false, "mcp", "agents"); r.code != 0 || !strings.Contains(r.out, "hermes") || !strings.Contains(r.out, "stop switch is ON") {
		t.Fatalf("agents %+v", r)
	}
	if r := run(t, "", false, "mcp", "calls", "--agent", "hermes", "--limit", "5"); r.code != 0 || !strings.Contains(r.out, "list_nodes") {
		t.Fatalf("calls %+v", r)
	}
	if q := g.requests(http.MethodGet, "/v1/mcp/calls"); len(q) != 1 || !strings.Contains(q[0].query, "agent=hermes") || !strings.Contains(q[0].query, "limit=5") {
		t.Fatalf("calls query %+v", q)
	}
	if r := run(t, "", false, "mcp", "tool", "off", "list_nodes"); r.code != 0 || !strings.Contains(r.out, "off for every agent") {
		t.Fatalf("off %+v", r)
	}
	r := run(t, "", false, "mcp", "tool", "on", "get_node")
	if r.code != 0 || !strings.Contains(r.out, "Waiting for an owner") {
		t.Fatalf("on %+v", r)
	}
	if on := g.requests(http.MethodPost, "/v1/mcp/tools/get_node/enable"); len(on) != 1 || on[0].idem == "" {
		t.Fatalf("enable needs an idempotency key %+v", on)
	}
}
