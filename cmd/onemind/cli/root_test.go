// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"bytes"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"reflect"
	"regexp"
	"strings"
	"sync"
	"testing"
	"time"

	"github.com/spf13/cobra"

	"github.com/onemindos/onemindos/internal/mesh"
	"github.com/onemindos/onemindos/internal/storage"
)

const ownerTok = "owner-token-0123456789abcdef"
const agentTok = "agent-token-0123456789abcdef"

// fakeGW is just enough of the gateway for the CLI: instance, nodes, apps, actions, audit, /mcp.
type fakeGW struct {
	mu      sync.Mutex
	actions map[string]map[string]any
	n       int
	srv     *httptest.Server
}

func newFakeGW(t *testing.T) *fakeGW {
	g := &fakeGW{actions: map[string]map[string]any{}}
	g.srv = httptest.NewServer(http.HandlerFunc(g.serve))
	t.Cleanup(g.srv.Close)
	return g
}

func jsonOut(w http.ResponseWriter, status int, v any) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(v)
}

func (g *fakeGW) serve(w http.ResponseWriter, r *http.Request) {
	g.mu.Lock()
	defer g.mu.Unlock()
	who := map[string]string{"Bearer " + ownerTok: "owner", "Bearer " + agentTok: "hermes"}[r.Header.Get("Authorization")]
	if who == "" {
		jsonOut(w, 401, map[string]string{"error": "unauthenticated", "message": "unknown token"})
		return
	}
	p := r.URL.Path
	switch {
	case p == "/mcp":
		if who != "hermes" {
			jsonOut(w, 403, map[string]string{"error": "permission_denied", "message": "agents only"})
			return
		}
		var m map[string]any
		_ = json.NewDecoder(r.Body).Decode(&m)
		if _, ok := m["id"]; !ok {
			w.WriteHeader(202)
			return
		}
		res := map[string]any{}
		if m["method"] == "initialize" {
			res = map[string]any{"protocolVersion": "2025-06-18", "serverInfo": map[string]any{"version": "0.1.0"}}
		} else if m["method"] == "tools/list" {
			res = map[string]any{"tools": []any{map[string]any{"name": "list_nodes"}, map[string]any{"name": "request_action"}}}
		}
		jsonOut(w, 200, map[string]any{"jsonrpc": "2.0", "id": m["id"], "result": res})
	case p == "/v1/instance":
		jsonOut(w, 200, map[string]any{"name": "Test \x1b[31mBox", "version": "0.1.0", "hub_node_id": "abc"})
	case p == "/v1/status":
		src := func(state, sum string, at any) map[string]any {
			return map[string]any{"state": state, "summary": sum, "observed_at": at, "count": 0}
		}
		jsonOut(w, 200, map[string]any{"state": "unknown", "observed_at": "2026-11-12T09:00:00Z",
			"alerts": src("ok", "no open alerts", "2026-11-12T09:00:00Z"), "approvals": src("ok", "none", "2026-11-12T09:00:00Z"),
			"apps": src("ok", "none", "2026-11-12T09:00:00Z"), "storage": src("unknown", "the storage service is not enabled", nil),
			"backups": src("attention", "backups are not set up", "2026-11-12T09:00:00Z"),
			"updates": src("ok", "up to date", "2026-11-12T09:00:00Z"), "mesh": src("ok", "off", "2026-11-12T09:00:00Z")})
	case p == "/v1/storage":
		jsonOut(w, 200, map[string]any{"node_id": "abc", "enabled": false, "available": false,
			"encryption": map[string]any{"state": "encrypted", "secure_boot": "off", "tpm_sealed": true, "protects": "removed-disk",
				"summary": "This protects a disk taken out of the box, not a stolen box.", "resealed_at": "2026-12-02T10:00:00Z"}})
	case p == "/v1/usage":
		jsonOut(w, 200, map[string]any{"at": "2026-11-20T10:00:00Z",
			"nodes": []any{map[string]any{"node_id": "abc", "hostname": "hub", "status": "stale", "stale": true, "last_seen": "2026-11-20T09:59:00Z",
				"age_s": 60, "cpu_pct": 12.5, "mem_used_mb": 2000, "mem_total_mb": 8000, "disk_used_gb": 40, "disk_total_gb": 100, "cpu_source": "heartbeat"}},
			"apps": map[string]any{"source": "kubernetes", "sampled_at": "2026-11-20T09:58:00Z", "stale": true,
				"items": []any{map[string]any{"app_id": "kuma", "cpu_millicores": 300, "mem_mib": 130, "disk_mib": nil}}}})
	case p == "/v1/nodes":
		jsonOut(w, 200, []any{map[string]any{"node_id": "abc", "hostname": "hub", "status": "online", "last_seen": "2026-11-12T09:00:00Z", "zeta": 1, "alpha": 2}})
	case p == "/v1/apps":
		jsonOut(w, 200, []any{
			map[string]any{"id": "ntfy", "name": "ntfy", "version": "2.14.0", "category": "tools", "installed": false, "status": "not_installed", "archs": []string{"amd64"}, "requires": map[string]any{}, "links": map[string]any{}, "license": "Apache-2.0", "scan": map[string]any{"result": "pass", "scanned_at": "2026-11-11T09:00:00Z"}},
			map[string]any{"id": "esphome", "name": "ESPHome", "version": "1.0", "category": "tools", "installed": false, "status": "not_installed", "archs": []string{"amd64"}, "requires": map[string]any{}, "links": map[string]any{}, "license": "MIT", "licence_class": "unknown"},
			map[string]any{"id": "memos", "name": "Memos", "version": "26.11.0", "category": "productivity", "installed": false, "status": "not_installed", "archs": []string{"amd64"}, "requires": map[string]any{}, "links": map[string]any{}, "license": "MIT", "licence_class": "L1"},
			map[string]any{"id": "kuma", "name": "Uptime Kuma", "version": "1.0", "category": "monitoring", "installed": true, "status": "installed", "archs": []string{"amd64"}, "requires": map[string]any{}, "links": map[string]any{}},
		})
	case p == "/v1/actions" && r.Method == http.MethodPost:
		var b map[string]any
		_ = json.NewDecoder(r.Body).Decode(&b)
		g.n++
		id := fmt.Sprintf("act-%d", g.n)
		a := map[string]any{"id": id, "type": b["type"], "params": b["params"], "state": "awaiting_approval",
			"requested_by":    map[string]any{"id": who, "kind": map[string]string{"owner": "person", "hermes": "agent"}[who]},
			"idempotency_key": b["idempotency_key"], "created_at": "2026-11-12T09:00:00Z", "updated_at": "t",
			"expires_at": b["expires_at"], "decided_by": nil, "decided_at": nil, "result": nil, "version": 1}
		g.actions[id] = a
		jsonOut(w, 201, a)
	case p == "/v1/actions":
		out := []any{}
		for _, a := range g.actions {
			out = append(out, a)
		}
		jsonOut(w, 200, out)
	case strings.HasPrefix(p, "/v1/actions/"):
		parts := strings.Split(strings.TrimPrefix(p, "/v1/actions/"), "/")
		a, ok := g.actions[parts[0]]
		if !ok {
			jsonOut(w, 404, map[string]string{"error": "not_found", "message": "no such action"})
			return
		}
		if len(parts) == 2 {
			if who != "owner" {
				jsonOut(w, 403, map[string]string{"error": "permission_denied", "message": "agent/agent may not approve action"})
				return
			}
			if parts[1] == "approve" {
				// #173: a licence that is not green needs accept_licence = the app id.
				var body map[string]any
				_ = json.NewDecoder(r.Body).Decode(&body)
				if params, _ := a["params"].(map[string]any); params["app_id"] == "esphome" && body["accept_licence"] != "esphome" {
					jsonOut(w, 409, map[string]any{"error": "stale_precondition", "reason": "licence_unconfirmed", "message": "app 'esphome' has licence class unknown, which is not green: send accept_licence with the app id"})
					return
				}
				// Alpha item 9: a preloaded app with an older shipped scan needs accept_scan = the app id.
				if params, _ := a["params"].(map[string]any); params["app_id"] == "memos" && body["accept_scan"] != "memos" {
					jsonOut(w, 409, map[string]any{"error": "stale_precondition", "reason": "scan_unconfirmed", "message": "app 'memos' installs offline with the scan the release shipped from 2026-11-21: send accept_scan with the app id"})
					return
				}
			}
			a["decided_by"] = map[string]any{"id": "owner", "kind": "person", "role": "owner"}
			a["state"] = map[string]string{"approve": "succeeded", "deny": "cancelled"}[parts[1]]
		}
		jsonOut(w, 200, a)
	case p == "/v1/audit/events":
		raw, _ := os.ReadFile(filepath.Join("..", "..", "..", "sdk", "testdata", "audit", "good.jsonl"))
		var out []json.RawMessage
		for _, l := range strings.Split(strings.TrimSpace(string(raw)), "\n") {
			out = append(out, json.RawMessage(l))
		}
		if r.URL.Query().Get("event") == "action.requested" {
			out = out[1:2]
		}
		jsonOut(w, 200, out)
	case p == "/v1/audit/verify":
		jsonOut(w, 200, map[string]any{"ok": true, "records": 3, "head": nil, "first_bad_seq": nil, "reason": "ok", "checked_at": "t", "last_checkpoint": nil})
	default:
		jsonOut(w, 404, map[string]string{"error": "not_found", "message": "no such resource"})
	}
}

