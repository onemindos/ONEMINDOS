// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
)

func terminalHub(t *testing.T, available bool, got *[]string) {
	t.Helper()
	isolate(t)
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		*got = append(*got, r.Method+" "+r.URL.Path)
		switch {
		case r.Method == http.MethodGet && r.URL.Path == "/v1/terminal":
			msg := any(nil)
			if !available {
				msg = "This gateway has no box terminal service (onemind-terminal.socket).\x1b[31m"
			}
			jsonOut(w, 200, map[string]any{"available": available, "message": msg, "user": "admin", "idle_timeout_s": 900,
				"open_sessions": 1, "max_sessions": 4, "cli_hint": "onemind login"})
		case r.Method == http.MethodPost && r.URL.Path == "/v1/terminal/sessions":
			jsonOut(w, 403, map[string]string{"error": "permission_denied", "reason": "session_required",
				"message": "A terminal opens only from a signed-in browser session, never with an API token."})
		default:
			jsonOut(w, 404, map[string]string{"error": "not_found", "message": "no"})
		}
	}))
	t.Cleanup(srv.Close)
	t.Setenv("ONEMIND_HUB", srv.URL)
	t.Setenv("ONEMIND_TOKEN", ownerTok)
}

func TestTerminalStatusSaysWhyNotAndHowToOpen(t *testing.T) {
	var got []string
	terminalHub(t, true, &got)
	r := run(t, "", false, "terminal", "status")
	if r.code != 0 || !strings.Contains(r.out, "available, as admin. 1 of 4 sessions open; closes after 15 idle minutes") ||
		!strings.Contains(r.out, "Apps > Terminal") {
		t.Fatalf("status: %d %q %q", r.code, r.out, r.errOut)
	}
	terminalHub(t, false, &got)
	r = run(t, "", false, "terminal", "status")
	if r.code != 0 || !strings.Contains(r.out, "unavailable. This gateway has no box terminal service") || strings.Contains(r.out, "\x1b") {
		t.Fatalf("unavailable: %d %q", r.code, r.out)
	}
	if r := run(t, "", false, "--json", "terminal", "status"); r.code != 0 || !strings.Contains(r.out, `"available": false`) {
		t.Fatalf("json: %q", r.out)
	}
}

// A token never gets a shell ticket: the gateway's refusal reaches the person as it is.
func TestTerminalTicketShowsTheGatewayRefusal(t *testing.T) {
	var got []string
	terminalHub(t, true, &got)
	r := run(t, "", false, "terminal", "ticket")
	if r.code == 0 || !strings.Contains(r.errOut, "signed-in browser session") {
		t.Fatalf("ticket: %d %q %q", r.code, r.out, r.errOut)
	}
	if got[len(got)-1] != "POST /v1/terminal/sessions" {
		t.Fatalf("calls %v", got)
	}
}
