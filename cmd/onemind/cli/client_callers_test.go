// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestMomentsListDismissSettings(t *testing.T) {
	var settings = map[string]any{"push_limit": 3.0, "muted": []any{"mail"}, "pushes_used": 1.0, "push_window_resets_at": nil}
	g := newRouteGW(t, map[string]func(map[string]any) (int, any){
		"GET /v1/me/moments": ok(map[string]any{"mode": "calm", "held": 2.0, "more": 1.0, "moments": []any{
			map[string]any{"id": "mom_1", "app": "calendar", "kind": "soon", "class": "timely", "title": "Dentist", "line": "In 20 minutes", "why": "starts within the hour"}}}),
		"GET /v1/me/moments/settings": func(map[string]any) (int, any) { return 200, settings },
		"PUT /v1/me/moments/settings": func(b map[string]any) (int, any) {
			settings["push_limit"], settings["muted"] = b["push_limit"], b["muted"]
			return 200, settings
		},
		"POST /v1/me/moments/mom_1/dismiss": ok(settings),
	})
	outHas(t, run(t, "", false, "moments", "list", "--mode", "focus").out, "mom_1", "Dentist", "2 held back", "1 more")
	if q := g.sent("GET", "/v1/me/moments")[0].query; q != "mode=focus" {
		t.Fatalf("query %q", q)
	}
	outHas(t, run(t, "", false, "moments", "dismiss", "mom_1", "--scope", "kind").out, "Dismissed mom_1")
	if g.sent("POST", "/v1/me/moments/mom_1/dismiss")[0].body["scope"] != "kind" {
		t.Fatal("scope not sent")
	}
	if r := run(t, "", false, "moments", "dismiss", "mom_1", "--scope", "all"); r.code != ExitUsage {
		t.Fatalf("bad scope %+v", r)
	}
	outHas(t, run(t, "", false, "moments", "settings").out, "1 of 3", "mail")
	if len(g.sent("PUT", "/v1/me/moments/settings")) != 0 {
		t.Fatal("showing settings must not write")
	}
	outHas(t, run(t, "", false, "moments", "settings", "--push-limit", "1", "--mute", "photos:memory", "--unmute", "mail").out, "photos:memory")
	put := g.sent("PUT", "/v1/me/moments/settings")[0].body
	if put["push_limit"] != 1.0 || len(put["muted"].([]any)) != 1 {
		t.Fatalf("put %+v", put)
	}
	if r := run(t, "", false, "moments", "settings", "--push-limit", "4"); r.code != ExitUsage {
		t.Fatalf("limit over three %+v", r)
	}
}

func TestMomentsEmptyIsHonest(t *testing.T) {
	newRouteGW(t, map[string]func(map[string]any) (int, any){
		"GET /v1/me/moments": ok(map[string]any{"mode": "night", "held": 0.0, "more": 0.0, "moments": []any{}}),
	})
	outHas(t, run(t, "", false, "moments", "list").out, "Nothing needs you in night mode")
}

func TestContinuityListPublishStop(t *testing.T) {
	g := newRouteGW(t, map[string]func(map[string]any) (int, any){
		"GET /v1/me/continuity": ok(map[string]any{"items": []any{map[string]any{"device": map[string]any{"id": "pixel", "label": "Pixel", "kind": "phone"},
			"pointer": map[string]any{"kind": "space", "link": "onemind://space/home", "title": "Home"}, "updated_at": "2026-12-03T10:00:00Z"}}}),
		"PUT /v1/me/continuity": func(b map[string]any) (int, any) {
			return 200, map[string]any{"device": b["device"], "pointer": b["pointer"]}
		},
		"DELETE /v1/me/continuity": func(map[string]any) (int, any) { return 204, nil },
	})
	outHas(t, run(t, "", false, "continuity", "list", "--device", "mac_1").out, "Pixel", "onemind://space/home")
	if q := g.sent("GET", "/v1/me/continuity")[0].query; q != "device=mac_1" {
		t.Fatalf("query %q", q)
	}
	if r := run(t, "", false, "continuity", "publish", "--device", "mac_1"); r.code != ExitUsage {
		t.Fatalf("publish needs a title %+v", r)
	}
	outHas(t, run(t, "", false, "continuity", "publish", "--device", "mac_1", "--title", "Plans", "--link", "onemind://space/plans").out, "pick up")
	if b := g.sent("PUT", "/v1/me/continuity")[0].body; obj(b["device"])["id"] != "mac_1" || obj(b["pointer"])["title"] != "Plans" {
		t.Fatalf("body %+v", b)
	}
	outHas(t, run(t, "", false, "continuity", "stop", "--device", "mac_1").out, "no longer shares")
	if g.sent("DELETE", "/v1/me/continuity")[0].query != "device=mac_1" {
		t.Fatal("stop query")
	}
}