type result struct {
	code        int
	out, errOut string
}

func run(t *testing.T, stdin string, tty bool, args ...string) result {
	t.Helper()
	var out, errb bytes.Buffer
	code := Run(args, Env{Stdout: &out, Stderr: &errb, Stdin: strings.NewReader(stdin), Interactive: func() bool { return tty }})
	return result{code, out.String(), errb.String()}
}

func isolate(t *testing.T) string {
	dir := t.TempDir()
	t.Setenv("XDG_CONFIG_HOME", dir)
	for _, k := range []string{"ONEMIND_HUB", "ONEMIND_TOKEN", "ONEMIND_CONTEXT", "ONEMIND_CONFIG"} {
		t.Setenv(k, "")
	}
	return dir
}

func TestUsageAndUnknownCommands(t *testing.T) {
	isolate(t)
	for _, args := range [][]string{nil, {"apps"}, {"apps", "nope"}, {"nodez"}, {"nodes", "--bogus"}, {"update"}} {
		r := run(t, "", false, args...)
		if r.code != ExitUsage || !strings.Contains(r.errOut, "Usage:") {
			t.Errorf("%v: exit %d stderr %q", args, r.code, r.errOut)
		}
	}
	if r := run(t, "", false, "version", "extra"); r.code != 0 || !strings.HasPrefix(r.out, "onemind ") {
		t.Fatalf("version %+v", r)
	}
	if r := run(t, "", false, "nodes"); r.code != ExitUsage || !strings.Contains(r.errOut, "onemind login") {
		t.Fatalf("no hub: %+v", r)
	}
}

