// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"encoding/json"
	"io"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
)

func displayHub(t *testing.T, puts *[]map[string]any) {
	t.Helper()
	isolate(t)
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Method == http.MethodPut {
			b, _ := io.ReadAll(r.Body)
			var m map[string]any
			_ = json.Unmarshal(b, &m)
			*puts = append(*puts, m)
		}
		if r.Method == http.MethodPost {
			b, _ := io.ReadAll(r.Body)
			var m map[string]any
			_ = json.Unmarshal(b, &m)
			*puts = append(*puts, map[string]any{"path": r.URL.Path, "body": m})
			if r.URL.Path == "/v1/auth/screen/lock" {
				jsonOut(w, 200, map[string]any{"locked_sessions": 1, "lock_screen": true, "locked_at": "2026-12-06T10:00:00Z"})
			} else {
				jsonOut(w, 200, map[string]any{"unlocked_sessions": 1, "person": "Zeus"})
			}
			return
		}
		jsonOut(w, 200, map[string]any{"blank_after_minutes": 10, "lock_after_minutes": 5, "brightness_percent": 70, "monitors_known": true,
			"main_screen": "Dell U2720Q 123", "main_now": "HDMI-A-1",
			"outputs":  []any{map[string]any{"output": "Dell U2720Q 123", "mode": "1920x1080", "rotation": "90"}},
			"monitors": []any{map[string]any{"id": "Dell U2720Q 123", "connector": "HDMI-A-1"}}})
	}))
	t.Cleanup(srv.Close)
	t.Setenv("ONEMIND_HUB", srv.URL)
	t.Setenv("ONEMIND_TOKEN", ownerTok)
}

func TestSystemDisplayShowsBlankBrightnessAndMonitors(t *testing.T) {
	var puts []map[string]any
	displayHub(t, &puts)
	r := run(t, "", false, "system", "display")
	if r.code != 0 || !strings.Contains(r.out, "after 10 minutes") || !strings.Contains(r.out, "70%") || !strings.Contains(r.out, "Dell U2720Q 123 on HDMI-A-1") || len(puts) != 0 {
		t.Fatalf("%+v puts=%v", r, puts)
	}
}

func TestSystemDisplaySetKeepsRememberedMonitors(t *testing.T) {
	var puts []map[string]any
	displayHub(t, &puts)
	if r := run(t, "", false, "system", "display", "set", "--blank-after", "0"); r.code != 0 {
		t.Fatalf("%+v", r)
	}
	if len(puts) != 1 || puts[0]["blank_after_minutes"] != 0.0 || puts[0]["brightness_percent"] != 70.0 {
		t.Fatalf("puts %v: only the blank time changes", puts)
	}
	if outs, _ := puts[0]["outputs"].([]any); len(outs) != 1 {
		t.Fatalf("puts %v: the remembered monitor must stay", puts)
	}
	if r := run(t, "", false, "system", "display", "set"); r.code == 0 {
		t.Fatalf("set with no flag must be a usage error: %+v", r)
	}
}

// Issue #2347: the main screen. `set` keeps the owner's choice unless --main-screen changes it; "auto" clears it.
func TestSystemDisplayMainScreen(t *testing.T) {
	var puts []map[string]any
	displayHub(t, &puts)
	r := run(t, "", false, "system", "display")
	if r.code != 0 || !strings.Contains(r.out, "Main screen Dell U2720Q 123") || !strings.Contains(r.out, "Showing on  HDMI-A-1") {
		t.Fatalf("%+v", r)
	}
	for _, c := range []struct {
		args []string
		want any
	}{
		{[]string{"--blank-after", "5"}, "Dell U2720Q 123"},
		{[]string{"--main-screen", "eDP-1"}, "eDP-1"},
		{[]string{"--main-screen", "auto"}, nil},
	} {
		puts = nil
		if r := run(t, "", false, append([]string{"system", "display", "set"}, c.args...)...); r.code != 0 {
			t.Fatalf("%v: %+v", c.args, r)
		}
		if v, ok := puts[0]["main_screen"]; len(puts) != 1 || !ok || v != c.want {
			t.Fatalf("%v: puts %v, want main_screen %v", c.args, puts, c.want)
		}
	}
}

// Worklist 60: the screen lock from the CLI. `set` keeps the owner's lock time unless --lock-after changes it.
func TestSystemDisplayLockTimeLockAndUnlock(t *testing.T) {
	var puts []map[string]any
	displayHub(t, &puts)
	if r := run(t, "", false, "system", "display"); r.code != 0 || !strings.Contains(r.out, "Locks       after 5 minutes") {
		t.Fatalf("%+v", r)
	}
	if r := run(t, "", false, "system", "display", "set", "--brightness", "50"); r.code != 0 || len(puts) != 1 || puts[0]["lock_after_minutes"] != 5.0 {
		t.Fatalf("%+v puts=%v: the lock time must be kept", r, puts)
	}
	if r := run(t, "", false, "system", "display", "set", "--lock-after", "0"); r.code != 0 || puts[1]["lock_after_minutes"] != 0.0 {
		t.Fatalf("%+v puts=%v", r, puts)
	}
	if r := run(t, "", false, "system", "display", "lock"); r.code != 0 || !strings.Contains(r.out, "Locked the box's screen (1 ") || puts[2]["path"] != "/v1/auth/screen/lock" {
		t.Fatalf("%+v puts=%v", r, puts)
	}
	r := run(t, "hunter2 horse\n", false, "system", "display", "unlock", "--password-stdin")
	if r.code != 0 || !strings.Contains(r.out, "Unlocked by Zeus") {
		t.Fatalf("%+v", r)
	}
	if body, _ := puts[3]["body"].(map[string]any); puts[3]["path"] != "/v1/auth/screen/unlock" || body["password"] != "hunter2 horse" {
		t.Fatalf("puts %v", puts)
	}
}
