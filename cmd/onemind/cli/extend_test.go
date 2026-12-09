// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func noContent(map[string]any) (int, any) { return 204, nil }

func writeJSONFile(t *testing.T, s string) string {
	t.Helper()
	f := filepath.Join(t.TempDir(), "in.json")
	if err := os.WriteFile(f, []byte(s), 0o600); err != nil {
		t.Fatal(err)
	}
	return f
}

func TestWorkCaptureAndSectionRename(t *testing.T) {
	g := newRouteGW(t, map[string]func(map[string]any) (int, any){
		"POST /v1/work/capture": func(b map[string]any) (int, any) {
			return 201, map[string]any{"id": "tsk_1", "title": b["title"], "project_id": "prj_1"}
		},
		"PATCH /v1/work/projects/prj_1/sections/sec_1": func(b map[string]any) (int, any) {
			return 200, map[string]any{"id": "sec_1", "name": b["name"]}
		},
	})
	outHas(t, run(t, "", false, "work", "capture", "Pay", "rent", "--project", "prj_1", "--priority", "2", "--label", "home", "--label", "money", "--due", "2026-12-01T17:00:00Z", "--idempotency-key", "k1").out, "Added tsk_1: Pay rent")
	r := g.sent("POST", "/v1/work/capture")[0]
	if r.body["title"] != "Pay rent" || r.body["priority"] != 2.0 || r.body["project_id"] != "prj_1" || len(r.body["labels"].([]any)) != 2 || r.idem != "k1" {
		t.Fatalf("body %+v", r)
	}
	for _, bad := range [][]string{{"work", "capture", "x", "--priority", "9"}, {"work", "capture", "x", "--due", "tomorrow"}, {"work", "capture", "x", "--status", "later"}} {
		if r := run(t, "", false, bad...); r.code == 0 {
			t.Fatalf("%v should be refused", bad)
		}
	}
	if n := len(g.sent("POST", "/v1/work/capture")); n != 1 {
		t.Fatalf("bad input reached the gateway: %d", n)
	}
	outHas(t, run(t, "", false, "work", "notes", "section-rename", "prj_1", "sec_1", "Next", "up").out, "Renamed sec_1 to Next up")
	if g.sent("PATCH", "/v1/work/projects/prj_1/sections/sec_1")[0].body["name"] != "Next up" {
		t.Fatal("rename body")
	}
	g.neverApproved(t)
}

func TestBackupDestinationRemoveFilesARequest(t *testing.T) {
	g := newRouteGW(t, map[string]func(map[string]any) (int, any){
		"DELETE /v1/backups/destinations/dst_1": waitingAction,
		"POST /v1/backups/kit/confirm": func(b map[string]any) (int, any) {
			return 200, map[string]any{"state": "confirmed", "fingerprint": "0123456789abcdef"}
		},
	})
	outHas(t, run(t, "", false, "backup", "copy", "remove", "dst_1", "--reason", "retired").out, "Requested removing backup destination dst_1", "act_7", "onemind actions approve")
	if q := g.sent("DELETE", "/v1/backups/destinations/dst_1")[0].query; !strings.Contains(q, "reason=retired") {
		t.Fatalf("query %q", q)
	}
	outHas(t, run(t, "", false, "recovery", "kit", "confirm", "--answer", "3=lantern", "--answer", "9=river", "--fingerprint", "0123456789abcdef").out, "Kit confirmed")
	b := g.sent("POST", "/v1/backups/kit/confirm")[0].body
	if obj(b["answers"])["3"] != "lantern" || b["fingerprint"] != "0123456789abcdef" {
		t.Fatalf("body %+v", b)
	}
	outHas(t, run(t, "5=maple\n7=cedar\n", false, "recovery", "kit", "confirm", "--answers-stdin").out, "Kit confirmed")
	if r := run(t, "", false, "recovery", "kit", "confirm"); r.code == 0 {
		t.Fatal("no answers must be refused")
	}
	if r := run(t, "", false, "recovery", "kit", "confirm", "--answer", "oops"); r.code == 0 {
		t.Fatal("malformed answer must be refused")
	}
	g.neverApproved(t)
}