func TestEveryCommandHasHelpAndJSONFlag(t *testing.T) {
	root, _ := NewRoot(Env{Stdout: io.Discard, Stderr: io.Discard})
	var walk func(c *cobra.Command)
	walk = func(c *cobra.Command) {
		if c.Short == "" && c.Name() != "onemind" {
			t.Errorf("%s has no help text", c.CommandPath())
		}
		if c.Flags().Lookup("json") == nil && c.InheritedFlags().Lookup("json") == nil && c.Name() != "onemind" {
			t.Errorf("%s has no --json", c.CommandPath())
		}
		for _, s := range c.Commands() {
			walk(s)
		}
	}
	walk(root)
}

func TestLoginContextsAndConfigModes(t *testing.T) {
	dir := isolate(t)
	g := newFakeGW(t)
	r := run(t, ownerTok+"\n", false, "login", "--hub", g.srv.URL, "--token-stdin", "--name", "home", "--principal", "owner")
	if r.code != 0 || !strings.Contains(r.out, "Saved:") || strings.Contains(r.out, "\x1b") {
		t.Fatalf("login %+v", r)
	}
	for _, f := range []string{"config.yaml", "credentials.yaml"} {
		st, err := os.Stat(filepath.Join(dir, "onemind", f))
		if err != nil || st.Mode().Perm() != 0o600 {
			t.Fatalf("%s: %v %v", f, err, st)
		}
	}
	cfg, _ := os.ReadFile(filepath.Join(dir, "onemind", "config.yaml"))
	if strings.Contains(string(cfg), ownerTok) {
		t.Fatal("config holds the token")
	}
	if r := run(t, "", false, "nodes", "--json"); r.code != 0 || !strings.Contains(r.out, `"alpha": 2`) {
		t.Fatalf("nodes via context %+v", r)
	}
	if r := run(t, "", false, "context", "list"); !strings.Contains(r.out, "*        home") {
		t.Fatalf("context list %q", r.out)
	}
	if r := run(t, "", false, "context", "rename", "home", "box"); r.code != 0 {
		t.Fatal(r)
	}
	if r := run(t, "", false, "--context", "home", "nodes"); r.code != ExitNotFound {
		t.Fatalf("old name: %+v", r)
	}
	if r := run(t, "", false, "status", "--json"); r.code != 0 || !strings.Contains(r.out, `"onemind.cli.status/v1"`) ||
		!strings.Contains(r.out, `"protects": "removed-disk"`) {
		t.Fatalf("status %+v", r)
	}
	if r := run(t, "", false, "status"); r.code != 0 || !strings.Contains(r.out, "unknown: the storage service is not enabled (not read)") ||
		!strings.Contains(r.out, "Needs attention") ||
		!strings.Contains(r.out, "not a stolen box. (TPM re-sealed 2026-12-02T10:00:00Z)") {
		t.Fatalf("status text %+v", r)
	}
	if r := run(t, "", false, "logout"); r.code != 0 {
		t.Fatal(r)
	}
	if r := run(t, "", false, "nodes"); r.code != ExitUnauthenticated {
		t.Fatalf("after logout: %+v", r)
	}
	if r := run(t, "", false, "login", "--hub", g.srv.URL); r.code != ExitUsage || !strings.Contains(r.errOut, "--token-stdin") {
		t.Fatalf("login without tty: %+v", r)
	}
}

