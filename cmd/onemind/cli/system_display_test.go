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
		jsonOut(w, 200, map[string]any{"blank_after_minutes": 10, "brightness_percent": 70, "monitors_known": true,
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
