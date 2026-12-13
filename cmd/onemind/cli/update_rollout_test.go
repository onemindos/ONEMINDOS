// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"bytes"
	"reflect"
	"strings"
	"testing"

	"github.com/onemindos/onemindos/internal/heartbeat"
	"github.com/onemindos/onemindos/internal/update"
)

// Staged rollout (founder 2026-12-06): `onemind update status` says whether the update reached this box's
// wave, and `update apply` files the install anyway, saying it runs ahead of the rollout.

func statusWith(t *testing.T, sr *heartbeat.StagedRollout, bucket *int) string {
	t.Helper()
	c, err := update.ParseConfig([]byte("channel = security\nurl = https://example.org/s\nstate_dir = " + t.TempDir() + "\n"))
	if err != nil {
		t.Fatal(err)
	}
	st, err := update.LoadStatus(c)
	if err != nil {
		t.Fatal(err)
	}
	v := "0.2.0"
	st.AvailableVersion, st.StagedRollout, st.RolloutBucket = &v, sr, bucket
	if err := st.Save(c); err != nil {
		t.Fatal(err)
	}
	var out bytes.Buffer
	if err := printStatus(c, false, &out); err != nil {
		t.Fatal(err)
	}
	return out.String()
}

func TestUpdateStatusShowsTheStagedRollout(t *testing.T) {
	if out := statusWith(t, nil, nil); strings.Contains(out, "rollout") {
		t.Fatalf("a release open to every box shows no rollout line:\n%s", out)
	}
	b := 36
	out := statusWith(t, &heartbeat.StagedRollout{Version: "0.2.0", Percent: 10, Waiting: true, Reason: "later wave"}, &b)
	for _, want := range []string{"rollout", "0.2.0 is rolling out to 10% of boxes", "later wave", "place in line: 37 of 100", "onemind update apply"} {
		if !strings.Contains(out, want) {
			t.Errorf("waiting: output lacks %q:\n%s", want, out)
		}
	}
	out = statusWith(t, &heartbeat.StagedRollout{Version: "0.2.0", Percent: 50}, &b)
	if !strings.Contains(out, "this box is in this wave") || strings.Contains(out, "update apply") {
		t.Errorf("in the wave:\n%s", out)
	}
	out = statusWith(t, &heartbeat.StagedRollout{Version: "0.2.0", Percent: 50, Paused: true, Waiting: true}, &b)
	if !strings.Contains(out, "paused by the publisher") {
		t.Errorf("paused:\n%s", out)
	}
}

func TestUpdateApplyAheadOfTheRolloutSaysSo(t *testing.T) {
	g := asOwner(t)
	g.wave = map[string]any{"version": "0.2.0", "percent": 10, "paused": false, "waiting": true}
	r := run(t, "", false, "update", "apply")
	if r.code != 0 || !strings.Contains(r.errOut, "later wave") || !strings.Contains(r.errOut, "ahead of the rollout") {
		t.Fatalf("apply %+v", r)
	}
	if acts := g.requests("POST", "/v1/actions"); len(acts) != 1 || obj(acts[0].body["params"])["version"] != "0.2.0" {
		t.Fatalf("the owner's explicit install must still be filed: %+v", acts)
	}
	g.wave["waiting"] = false
	if r := run(t, "", false, "update", "apply"); r.code != 0 || strings.Contains(r.errOut, "later wave") {
		t.Fatalf("in the wave: %+v", r)
	}
}

func TestUpdateRolloutStartSelectsExactNodes(t *testing.T) {
	g := asOwner(t)
	start := []string{"update", "rollouts", "start", "--target-version", "0.2.0"}
	for _, flags := range [][]string{
		{"--node", "n3", "--node", "n1"},
		{"--node", "n1", "--node", "n3"},
		{"--node", "n2"},
		nil,
	} {
		if result := run(t, "", false, append(append([]string{}, start...), flags...)...); result.code != 0 {
			t.Fatal(result)
		}
	}
	actions := g.requests("POST", "/v1/actions")
	if len(actions) != 4 {
		t.Fatalf("got %d rollout requests", len(actions))
	}
	for i, want := range [][]any{{"n1", "n3"}, {"n1", "n3"}, {"n2"}, nil} {
		if got := list(obj(actions[i].body["params"])["node_ids"]); !reflect.DeepEqual(got, want) {
			t.Fatalf("request %d selected %v, want %v", i, got, want)
		}
	}
	if actions[0].body["idempotency_key"] != actions[1].body["idempotency_key"] ||
		actions[0].body["idempotency_key"] == actions[2].body["idempotency_key"] ||
		actions[0].body["idempotency_key"] == actions[3].body["idempotency_key"] {
		t.Fatal("rollout request key does not bind the canonical selection")
	}
}