func TestJSONErrorsGoToStderrOnly(t *testing.T) {
	isolate(t)
	g := newFakeGW(t)
	t.Setenv("ONEMIND_TOKEN", "nope-nope-nope-nope")
	r := run(t, "", false, "--hub", g.srv.URL, "--json", "apps", "list")
	if r.code != ExitUnauthenticated || r.out != "" {
		t.Fatalf("%+v", r)
	}
	var e map[string]any
	if err := json.Unmarshal([]byte(r.errOut), &e); err != nil || e["error"] != "unauthenticated" || e["exit_code"] != float64(3) {
		t.Fatalf("stderr %q", r.errOut)
	}
}

func TestStatusUsageShowsStaleAndMissingNumbersHonestly(t *testing.T) {
	isolate(t)
	g := newFakeGW(t)
	t.Setenv("ONEMIND_HUB", g.srv.URL)
	t.Setenv("ONEMIND_TOKEN", ownerTok)
	r := run(t, "", false, "status", "--usage")
	if r.code != 0 {
		t.Fatalf("usage %+v", r)
	}
	for _, want := range []string{"hub", "12.5%", "2000.0 / 8000.0 MB", "40.0 / 100.0 GB", "STALE: last heard 60s ago",
		"Apps: STALE, last read 2026-11-20T09:58:00Z", "kuma", "300.0m", "130.0MiB"} {
		if !strings.Contains(r.out, want) {
			t.Errorf("missing %q in:\n%s", want, r.out)
		}
	}
	// Disk of the app is unknown: a dash, never 0.
	if !regexp.MustCompile(`kuma\s+300\.0m\s+130\.0MiB\s+-\s*\n`).MatchString(r.out) {
		t.Errorf("unknown value must be a dash:\n%s", r.out)
	}
	if j := run(t, "", false, "status", "--usage", "--json"); j.code != 0 || !strings.Contains(j.out, `"stale": true`) {
		t.Fatalf("json %+v", j)
	}
}

// Market 3.0 task 9: --on names the machine and --allow-sd-storage the owner's yes to its SD card; both
// travel as action params (hashed into the plan by the gateway). Removal has neither flag.
func TestAppsInstallAndUpdateOnAChosenMachine(t *testing.T) {
	isolate(t)
	g := newFakeGW(t)
	t.Setenv("ONEMIND_HUB", g.srv.URL)
	t.Setenv("ONEMIND_TOKEN", ownerTok)
	for _, verb := range []string{"install", "update"} {
		r := run(t, "", false, "apps", verb, "ntfy", "--on", "pi5", "--allow-sd-storage", "--no-approve", "--json")
		var a map[string]any
		if r.code != 0 || json.Unmarshal([]byte(r.out), &a) != nil {
			t.Fatalf("%s %+v", verb, r)
		}
		want := map[string]any{"app_id": "ntfy", "target_node": "pi5", "allow_sd_storage": true}
		if a["type"] != "app."+verb || !reflect.DeepEqual(a["params"], want) {
			t.Fatalf("%s sent %v %v", verb, a["type"], a["params"])
		}
	}
	r := run(t, "", false, "apps", "install", "ntfy", "--no-approve", "--json")
	var a map[string]any
	if r.code != 0 || json.Unmarshal([]byte(r.out), &a) != nil || !reflect.DeepEqual(a["params"], map[string]any{"app_id": "ntfy"}) {
		t.Fatalf("without --on the hub chooses: %+v", r)
	}
	if r := run(t, "", false, "apps", "remove", "ntfy", "--on", "pi5", "--no-approve"); r.code != ExitUsage {
		t.Fatalf("remove takes no --on: %+v", r)
	}
}

func TestAppsInfoShowsTheGateFinding(t *testing.T) {
	isolate(t)
	t.Setenv("ONEMIND_TOKEN", ownerTok)
	newAreaGW(t, func(_ *areaGW, w http.ResponseWriter, _ *http.Request, _ map[string]any) {
		jsonOut(w, 200, []any{map[string]any{
			"id": "blocked-app", "tier": "blocked", "scan": map[string]any{
				"result": "fail", "scanned_at": "2026-11-23T09:44:05Z", "reason": "4 critical vulnerabilities",
			},
		}})
	})
	r := run(t, "", false, "apps", "info", "blocked-app")
	if r.code != 0 || !strings.Contains(r.out, "scan finding") || !strings.Contains(r.out, "4 critical vulnerabilities") {
		t.Fatalf("apps info %+v", r)
	}
}

