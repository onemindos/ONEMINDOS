// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
)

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
