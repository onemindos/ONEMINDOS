// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync/atomic"
	"testing"
)

func TestConnectGitHubBackupOptInAndStatus(t *testing.T) {
	isolate(t)
	var enabled atomic.Bool
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, request *http.Request) {
		if request.URL.Path != "/v1/connectors/github/offline-backup" {
			t.Errorf("unexpected path %s", request.URL.Path)
			http.NotFound(w, request)
			return
		}
		if request.Method == "PUT" {
			var body struct {
				Enabled    bool
				Repository string
			}
			if err := json.NewDecoder(request.Body).Decode(&body); err != nil {
				t.Error(err)
				w.WriteHeader(http.StatusBadRequest)
				return
			}
			if request.Header.Get("Idempotency-Key") == "" || (body.Enabled && body.Repository != "example/work") {
				t.Error("backup write needs a replay key and the repository being enabled")
			}
			enabled.Store(body.Enabled)
		} else if request.Method != "GET" {
			t.Errorf("unexpected method %s", request.Method)
			w.WriteHeader(http.StatusMethodNotAllowed)
			return
		}
		w.Header().Set("Content-Type", "application/json")
		_ = json.NewEncoder(w).Encode(map[string]any{"connected": true, "enabled": enabled.Load(), "repository": "example/work"})
	}))
	t.Cleanup(server.Close)
	t.Setenv("ONEMIND_HUB", server.URL)
	t.Setenv("ONEMIND_TOKEN", ownerTok)
	for _, step := range []struct{ command, want string }{
		{"status", "enabled: false (example/work)"},
		{"enable", "enabled: true (example/work)"},
		{"disable", "enabled: false (example/work)"},
	} {
		result := run(t, "", false, "connect", "github", "backup", step.command)
		if result.code != 0 || !strings.Contains(result.out, step.want) {
			t.Fatalf("%s: %+v", step.command, result)
		}
	}
}

func TestConnectProviderStatusAndDeviceInstructions(t *testing.T) {
	isolate(t)
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, request *http.Request) {
		w.Header().Set("Content-Type", "application/json")
		switch request.Method + " " + request.URL.Path {
		case "GET /v1/connectors/google-calendar":
			_, _ = w.Write([]byte(`{"connected":false,"unavailable_reason":"Google does not grant device access."}`))
		case "GET /v1/connectors/github":
			_, _ = w.Write([]byte(`{"connected":true,"last":{"created":2,"snapshot_path":"/Imports/github/example"}}`))
		case "POST /v1/connectors/google-drive/sync":
			if request.Header.Get("Idempotency-Key") == "" {
				t.Error("sync requires an idempotency key")
			}
			_, _ = w.Write([]byte(`{"connected":false,"authorization":{"user_code":"DEMO-CODE","verification_url":"https://www.google.com/device","retry_after_seconds":5}}`))
		default:
			t.Errorf("unexpected request %s %s", request.Method, request.URL.Path)
			http.NotFound(w, request)
		}
	}))
	t.Cleanup(server.Close)
	t.Setenv("ONEMIND_HUB", server.URL)
	t.Setenv("ONEMIND_TOKEN", ownerTok)

	cases := []struct {
		args []string
		want string
	}{
		{[]string{"google-calendar"}, "Google does not grant device access."},
		{[]string{"github", "--status"}, "2 new tasks. Private Files copy: /Imports/github/example"},
		{[]string{"google-drive", "--sync"}, "Open https://www.google.com/device and enter DEMO-CODE. Run onemind connect google-drive --sync in 5 seconds."},
	}
	for _, test := range cases {
		result := run(t, "", false, append([]string{"connect"}, test.args...)...)
		if result.code != 0 || !strings.Contains(result.out, test.want) {
			t.Fatalf("%v: %+v", test.args, result)
		}
	}
}