func TestAppsAndTheApprovalFlow(t *testing.T) {
	isolate(t)
	g := newFakeGW(t)
	t.Setenv("ONEMIND_HUB", g.srv.URL)
	t.Setenv("ONEMIND_TOKEN", ownerTok)
	if r := run(t, "", false, "apps", "list", "--installed"); r.code != 0 || !strings.Contains(r.out, "kuma") || strings.Contains(r.out, "ntfy") {
		t.Fatalf("list %+v", r)
	}
	if r := run(t, "", false, "apps", "info", "nope"); r.code != ExitNotFound {
		t.Fatalf("info %+v", r)
	}
	// No TTY and neither --no-approve nor --yes: refuse before filing anything.
	if r := run(t, "", false, "apps", "install", "ntfy"); r.code != ExitUsage || len(g.actions) != 0 {
		t.Fatalf("no tty %+v", r)
	}
	r := run(t, "", false, "apps", "install", "ntfy", "--no-approve", "--json")
	var a map[string]any
	if r.code != 0 || json.Unmarshal([]byte(r.out), &a) != nil || a["state"] != "awaiting_approval" {
		t.Fatalf("no-approve %+v", r)
	}
	// TTY, answer no: stays pending (exit 9).
	if r := run(t, "n\n", true, "apps", "install", "ntfy"); r.code != ExitPending {
		t.Fatalf("declined %+v", r)
	}
	// TTY, answer yes: approved and followed to the end.
	if r := run(t, "y\n", true, "apps", "install", "ntfy"); r.code != 0 || !strings.Contains(r.out, "succeeded") {
		t.Fatalf("approved %+v", r)
	}
	// Removal wants the app id typed.
	if r := run(t, "y\n", true, "apps", "remove", "kuma"); r.code != ExitPending {
		t.Fatalf("remove with y %+v", r)
	}
	if r := run(t, "kuma\n", true, "apps", "remove", "kuma"); r.code != 0 {
		t.Fatalf("remove typed %+v", r)
	}
	// An agent token can request but the owner step is refused (exit 4) with a hint.
	t.Setenv("ONEMIND_TOKEN", agentTok)
	if r := run(t, "", false, "apps", "install", "ntfy", "--yes"); r.code != ExitPermissionDenied || !strings.Contains(r.errOut, "actions approve") {
		t.Fatalf("agent %+v", r)
	}
}

func TestInstallNeedsTypedLicenceAcceptance(t *testing.T) {
	isolate(t)
	g := newFakeGW(t)
	t.Setenv("ONEMIND_HUB", g.srv.URL)
	t.Setenv("ONEMIND_TOKEN", ownerTok)
	// Interactive: "y" to approve, then the app id typed to accept the licence.
	if r := run(t, "y\nesphome\n", true, "apps", "install", "esphome"); r.code != 0 || !strings.Contains(r.errOut, "licence") || !strings.Contains(r.out, "succeeded") {
		t.Fatalf("typed %+v", r)
	}
	// Anything else typed leaves the request waiting.
	if r := run(t, "y\nnope\n", true, "apps", "install", "esphome"); r.code != ExitPending {
		t.Fatalf("wrong id %+v", r)
	}
	// --yes alone never accepts a licence for the owner; the flag names the app.
	if r := run(t, "", false, "apps", "install", "esphome", "--yes"); r.code != ExitUsage || !strings.Contains(r.errOut, "--accept-licence esphome") {
		t.Fatalf("yes only %+v", r)
	}
	if r := run(t, "", false, "apps", "install", "esphome", "--yes", "--accept-licence", "esphome"); r.code != 0 {
		t.Fatalf("flag %+v", r)
	}
}

func TestInstallNeedsTypedScanConfirmationForAnOldShippedScan(t *testing.T) {
	isolate(t)
	g := newFakeGW(t)
	t.Setenv("ONEMIND_HUB", g.srv.URL)
	t.Setenv("ONEMIND_TOKEN", ownerTok)
	if r := run(t, "y\nmemos\n", true, "apps", "install", "memos"); r.code != 0 || !strings.Contains(r.errOut, "2026-11-21") || !strings.Contains(r.out, "succeeded") {
		t.Fatalf("typed %+v", r)
	}
	if r := run(t, "y\nnope\n", true, "apps", "install", "memos"); r.code != ExitPending {
		t.Fatalf("wrong id %+v", r)
	}
	if r := run(t, "", false, "apps", "install", "memos", "--yes"); r.code != ExitUsage || !strings.Contains(r.errOut, "--accept-scan memos") {
		t.Fatalf("yes only %+v", r)
	}
	if r := run(t, "", false, "apps", "install", "memos", "--yes", "--accept-scan", "memos"); r.code != 0 {
		t.Fatalf("flag %+v", r)
	}
}