func TestDomainCheckAndRemove(t *testing.T) {
	g := newRouteGW(t, map[string]func(map[string]any) (int, any){
		"POST /v1/domains/example.com/check": ok(map[string]any{"verified": true, "record": "ok"}),
		"DELETE /v1/domains/example.com":     noContent,
	})
	outHas(t, run(t, "", false, "domain", "check", "example.com").out, "example.com", "verified", "true")
	if r := run(t, "", false, "domain", "remove", "example.com"); r.code == 0 || !strings.Contains(r.errOut, "--yes") {
		t.Fatalf("remove without --yes: %+v", r)
	}
	if len(g.sent("DELETE", "/v1/domains/example.com")) != 0 {
		t.Fatal("removed without --yes")
	}
	outHas(t, run(t, "", false, "domain", "remove", "example.com", "--yes").out, "Removed example.com")
}

func TestAgentOwnerControls(t *testing.T) {
	g := newRouteGW(t, map[string]func(map[string]any) (int, any){
		"PUT /v1/agents/bot/budget":      ok(map[string]any{"budget_per_day": 20.0, "used_24h": 3.0}),
		"POST /v1/agents/bot/cancel":     ok(map[string]any{"tokens_revoked": 2.0, "requests_cancelled": 1.0}),
		"POST /v1/agents/bot/resume":     ok(map[string]any{"id": "bot", "cancelled": false}),
		"PUT /v1/agents/bot/nats-key":    ok(map[string]any{"id": "bot"}),
		"DELETE /v1/agents/bot/nats-key": ok(map[string]any{"id": "bot"}),
	})
	outHas(t, run(t, "", false, "agents", "budget", "bot", "20").out, "bot may now file 20 requests a day")
	if g.sent("PUT", "/v1/agents/bot/budget")[0].body["budget_per_day"] != 20.0 {
		t.Fatal("budget body")
	}
	if r := run(t, "", false, "agents", "budget", "bot", "lots"); r.code == 0 {
		t.Fatal("bad budget")
	}
	if r := run(t, "", false, "agents", "cancel", "bot"); r.code == 0 || len(g.sent("POST", "/v1/agents/bot/cancel")) != 0 {
		t.Fatal("cancel needs --yes")
	}
	outHas(t, run(t, "", false, "agents", "cancel", "bot", "--yes").out, "Cancelled bot", "2 tokens revoked", "agents restore bot")
	outHas(t, run(t, "", false, "agents", "restore", "bot").out, "bot can file requests again")
	outHas(t, run(t, "", false, "agents", "nats-key", "set", "bot", "--nkey", "UABC", "--harness", "h", "--owner", "o", "--instance", "i").out, "Registered the bus key")
	if obj(g.sent("PUT", "/v1/agents/bot/nats-key")[0].body["binding"])["harness"] != "h" {
		t.Fatal("binding")
	}
	if r := run(t, "", false, "agents", "nats-key", "set", "bot"); r.code == 0 {
		t.Fatal("nkey required")
	}
	if r := run(t, "", false, "agents", "nats-key", "set", "bot", "--nkey", "U", "--harness", "h"); r.code == 0 {
		t.Fatal("partial binding refused")
	}
	if r := run(t, "", false, "agents", "nats-key", "delete", "bot"); r.code == 0 {
		t.Fatal("delete needs --yes")
	}
	outHas(t, run(t, "", false, "agents", "nats-key", "delete", "bot", "--yes").out, "Removed the bus key")
}

