// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
)

func positionHub(t *testing.T, body map[string]any, got *[]string) {
	t.Helper()
	isolate(t)
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		*got = append(*got, r.Method+" "+r.URL.Path)
		jsonOut(w, 200, body)
	}))
	t.Cleanup(srv.Close)
	t.Setenv("ONEMIND_HUB", srv.URL)
	t.Setenv("ONEMIND_TOKEN", ownerTok)
}

func TestSystemPositionPrintsAFixAndOnlyReads(t *testing.T) {
	var got []string
	positionHub(t, map[string]any{"present": true, "receiver": "/dev/ttyACM0", "fix": "3d", "latitude": 40.710236667, "longitude": -74.006946667,
		"altitude_m": 12.4, "accuracy_m": 4.2, "time": "2026-12-02T14:00:06.000Z", "satellites_used": 2.0, "satellites_seen": 3.0}, &got)
	r := run(t, "", false, "system", "position")
	if r.code != 0 || !strings.Contains(r.out, "3d fix from /dev/ttyACM0") || !strings.Contains(r.out, "Latitude   40.710237") ||
		!strings.Contains(r.out, "Longitude  -74.006947") || !strings.Contains(r.out, "Altitude   12.4 m") || !strings.Contains(r.out, "2 in use, 3 in view") {
		t.Fatalf("%+v", r)
	}
	if len(got) != 1 || got[0] != "GET /v1/system/position" {
		t.Fatalf("asked %v: position is one read", got)
	}
}

func TestSystemPositionSaysWhenThereIsNoReceiverOrNoFix(t *testing.T) {
	var got []string
	positionHub(t, map[string]any{"present": false, "fix": "none"}, &got)
	if r := run(t, "", false, "system", "position"); r.code != 0 || !strings.Contains(r.out, "No GNSS receiver on this box") || strings.Contains(r.out, "Latitude") {
		t.Fatalf("%+v", r)
	}
	positionHub(t, map[string]any{"present": true, "receiver": "/dev/ttyACM0", "fix": "none", "satellites_used": 0.0}, &got)
	if r := run(t, "", false, "system", "position"); r.code != 0 || !strings.Contains(r.out, "no fix yet") || strings.Contains(r.out, "Latitude") {
		t.Fatalf("%+v", r)
	}
}