func TestActionsListApproveDeny(t *testing.T) {
	isolate(t)
	g := newFakeGW(t)
	t.Setenv("ONEMIND_HUB", g.srv.URL)
	t.Setenv("ONEMIND_TOKEN", agentTok)
	run(t, "", false, "apps", "install", "ntfy", "--no-approve")
	run(t, "", false, "apps", "install", "kuma", "--no-approve")
	t.Setenv("ONEMIND_TOKEN", ownerTok)
	r := run(t, "", false, "actions", "list", "--pending")
	if r.code != 0 || strings.Count(r.out, "agent:hermes") != 2 {
		t.Fatalf("list %+v", r)
	}
	if r := run(t, "", false, "actions", "approve", "act-1"); r.code != ExitUsage || !strings.Contains(r.errOut, "--yes") {
		t.Fatalf("approve without tty %+v", r)
	}
	r = run(t, "", false, "actions", "approve", "act-1", "--yes")
	if r.code != 0 || !strings.Contains(r.out, "untrusted") || !strings.Contains(r.out, "Owner asked for phone alerts") {
		t.Fatalf("approve %+v", r)
	}
	if r := run(t, "", false, "actions", "approve", "act-1", "--yes"); r.code != ExitConflict {
		t.Fatalf("second approve %+v", r)
	}
	if r := run(t, "", false, "actions", "deny", "act-2", "--yes", "--json"); r.code != 0 || !strings.Contains(r.out, `"cancelled"`) {
		t.Fatalf("deny %+v", r)
	}
	if r := run(t, "", false, "actions", "info", "nope"); r.code != ExitNotFound {
		t.Fatalf("info %+v", r)
	}
}

func TestAuditVerifyFileAndRemote(t *testing.T) {
	isolate(t)
	vec := filepath.Join("..", "..", "..", "sdk", "testdata", "audit")
	if r := run(t, "", false, "audit", "verify", "--file", filepath.Join(vec, "good.jsonl")); r.code != 0 || !strings.Contains(r.out, "3 entries · chain ok") {
		t.Fatalf("good %+v", r)
	}
	r := run(t, "", false, "audit", "verify", "--file", filepath.Join(vec, "tampered.jsonl"))
	if r.code != ExitVerifyFailed || !strings.Contains(r.out, "FAIL at seq 2") {
		t.Fatalf("tampered %+v", r)
	}
	g := newFakeGW(t)
	t.Setenv("ONEMIND_HUB", g.srv.URL)
	t.Setenv("ONEMIND_TOKEN", ownerTok)
	if r := run(t, "", false, "audit", "verify"); r.code != 0 || !strings.Contains(r.out, "chain ok") {
		t.Fatalf("remote %+v", r)
	}
	if r := run(t, "", false, "audit", "tail", "-n", "2"); r.code != 0 || strings.Count(strings.TrimSpace(r.out), "\n") != 1 {
		t.Fatalf("tail %+v", r)
	}
}

func TestMCPHelpers(t *testing.T) {
	isolate(t)
	g := newFakeGW(t)
	if r := run(t, ownerTok+"\n", false, "mcp", "login", "--hub", g.srv.URL, "--token-stdin"); r.code != ExitPermissionDenied {
		t.Fatalf("owner token as agent %+v", r)
	}
	if r := run(t, agentTok+"\n", false, "mcp", "login", "--hub", g.srv.URL, "--token-stdin", "--name", "laptop"); r.code != 0 {
		t.Fatalf("mcp login %+v", r)
	}
	r := run(t, "", false, "mcp", "doctor")
	if r.code != 0 || !strings.Contains(r.out, "2025-06-18") || !strings.Contains(r.out, "list_nodes request_action") {
		t.Fatalf("doctor %+v", r)
	}
	r = run(t, "", false, "mcp", "config", "claude-desktop")
	if r.code != 0 || !strings.Contains(r.out, `"--context"`) || strings.Contains(r.out, agentTok) {
		t.Fatalf("config %+v", r)
	}
	in := `{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}` + "\n" + `{"jsonrpc":"2.0","method":"notifications/initialized"}` + "\n"
	r = run(t, in, false, "mcp")
	if r.code != 0 || strings.Count(r.out, "\n") != 1 || !strings.Contains(r.out, `"protocolVersion":"2025-06-18"`) || strings.Contains(r.errOut, agentTok) {
		t.Fatalf("bridge %+v", r)
	}
}