func TestAutomationRuleUpdateSendsTheRevision(t *testing.T) {
	g := newRouteGW(t, map[string]func(map[string]any) (int, any){
		"GET /v1/automation/rules/rul_1":   ok(map[string]any{"id": "rul_1", "revision": 4.0}),
		"PATCH /v1/automation/rules/rul_1": ok(map[string]any{"id": "rul_1"}),
	})
	outHas(t, run(t, "", false, "automation", "rules", "update", "rul_1", "--name", "Nightly", "--policy", "none").out, "Updated rul_1", "dry-run")
	b := g.sent("PATCH", "/v1/automation/rules/rul_1")[0].body
	if b["name"] != "Nightly" || b["expected_revision"] != 4.0 {
		t.Fatalf("body %+v", b)
	}
	if v, present := b["approval_policy_id"]; !present || v != nil {
		t.Fatalf("policy should be cleared: %+v", b)
	}
	f := writeJSONFile(t, `{"options":{"catch_up":"none"},"expected_revision":9}`)
	run(t, "", false, "automation", "rules", "update", "rul_1", "--file", f)
	if b := g.sent("PATCH", "/v1/automation/rules/rul_1")[1].body; b["expected_revision"] != 9.0 {
		t.Fatalf("file revision wins: %+v", b)
	}
	if r := run(t, "", false, "automation", "rules", "update", "rul_1"); r.code == 0 {
		t.Fatal("nothing to change")
	}
}

func TestLibraryPlanChangeAndAutoUpdate(t *testing.T) {
	g := newRouteGW(t, map[string]func(map[string]any) (int, any){
		"POST /v1/content/plan": ok(map[string]any{"changed": true, "download_bytes": 5e6, "downloads": []any{map[string]any{"title": "Wikipedia", "language": "en", "size_bytes": 5e6}}, "removed": []any{"old"}}),
		"POST /v1/content/changes": func(map[string]any) (int, any) {
			return 201, map[string]any{"action": map[string]any{"id": "act_9"}}
		},
		"PUT /v1/content/auto-update": ok(map[string]any{"enabled": true}),
	})
	outHas(t, run(t, "", false, "library", "plan", "--add", "wikipedia:mini", "--remove", "old").out, "Would download", "Wikipedia", "Would stop serving: old")
	if a := list(g.sent("POST", "/v1/content/plan")[0].body["add"]); obj(a[0])["flavour"] != "mini" {
		t.Fatal("flavour")
	}
	outHas(t, run(t, "", false, "library", "change", "--add", "wikipedia").out, "Requested the library change", "act_9", "onemind actions approve act_9")
	cb := g.sent("POST", "/v1/content/changes")[0].body
	if cb["download_bytes"] != 5e6 || cb["idempotency_key"] == "" {
		t.Fatalf("change body %+v", cb)
	}
	outHas(t, run(t, "", false, "library", "auto-update", "on", "--window", "win_1").out, "auto-update is on")
	if g.sent("PUT", "/v1/content/auto-update")[0].body["window_id"] != "win_1" {
		t.Fatal("window")
	}
	for _, bad := range [][]string{{"library", "plan"}, {"library", "auto-update", "maybe"}, {"library", "plan", "--add", ":x"}} {
		if r := run(t, "", false, bad...); r.code == 0 {
			t.Fatalf("%v should be refused", bad)
		}
	}
	g.neverApproved(t)
}

