// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"io"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
)

func checkHub(t *testing.T, answer map[string]any, got *[]string) {
	t.Helper()
	isolate(t)
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		b, _ := io.ReadAll(r.Body)
		*got = append(*got, r.Method+" "+r.URL.Path+" "+string(b))
		jsonOut(w, 200, answer)
	}))
	t.Cleanup(srv.Close)
	t.Setenv("ONEMIND_HUB", srv.URL)
	t.Setenv("ONEMIND_TOKEN", ownerTok)
}

func TestNetworkCheckShowsHopsAndLoss(t *testing.T) {
	var got []string
	checkHub(t, map[string]any{"target": "example.com", "ok": true, "hops": []map[string]any{
		{"n": 1, "host": "192.0.2.1", "loss_pct": 0, "sent": 10, "avg_ms": 1.1, "worst_ms": 2.0},
		{"n": 2, "host": "???", "loss_pct": 100, "sent": 10},
		{"n": 3, "host": "198.51.100.7", "loss_pct": 10, "sent": 10, "avg_ms": 9.9, "worst_ms": 12.4}}}, &got)
	r := run(t, "", false, "network", "check", "example.com")
	if r.code != 0 || len(got) != 1 || got[0] != `POST /v1/network/check {"target":"example.com"}` {
		t.Fatalf("%+v %v", r, got)
	}
	for _, want := range []string{"HOP", "192.0.2.1", "no answer", "10%", "9.9 ms"} {
		if !strings.Contains(r.out, want) {
			t.Fatalf("missing %q in\n%s", want, r.out)
		}
	}
	if d := run(t, "", false, "network", "check"); d.code != 0 || got[len(got)-1] != "POST /v1/network/check {}" {
		t.Fatalf("no target sends none (the gateway picks 1.1.1.1): %+v %v", d, got)
	}
}

func TestNetworkCheckSaysPlainlyWhenThereIsNoNetwork(t *testing.T) {
	var got []string
	checkHub(t, map[string]any{"target": "1.1.1.1", "ok": false, "problem": "no_network", "hops": []any{},
		"message": "The box has no network route right now. Check the cable or Wi-Fi, then try again."}, &got)
	r := run(t, "", false, "network", "check")
	if r.code == 0 || !strings.Contains(r.out+r.errOut, "no network route right now") {
		t.Fatalf("a failed probe is a non-zero exit with its sentence: %+v", r)
	}
	if j := run(t, "", false, "--json", "network", "check"); j.code == 0 || !strings.Contains(j.out, `"problem": "no_network"`) {
		t.Fatalf("--json prints the report and still fails: %+v", j)
	}
}