func TestCompletionAndSanitize(t *testing.T) {
	isolate(t)
	for _, sh := range []string{"bash", "zsh", "fish", "powershell"} {
		if r := run(t, "", false, "completion", sh); r.code != 0 || !strings.Contains(r.out, "onemind") {
			t.Errorf("%s: %+v", sh, r.code)
		}
	}
	if got := sanitize("ok\x1b[2J\x1b]0;evil\x07‮\x07done\n"); got != "okdone\n" {
		t.Fatalf("sanitize %q", got)
	}
}

// A context's saved token goes only to that context's hub: --hub (or ONEMIND_HUB) pointing
// elsewhere must not receive it.
func TestSavedTokenNeverSentToAnotherHub(t *testing.T) {
	isolate(t)
	g := newFakeGW(t)
	if r := run(t, ownerTok+"\n", false, "login", "--hub", g.srv.URL, "--token-stdin", "--name", "home"); r.code != 0 {
		t.Fatalf("login %+v", r)
	}
	var mu sync.Mutex
	var seen []string
	other := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		mu.Lock()
		seen = append(seen, r.Header.Get("Authorization"))
		mu.Unlock()
		jsonOut(w, 401, map[string]string{"error": "unauthenticated", "message": "unknown token"})
	}))
	t.Cleanup(other.Close)
	r := run(t, "", false, "--context", "home", "--hub", other.URL, "nodes")
	if r.code != ExitUnauthenticated {
		t.Fatalf("other hub: %+v", r)
	}
	mu.Lock()
	defer mu.Unlock()
	for _, h := range seen {
		if strings.Contains(h, ownerTok) {
			t.Fatal("the saved token was sent to a different hub")
		}
	}
	// The same hub spelled with a trailing slash keeps the token.
	if r := run(t, "", false, "--context", "home", "--hub", g.srv.URL+"/", "nodes", "--json"); r.code != 0 {
		t.Fatalf("same hub: %+v", r)
	}
}

// Global flags typed before storage or mesh (which parse their own flags) must be accepted.
func TestGlobalFlagsBeforeStorageAndMesh(t *testing.T) {
	isolate(t)
	oldS, oldM := newStorageCollector, newMeshClient
	t.Cleanup(func() { newStorageCollector, newMeshClient = oldS, oldM })
	newStorageCollector = func() *storage.Collector { return &storage.Collector{Run: replay{"unprotected"}} }
	newMeshClient = func() *mesh.Client {
		return &mesh.Client{Runner: fakeTS{`{"BackendState":"Running","Self":{"TailscaleIPs":["100.64.0.5"]},"Peer":{}}`}, Now: time.Now}
	}
	for _, args := range [][]string{
		{"--hub", "https://hub.example.org", "storage", "disks"},
		{"--hub=https://hub.example.org", "--no-color", "storage", "disks"},
		{"storage", "--hub", "https://hub.example.org", "disks"},
		{"-q", "storage", "disks", "--json"},
	} {
		r := run(t, "", false, args...)
		if r.code != 0 || !strings.Contains(r.out, "/dev/vda") {
			t.Errorf("%v: exit %d out %q err %q", args, r.code, r.out, r.errOut)
		}
	}
	for _, args := range [][]string{
		{"--hub", "https://hub.example.org", "mesh", "status", "--leaf-monitor", "127.0.0.1:1"},
		{"mesh", "--hub=https://hub.example.org", "status", "--leaf-monitor", "127.0.0.1:1"},
	} {
		r := run(t, "", false, args...)
		if r.code != 0 || !strings.Contains(r.out, "100.64.0.5") {
			t.Errorf("%v: exit %d out %q err %q", args, r.code, r.out, r.errOut)
		}
	}
	// The global --json must give machine output, not a table, wherever it is typed.
	for _, args := range [][]string{
		{"--json", "storage", "disks"}, {"storage", "--json", "disks"},
		{"--json", "mesh", "status", "--leaf-monitor", "127.0.0.1:1"}, {"mesh", "--json", "status", "--leaf-monitor", "127.0.0.1:1"},
		{"--json", "storage", "health", "/dev/vda"}, {"--json", "storage", "plan", "create", "--device", "/dev/vda"},
	} {
		r := run(t, "", false, args...)
		var v any
		if r.code != 0 || json.Unmarshal([]byte(r.out), &v) != nil {
			t.Errorf("%v: want JSON, exit %d out %q err %q", args, r.code, r.out, r.errOut)
		}
	}
	// A leading global flag with no value is rejected by takeLeadingGlobals itself.
	if r := run(t, "", false, "storage", "--hub"); r.code != ExitUsage {
		t.Errorf("missing flag value: exit %d out %q err %q", r.code, r.out, r.errOut)
	}
	if r := run(t, "", false, "--hub", "x", "storage", "--bogus"); r.code == 0 {
		t.Errorf("unknown storage flag accepted")
	}
}