func TestFabricKioskMachinesPhysical(t *testing.T) {
	g := newRouteGW(t, map[string]func(map[string]any) (int, any){
		"DELETE /v1/fabric/join-tickets/tkt_1": noContent,
		"PUT /v1/instance/kiosk":               ok(map[string]any{"enabled": true, "apply": "Applies in a few seconds."}),
		"POST /v1/machines/enable":             waitingAction,
		"POST /v1/machines/disable":            waitingAction,
		"POST /v1/machines/vm1/upload":         ok(map[string]any{"name": "vm1", "media": []any{map[string]any{"volume": "disk", "sha256": "abc123", "size_bytes": 2048.0}}}),
		"GET /v1/physical/lockout":             ok(map[string]any{"locked": true, "reason": "away"}),
		"PUT /v1/physical/lockout":             ok(map[string]any{"locked": true}),
	})
	outHas(t, run(t, "", false, "fabric", "revoke-ticket", "tkt_1").out, "Cancelled join code tkt_1")
	outHas(t, run(t, "", false, "kiosk", "remote", "on").out, "Full-screen dashboard is on", "Applies in a few seconds")
	if g.sent("PUT", "/v1/instance/kiosk")[0].body["enabled"] != true {
		t.Fatal("kiosk body")
	}
	if r := run(t, "", false, "kiosk", "remote", "maybe"); r.code == 0 {
		t.Fatal("on or off")
	}
	outHas(t, run(t, "", false, "machines", "enable").out, "Requested turning machines on", "onemind actions approve")
	outHas(t, run(t, "", false, "machines", "disable").out, "Requested turning machines off")
	outHas(t, run(t, "", false, "machines", "upload", "vm1").out, "disk", "abc123")
	outHas(t, run(t, "", false, "physical", "lockout", "status").out, "motion lockout", "ON", "away")
	outHas(t, run(t, "", false, "physical", "lockout", "on", "--reason", "away").out, "Motion lockout is ON")
	if b := g.sent("PUT", "/v1/physical/lockout")[0].body; b["locked"] != true || b["reason"] != "away" {
		t.Fatalf("lockout body %+v", b)
	}
	g.neverApproved(t)
}

func TestSharesPasswordTipsAndUpdateResume(t *testing.T) {
	g := newRouteGW(t, map[string]func(map[string]any) (int, any){
		"POST /v1/shares/smb/password":  ok(map[string]any{"password": "s3cret-pass", "username": "zeus"}),
		"POST /v1/tips/tip_1/state":     ok(map[string]any{"state": "done"}),
		"POST /v1/update-policy/resume": ok(map[string]any{"app_id": "photos"}),
	})
	outHas(t, run(t, "", false, "shares", "password").out, "s3cret-pass", "shown once", "zeus")
	if got := strings.TrimSpace(run(t, "", false, "--quiet", "shares", "password").out); got != "s3cret-pass" {
		t.Fatalf("quiet prints only the password: %q", got)
	}
	outHas(t, run(t, "", false, "tips", "mark", "tip_1", "done").out, "Tip tip_1 is now done")
	if g.sent("POST", "/v1/tips/tip_1/state")[0].body["state"] != "done" {
		t.Fatal("tip body")
	}
	if r := run(t, "", false, "tips", "mark", "tip_1", "later"); r.code == 0 {
		t.Fatal("bad state")
	}
	outHas(t, run(t, "", false, "update", "policy", "resume", "photos").out, "photos will update on its own again")
	if g.sent("POST", "/v1/update-policy/resume")[0].body["app_id"] != "photos" {
		t.Fatal("resume body")
	}
}

func TestSharesPasswordNamesTheStepUp(t *testing.T) {
	newRouteGW(t, map[string]func(map[string]any) (int, any){
		"POST /v1/shares/smb/password": func(map[string]any) (int, any) {
			return 401, map[string]any{"error": "unauthenticated", "reason": "step_up_required", "message": "sign in again"}
		},
	})
	if r := run(t, "", false, "shares", "password"); r.code == 0 || !strings.Contains(r.errOut, "passkey") {
		t.Fatalf("step-up must be explained: %+v", r)
	}
}

