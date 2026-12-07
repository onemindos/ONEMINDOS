// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"regexp"
	"strconv"
	"strings"
	"sync"
	"testing"
)

// fakeSync is a tiny stand-in for the gateway's change log (core/onemind_core/sync/log.py): versions,
// tombstones, conflict copies on a stale base, and the feed with a cursor and a page size.
type fakeSync struct {
	mu      sync.Mutex
	changes []map[string]any
	pushes  []map[string]any
	racer   func() // another device's change, made after the CLI read the feed and before its push lands
}

var uuidV4 = regexp.MustCompile(`^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$`)

func (f *fakeSync) version(id string) (int, bool) {
	v, deleted := 0, false
	for _, c := range f.changes {
		if c["item_id"] == id {
			v, deleted = c["version"].(int), c["deleted"].(bool)
		}
	}
	return v, deleted
}

func (f *fakeSync) add(id string, v int, deleted bool, conflictOf any, data map[string]any) {
	if !deleted {
		data = map[string]any{"id": id, "title": data["title"], "done": data["done"], "due_at": data["due_at"], "updated_at": "2026-12-06T12:00:00Z"}
	}
	f.changes = append(f.changes, map[string]any{"cursor": strconv.Itoa(len(f.changes) + 1), "item_id": id, "version": v,
		"deleted": deleted, "conflict_of": conflictOf, "origin_hub": "hub-1", "changed_at": "2026-12-06T12:00:00Z", "data": data})
}

func (f *fakeSync) ServeHTTP(w http.ResponseWriter, r *http.Request) {
	f.mu.Lock()
	defer f.mu.Unlock()
	if r.Header.Get("Authorization") != "Bearer "+ownerTok {
		jsonOut(w, 403, map[string]string{"error": "permission_denied", "message": "only a person syncs their own items"})
		return
	}
	switch {
	case r.Method == http.MethodGet && r.URL.Path == remindersFeed:
		after, _ := strconv.Atoi(r.URL.Query().Get("cursor"))
		limit, _ := strconv.Atoi(r.URL.Query().Get("limit"))
		out := []map[string]any{}
		for _, c := range f.changes[min(after, len(f.changes)):] {
			if len(out) == limit {
				break
			}
			out = append(out, c)
		}
		jsonOut(w, 200, out)
	case r.Method == http.MethodPost && r.URL.Path == remindersPush:
		var body struct{ Ops []map[string]any }
		if err := json.NewDecoder(r.Body).Decode(&body); err != nil || len(body.Ops) != 1 {
			jsonOut(w, 422, map[string]string{"error": "conflict", "message": "bad body"})
			return
		}
		op := body.Ops[0]
		f.pushes = append(f.pushes, op)
		if f.racer != nil {
			f.racer()
			f.racer = nil
		}
		id := op["item_id"].(string)
		cur, gone := f.version(id)
		base := 0
		if b, ok := op["base_version"].(float64); ok {
			base = int(b)
		}
		data, _ := op["data"].(map[string]any)
		res := map[string]any{"key": op["key"], "status": "applied", "item_id": id, "conflict_of": nil, "replayed": false}
		switch {
		case base == cur && op["op"] == "delete":
			f.add(id, cur+1, true, nil, nil)
		case base == cur && !gone:
			f.add(id, cur+1, false, nil, data)
		case op["op"] == "delete":
			res["status"] = "conflict"
		default:
			cp := id + "-conflict-0123456789ab"
			f.add(cp, 1, false, id, data)
			res["status"], res["item_id"], res["conflict_of"] = "conflict", cp, id
		}
		jsonOut(w, 200, map[string]any{"results": []any{res}})
	default:
		jsonOut(w, 404, map[string]string{"error": "not_found", "message": r.URL.Path})
	}
}

func remindersHub(t *testing.T) *fakeSync {
	t.Helper()
	isolate(t)
	f := &fakeSync{}
	srv := httptest.NewServer(f)
	t.Cleanup(srv.Close)
	t.Setenv("ONEMIND_HUB", srv.URL)
	t.Setenv("ONEMIND_TOKEN", ownerTok)
	return f
}