// Lane K2: completion offers saved contexts and the box's app ids, and the command tree is data.
func TestDynamicCompletionAndCommandsList(t *testing.T) {
	isolate(t)
	g := newFakeGW(t)
	t.Setenv("ONEMIND_HUB", g.srv.URL)
	t.Setenv("ONEMIND_TOKEN", ownerTok)
	r := run(t, "", false, "__complete", "apps", "remove", "")
	if r.code != 0 || !strings.Contains(r.out, "kuma\tUptime Kuma") || strings.Contains(r.out, "ntfy") {
		t.Fatalf("remove offers installed apps only: %+v", r)
	}
	r = run(t, "", false, "__complete", "apps", "install", "")
	if !strings.Contains(r.out, "ntfy") || strings.Contains(r.out, "kuma") {
		t.Fatalf("install offers available apps only: %+v", r)
	}
	r = run(t, "", false, "__complete", "apps", "info", "es")
	if !strings.Contains(r.out, "esphome") || strings.Contains(r.out, "kuma") {
		t.Fatalf("prefix filter: %+v", r)
	}
	// No box and no token: nothing offered, no error.
	t.Setenv("ONEMIND_HUB", "")
	t.Setenv("ONEMIND_TOKEN", "")
	if r = run(t, "", false, "__complete", "apps", "info", ""); r.code != 0 || strings.Contains(r.out, "kuma") {
		t.Fatalf("no box: %+v", r)
	}
	r = run(t, "", false, "commands", "--json")
	var doc struct {
		Schema   string `json:"schema"`
		Commands []struct {
			Path string `json:"path"`
			Leaf bool   `json:"leaf"`
		} `json:"commands"`
	}
	if err := json.Unmarshal([]byte(r.out), &doc); err != nil || doc.Schema != "onemind.cli.commands/v1" {
		t.Fatalf("commands json: %v %q", err, r.out)
	}
	found := false
	for _, c := range doc.Commands {
		found = found || (c.Path == "apps info" && c.Leaf)
	}
	if !found || len(doc.Commands) < 100 {
		t.Fatalf("tree incomplete: %d commands", len(doc.Commands))
	}
}

// Lane K4: selftest classifies each feature and fails only when something is broken.
func TestSelftestClassifiesAndIsReadOnly(t *testing.T) {
	isolate(t)
	g := newFakeGW(t)
	t.Setenv("ONEMIND_HUB", g.srv.URL)
	t.Setenv("ONEMIND_TOKEN", ownerTok)
	r := run(t, "", false, "selftest", "--json")
	var doc struct {
		Summary  map[string]int `json:"summary"`
		ReadOnly bool           `json:"read_only"`
		Features []struct{ Surface, ID, State string }
	}
	if err := json.Unmarshal([]byte(r.out), &doc); err != nil || !doc.ReadOnly {
		t.Fatalf("json: %v %q", err, r.out)
	}
	state := map[string]string{}
	for _, f := range doc.Features {
		state[f.Surface+"/"+f.ID] = f.State
	}
	// The fake box serves instance, nodes, apps, audit verify; everything else is a clean 404 = partly.
	if state["rest/instance"] != "works" || state["rest/apps"] != "works" || state["rest/audit-verify"] != "works" {
		t.Fatalf("works: %v", state)
	}
	if state["rest/backups"] != "partly" || state["mcp/selftest"] != "partly" {
		t.Fatalf("partly: %v", state)
	}
	if r.code != 0 || doc.Summary["broken"] != 0 {
		t.Fatalf("nothing broken must exit 0: %+v %v", r, doc.Summary)
	}
	g.mu.Lock()
	n := len(g.actions)
	g.mu.Unlock()
	if n != 0 {
		t.Fatalf("selftest must not file any action, found %d", n)
	}
	// A wrong token is broken (unauthenticated), not partly, and the exit code says so.
	t.Setenv("ONEMIND_TOKEN", "wrong-token-0123456789abcdef")
	if r = run(t, "", false, "selftest", "--rest-only"); r.code == 0 || !strings.Contains(r.out, "BROKEN") {
		t.Fatalf("bad token: %+v", r)
	}
}