func TestUsersUpdateInviteRequestAndClaim(t *testing.T) {
	g := newRouteGW(t, map[string]func(map[string]any) (int, any){
		"PATCH /v1/users/usr_2":  ok(map[string]any{"id": "usr_2", "display_name": "Sam", "role": "teen"}),
		"POST /v1/users/invites": waitingAction,
		"POST /v1/users/invites/act_7/claim": ok(map[string]any{"id": "usr_3", "display_name": "Ana",
			"one_time": map[string]any{"enrolment_url": "https://box.local/join?c=1", "expires_at": "2026-12-07T00:00:00Z"}}),
	})
	outHas(t, run(t, "", false, "users", "update", "usr_2", "--name", "Sam", "--role", "teen").out, "Updated usr_2: Sam (teen)")
	if b := g.sent("PATCH", "/v1/users/usr_2")[0].body; b["display_name"] != "Sam" || b["role"] != "teen" {
		t.Fatalf("body %+v", b)
	}
	for _, bad := range [][]string{{"users", "update", "usr_2"}, {"users", "update", "usr_2", "--role", "boss"}} {
		if r := run(t, "", false, bad...); r.code == 0 {
			t.Fatalf("%v should be refused", bad)
		}
	}
	outHas(t, run(t, "", false, "users", "invite-request", "Ana", "--role", "child").out, "Requested an invitation for Ana", "act_7")
	if b := g.sent("POST", "/v1/users/invites")[0].body; b["display_name"] != "Ana" || b["role"] != "child" {
		t.Fatalf("invite body %+v", b)
	}
	outHas(t, run(t, "", false, "users", "invite-claim", "act_7").out, "Invited Ana", "https://box.local/join?c=1", "shown once")
	g.neverApproved(t)
}

func TestNotifyInboxChannelEditAndMapSite(t *testing.T) {
	g := newRouteGW(t, map[string]func(map[string]any) (int, any){
		"POST /v1/notifications/ntf_1/read":      ok(map[string]any{}),
		"POST /v1/notifications/read-all":        ok(map[string]any{}),
		"PATCH /v1/notifications/channels/ch_1":  ok(map[string]any{"id": "ch_1"}),
		"DELETE /v1/notifications/channels/ch_1": noContent,
		"POST /v1/sites":                         func(b map[string]any) (int, any) { return 201, b },
	})
	outHas(t, run(t, "", false, "notify", "read", "ntf_1").out, "Marked ntf_1 read")
	outHas(t, run(t, "", false, "notify", "read-all").out, "Marked everything read")
	outHas(t, run(t, "", false, "notify", "channel", "update", "ch_1", "--label", "Phone", "--content-level", "title").out, "Updated channel ch_1")
	if b := g.sent("PATCH", "/v1/notifications/channels/ch_1")[0].body; b["label"] != "Phone" || b["content_level"] != "title" {
		t.Fatalf("body %+v", b)
	}
	outHas(t, run(t, "tok-123\n", false, "notify", "channel", "update", "ch_1", "--secret-stdin").out, "Updated channel ch_1")
	if b := g.sent("PATCH", "/v1/notifications/channels/ch_1")[1].body; b["secret"] != "tok-123" {
		t.Fatalf("secret body %+v", b)
	}
	for _, bad := range [][]string{{"notify", "channel", "update", "ch_1"}, {"notify", "channel", "update", "ch_1", "--content-level", "all"}, {"notify", "channel", "delete", "ch_1"}} {
		if r := run(t, "", false, bad...); r.code == 0 {
			t.Fatalf("%v should be refused", bad)
		}
	}
	if len(g.sent("DELETE", "/v1/notifications/channels/ch_1")) != 0 {
		t.Fatal("deleted without --yes")
	}
	outHas(t, run(t, "", false, "notify", "channel", "delete", "ch_1", "--yes").out, "Deleted channel ch_1")
	f := writeJSONFile(t, `{"id":"home","name":"Home","anchors":[{"x":0,"y":0,"lat":1,"lon":2}]}`)
	outHas(t, run(t, "", false, "map", "sites", "create", "--file", f).out, "Added site Home (home)")
	if r := run(t, `{"name":"x"}`, false, "map", "sites", "create", "--file", "-"); r.code == 0 {
		t.Fatal("a site without id and anchors is refused")
	}
}