func TestLegacySpeakWritesWavAndExplainsRefusal(t *testing.T) {
	isolate(t)
	calls := 0
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		calls++
		if r.URL.Path != "/v1/legacy/speak" || r.Method != http.MethodPost || r.Header.Get("Authorization") != "Bearer "+ownerTok {
			w.WriteHeader(404)
			return
		}
		if calls > 1 {
			w.Header().Set("Content-Type", "application/json")
			w.WriteHeader(503)
			_, _ = w.Write([]byte(`{"error":"unavailable","message":"The box has no voice engine set up"}`))
			return
		}
		w.Header().Set("Content-Type", "audio/wav")
		_, _ = w.Write([]byte("RIFFxxxxWAVE"))
	}))
	defer srv.Close()
	t.Setenv("ONEMIND_HUB", srv.URL)
	t.Setenv("ONEMIND_TOKEN", ownerTok)
	if r := run(t, "", false, "legacy", "speak", "hello"); r.code != ExitUsage {
		t.Fatalf("needs --out %+v", r)
	}
	f := filepath.Join(t.TempDir(), "s.wav")
	outHas(t, run(t, "", false, "legacy", "speak", "hello", "-o", f).out, "12 bytes")
	if b, _ := os.ReadFile(f); !strings.HasPrefix(string(b), "RIFF") {
		t.Fatalf("file %q", b)
	}
	r := run(t, "", false, "legacy", "speak", "hello", "-o", f)
	if r.code == 0 {
		t.Fatalf("a 503 must fail: %+v", r)
	}
	outHas(t, r.errOut, "no voice engine")
}

func TestPhonesListAndRequestSensor(t *testing.T) {
	g := newRouteGW(t, map[string]func(map[string]any) (int, any){
		"GET /v1/phone-nodes": ok([]any{map[string]any{"id": "ph_1", "label": "Pixel 9", "status": "online", "last_seen": "2026-12-03T10:00:00Z",
			"battery_pct": 80.0, "network": "wifi", "lends": []any{"gps"}}}),
		"POST /v1/phone-nodes/ph_1/sensor-requests": func(b map[string]any) (int, any) {
			return 201, map[string]any{"id": "sr_1", "phone_id": "ph_1", "sensor": b["sensor"], "reason": b["reason"], "state": "pending"}
		},
	})
	outHas(t, run(t, "", false, "phones", "list").out, "Pixel 9", "80%", "gps")
	if r := run(t, "", false, "phones", "request-sensor", "ph_1", "--sensor", "camera"); r.code != ExitUsage {
		t.Fatalf("reason required %+v", r)
	}
	outHas(t, run(t, "", false, "phones", "request-sensor", "ph_1", "--sensor", "camera", "--reason", "Look at the garage").out, "sr_1", "Nothing is turned on")
	if k := g.header("POST", "/v1/phone-nodes/ph_1/sensor-requests", "Idempotency-Key"); len(k) != 1 || k[0] == "" {
		t.Fatalf("idempotency key %v", k)
	}
	g.neverApproved(t)
}