func TestRemindersAddListDoneRemove(t *testing.T) {
	f := remindersHub(t)
	if r := run(t, "", false, "reminders", "list"); r.code != 0 || !strings.Contains(r.out, "No reminders") {
		t.Fatalf("empty list %+v", r)
	}
	if r := run(t, "", false, "reminders", "add", "Buy milk", "--due", "2026-12-24T09:00:00-05:00"); r.code != 0 || !strings.HasPrefix(r.out, "Added ") {
		t.Fatalf("add %+v", r)
	}
	first := f.pushes[0]
	id := first["item_id"].(string)
	if !uuidV4.MatchString(id) || first["base_version"] != nil || first["op"] != "upsert" {
		t.Fatalf("a new item is a v4 UUID made here, with no base (D-037): %#v", first)
	}
	if k := first["key"].(string); !regexp.MustCompile(`^cli-[0-9a-f]{24}$`).MatchString(k) {
		t.Fatalf("idempotency key %q", k)
	}
	if d := first["data"].(map[string]any); d["title"] != "Buy milk" || d["due_at"] != "2026-12-24T09:00:00-05:00" || d["done"] != false {
		t.Fatalf("data %#v", d)
	}
	if r := run(t, "", false, "reminders", "add", "Later", "--due", "tomorrow"); r.code != ExitUsage || len(f.pushes) != 1 {
		t.Fatalf("a due time without a zone is refused before anything is sent: %+v", r)
	}
	r := run(t, "", false, "reminders", "list")
	if r.code != 0 || !strings.Contains(r.out, id[:8]) || !strings.Contains(r.out, "Buy milk") {
		t.Fatalf("list %+v", r)
	}
	if r := run(t, "", false, "reminders", "done", id[:8]); r.code != 0 || !strings.HasPrefix(r.out, "Saved ") {
		t.Fatalf("done %+v", r)
	}
	done := f.pushes[1]
	if done["base_version"] != float64(1) || done["item_id"] != id || done["data"].(map[string]any)["done"] != true {
		t.Fatalf("done sends the version it saw and keeps the title and due time: %#v", done)
	}
	if d := done["data"].(map[string]any); d["title"] != "Buy milk" || d["due_at"] != "2026-12-24T09:00:00-05:00" || d["id"] != nil || d["updated_at"] != nil {
		t.Fatalf("only the record's own fields go back: %#v", d)
	}
	if r := run(t, "", false, "reminders", "list"); r.code != 0 || strings.Contains(r.out, id[:8]) {
		t.Fatalf("done reminders are hidden without --all: %+v", r)
	}
	if r := run(t, "", false, "--json", "reminders", "list", "--all"); r.code != 0 || !strings.Contains(r.out, `"origin_hub": "hub-1"`) || !strings.Contains(r.out, `"version": 2`) {
		t.Fatalf("--json --all %+v", r)
	}
	if r := run(t, "", false, "reminders", "remove", id); r.code != 0 || !strings.HasPrefix(r.out, "Removed ") {
		t.Fatalf("remove %+v", r)
	}
	if rm := f.pushes[2]; rm["op"] != "delete" || rm["base_version"] != float64(2) || rm["data"] != nil {
		t.Fatalf("remove %#v", rm)
	}
	if r := run(t, "", false, "reminders", "list", "--all"); r.code != 0 || !strings.Contains(r.out, "No reminders") {
		t.Fatalf("a tombstone removes the item: %+v", r)
	}
	if r := run(t, "", false, "reminders", "done", id); r.code != ExitNotFound {
		t.Fatalf("a removed reminder is not found: %+v", r)
	}
}

func TestRemindersConflictKeepsBothAndPagesTheWholeFeed(t *testing.T) {
	f := remindersHub(t)
	a, b := "00000000-0000-4000-8000-000000000000", "00000000-0000-4000-8000-000000000001"
	// More than one page of history, so list must follow the cursor to the end.
	for i := 0; i < remindersPage+3; i++ {
		id := a
		if i%2 == 1 {
			id = b
		}
		f.add(id, i/2+1, false, nil, map[string]any{"title": "v" + strconv.Itoa(i), "done": false})
	}
	r := run(t, "", false, "--json", "reminders", "list")
	if r.code != 0 || !strings.Contains(r.out, `"title": "v502"`) || !strings.Contains(r.out, `"title": "v501"`) || strings.Contains(r.out, `"title": "v500"`) {
		t.Fatalf("list reads past the first page and keeps each item's newest change: %+v", r)
	}
	// Another device changes item a between this CLI's read and its push: the box keeps both.
	f.racer = func() {
		v, _ := f.version(a)
		f.add(a, v+1, false, nil, map[string]any{"title": "elsewhere", "done": false})
	}
	r = run(t, "", false, "reminders", "done", a)
	if r.code != 0 || !strings.Contains(r.out, "Kept both") || !strings.Contains(r.out, "00000000-conflict-0123456789ab") {
		t.Fatalf("a stale edit is kept as a copy, and the CLI says so: %+v", r)
	}
	f.racer = func() {
		v, _ := f.version(b)
		f.add(b, v+1, false, nil, map[string]any{"title": "elsewhere", "done": false})
	}
	if r = run(t, "", false, "reminders", "remove", b); r.code != 0 || !strings.Contains(r.out, "Not removed") {
		t.Fatalf("a stale delete never removes the newer edit: %+v", r)
	}
}

func TestRemindersConflictMessages(t *testing.T) {
	f := remindersHub(t)
	f.add("00000000-0000-4000-8000-0000000000aa", 1, false, nil, map[string]any{"title": "Call Ana", "done": false})
	f.add("00000000-0000-4000-8000-0000000000aa-conflict-0123456789ab", 1, false, "00000000-0000-4000-8000-0000000000aa", map[string]any{"title": "Call Ana back", "done": false})
	r := run(t, "", false, "reminders", "list")
	if r.code != 0 || !strings.Contains(r.out, "00000000-conflict-0123456789ab") || !strings.Contains(r.out, "conflict copy of 00000000") {
		t.Fatalf("a conflict copy is marked and has its own short id: %+v", r)
	}
	if r := run(t, "", false, "reminders", "done", "0000"); r.code != ExitUsage || len(f.pushes) != 0 {
		t.Fatalf("an ambiguous start of an id is refused: %+v", r)
	}
	if r := run(t, "", false, "reminders", "done", "00000000-conflict-0123456789ab"); r.code != 0 {
		t.Fatalf("the short id list shows is accepted back: %+v", r)
	}
	if got := f.pushes[0]["item_id"]; got != "00000000-0000-4000-8000-0000000000aa-conflict-0123456789ab" {
		t.Fatalf("pushed %v", got)
	}
}

func TestRemindersAgentIsRefused(t *testing.T) {
	remindersHub(t)
	t.Setenv("ONEMIND_TOKEN", "om_agent_token")
	if r := run(t, "", false, "reminders", "list"); r.code == 0 || !strings.Contains(r.errOut+r.out, "only a person") {
		t.Fatalf("an agent syncs nothing: %+v", r)
	}
}
