// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"encoding/json"
	"io"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

const takCA = "-----BEGIN CERTIFICATE-----\nMIIB\n-----END CERTIFICATE-----\n"

// takHub answers like core/onemind_core/routers/tak.py and records each call with its JSON body.
func takHub(t *testing.T, got *[]map[string]any) {
	t.Helper()
	isolate(t)
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Header.Get("Authorization") != "Bearer "+ownerTok {
			jsonOut(w, 401, map[string]string{"error": "unauthenticated", "message": "no"})
			return
		}
		raw, _ := io.ReadAll(r.Body)
		var body map[string]any
		_ = json.Unmarshal(raw, &body)
		*got = append(*got, map[string]any{"call": r.Method + " " + r.URL.Path, "body": body})
		view := map[string]any{"enabled": true, "state": "connected", "markers": 2, "share": []any{"machine.m1"}, "share_box": true,
			"server":      map[string]any{"host": "tak.example.org", "port": 8089},
			"client_cert": map[string]any{"subject": "CN=onemind-home", "source": "box_ca", "not_after": "2027-11-11T22:00:00Z"},
			"counters":    map[string]any{"sent": 12, "received": 30, "refused": 1, "tasking_ignored": 2}}
		switch {
		case r.Method == http.MethodGet && r.URL.Path == "/v1/tak/bridge":
			jsonOut(w, 200, view)
		case r.Method == http.MethodPut && r.URL.Path == "/v1/tak/bridge":
			jsonOut(w, 202, map[string]any{"id": "act-tak-1", "type": "tak.bridge.connect", "state": "awaiting_approval"})
		case r.Method == http.MethodDelete && r.URL.Path == "/v1/tak/bridge":
			jsonOut(w, 200, map[string]any{"enabled": false, "state": "off"})
		case r.Method == http.MethodPost && r.URL.Path == "/v1/tak/bridge/certificate":
			jsonOut(w, 200, map[string]any{"subject": "CN=onemind-home", "issuer": "CN=OneMind box CA", "source": body["source"],
				"sha256": "sha256:ab", "not_after": "2027-11-11T22:00:00Z"})
		case r.Method == http.MethodPost && r.URL.Path == "/v1/tak/bridge/enroll":
			jsonOut(w, 202, map[string]any{"id": "act-tak-2", "type": "tak.cert.enroll", "state": "awaiting_approval"})
		case r.Method == http.MethodGet && r.URL.Path == "/v1/tak/markers":
			jsonOut(w, 200, map[string]any{"markers": []any{map[string]any{"callsign": "HAWK\x1b[31m", "type": "a-f-G-U-C",
				"lat": 38.8977, "lon": -77.0365, "time": "2026-11-11T22:00:00.000Z", "stale": "2026-11-11T22:06:00.000Z"}}})
		default:
			jsonOut(w, 404, map[string]string{"error": "not_found", "message": "no"})
		}
	}))
	t.Cleanup(srv.Close)
	t.Setenv("ONEMIND_HUB", srv.URL)
	t.Setenv("ONEMIND_TOKEN", ownerTok)
}

func takFile(t *testing.T, name, content string) string {
	t.Helper()
	p := filepath.Join(t.TempDir(), name)
	if err := os.WriteFile(p, []byte(content), 0o600); err != nil {
		t.Fatal(err)
	}
	return p
}

func TestTakBridgeConnectOnlyFilesARequest(t *testing.T) {
	var got []map[string]any
	takHub(t, &got)
	ca := takFile(t, "ca.pem", takCA)
	r := run(t, "", false, "tak", "bridge", "connect", "--host", "tak.example.org", "--ca", ca,
		"--share", "machine.m1", "--share", "camera.c2", "--share-box", "--callsign", "HOME")
	if r.code != 0 || !strings.Contains(r.out, "act-tak-1") || !strings.Contains(r.out, "Nothing connects until an owner approves") {
		t.Fatalf("%+v", r)
	}
	if len(got) != 1 || got[0]["call"] != "PUT /v1/tak/bridge" {
		t.Fatalf("calls %v", got)
	}
	b := got[0]["body"].(map[string]any)
	if b["host"] != "tak.example.org" || b["port"] != float64(8089) || b["server_ca_pem"] != takCA || b["share_box"] != true ||
		b["callsign"] != "HOME" || b["verify_hostname"] != true || len(b["share"].([]any)) != 2 {
		t.Fatalf("body %v", b)
	}
	for _, c := range got {
		if strings.Contains(c["call"].(string), "approve") {
			t.Fatal("the CLI never approves")
		}
	}
	if r := run(t, "", false, "tak", "bridge", "connect", "--host", "x"); r.code != ExitUsage {
		t.Fatalf("missing --ca: %+v", r)
	}
}

func TestTakBridgeStatusOffAndMarkers(t *testing.T) {
	var got []map[string]any
	takHub(t, &got)
	r := run(t, "", false, "tak", "bridge", "status")
	for _, want := range []string{"connected", "tak.example.org:8089", "this box, machine.m1", "CN=onemind-home", "tasking ignored 2"} {
		if r.code != 0 || !strings.Contains(r.out, want) {
			t.Fatalf("want %q in %+v", want, r)
		}
	}
	if r := run(t, "", false, "tak", "bridge", "off"); r.code != 0 || !strings.Contains(r.out, "off") {
		t.Fatalf("%+v", r)
	}
	r = run(t, "", false, "tak", "markers")
	if r.code != 0 || !strings.Contains(r.out, "HAWK") || !strings.Contains(r.out, "38.8977,-77.0365") || strings.Contains(r.out, "\x1b") {
		t.Fatalf("%+v", r)
	}
	if r := run(t, "", false, "--json", "tak", "markers"); r.code != 0 || !strings.Contains(r.out, `"markers"`) {
		t.Fatalf("%+v", r)
	}
}

func TestTakBridgeCertAndEnrollKeepThePasswordOffTheCommandLine(t *testing.T) {
	var got []map[string]any
	takHub(t, &got)
	if r := run(t, "", false, "tak", "bridge", "cert", "--box-ca"); r.code != 0 || !strings.Contains(r.out, "box_ca") {
		t.Fatalf("%+v", r)
	}
	p12 := takFile(t, "box.p12", "\x30\x82binary")
	if r := run(t, "atakatak\n", false, "tak", "bridge", "cert", "--p12", p12, "--password-stdin"); r.code != 0 {
		t.Fatalf("%+v", r)
	}
	b := got[1]["body"].(map[string]any)
	if b["source"] != "p12" || b["password"] != "atakatak" || b["p12_base64"] != "MIJiaW5hcnk=" {
		t.Fatalf("body %v", b)
	}
	if r := run(t, "", false, "tak", "bridge", "cert"); r.code != ExitUsage {
		t.Fatalf("no source: %+v", r)
	}
	ca := takFile(t, "ca.pem", takCA)
	r := run(t, "s3cret\n", false, "tak", "bridge", "enroll", "--host", "tak.example.org", "--user", "zeus", "--ca", ca)
	if r.code != 0 || !strings.Contains(r.out, "act-tak-2") {
		t.Fatalf("%+v", r)
	}
	b = got[len(got)-1]["body"].(map[string]any)
	if b["password"] != "s3cret" || b["username"] != "zeus" || b["port"] != float64(8446) {
		t.Fatalf("body %v", b)
	}
	if r := run(t, "", false, "tak", "bridge", "enroll", "--host", "h", "--user", "u", "--ca", ca); r.code != ExitUsage {
		t.Fatalf("no password on stdin: %+v", r)
	}
}
