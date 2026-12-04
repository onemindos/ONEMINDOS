// SPDX-License-Identifier: Apache-2.0

package leaf

import (
	"context"
	"encoding/json"
	"errors"
	"os"
	"path/filepath"
	"testing"
	"time"

	"github.com/nats-io/nats.go"
	"github.com/nats-io/nats.go/jetstream"
)

// D-029 N7 over a real leaf link: the hub keeps each machine's newest stop note in ONEMIND_POLICY
// (testdata/policy-stream.golden.json, as core/onemind_core/fabric_policy.py makes it), and with the
// accounts the gateway writes (hub-accounts-jetstream.golden.conf) a machine reads its own note, and
// only its own, as onemind.node.<id>.policyget through its leaf (internal/jobs Gate). A hub with no
// note for the machine answers 404.
func TestEachMachineReadsOnlyItsOwnStopNoteThroughItsLeaf(t *testing.T) {
	t.Parallel()
	l := newSourcingLab(t)
	ctx, cancel := context.WithTimeout(context.Background(), 2*time.Minute)
	defer cancel()

	raw, err := os.ReadFile(filepath.Join("testdata", "policy-stream.golden.json"))
	if err != nil {
		t.Fatal(err)
	}
	var cfg jetstream.StreamConfig
	if err := json.Unmarshal(raw, &cfg); err != nil {
		t.Fatal(err)
	}
	hub := connectJS(t, l.hubURL) // the gateway: loopback, the hub account
	if _, err := hub.CreateOrUpdateStream(ctx, cfg); err != nil {
		t.Fatalf("create %s: %v", cfg.Name, err)
	}
	ask := func(url, subject string) (*nats.Msg, error) {
		nc, err := dialLeaf(url, nats.Timeout(5*time.Second))
		if err != nil {
			t.Fatal(err)
		}
		defer nc.Close()
		return nc.Request(subject, nil, 3*time.Second)
	}

	// No note yet: the hub answers 404, which the machine treats as "none yet".
	waitUntil(t, 30*time.Second, "node A's policyget answers 404 before any note", func() bool {
		m, err := ask(l.leafA, "onemind.node.aaa111.policyget")
		return err == nil && m.Header.Get("Status") == "404"
	})
	for _, n := range []struct{ node, note string }{{"aaa111", `{"epoch":1,"for":"a"}`}, {"aaa111", `{"epoch":2,"for":"a"}`}, {"bbb222", `{"epoch":2,"for":"b"}`}} {
		if _, err := hub.Publish(ctx, "onemind.node."+n.node+".policy", []byte(n.note)); err != nil {
			t.Fatal(err)
		}
	}
	// Each machine gets the newest note for itself.
	if m, err := ask(l.leafA, "onemind.node.aaa111.policyget"); err != nil || string(m.Data) != `{"epoch":2,"for":"a"}` {
		t.Fatalf("node A's note: %v %+v", err, m)
	}
	if m, err := ask(l.leafB, "onemind.node.bbb222.policyget"); err != nil || string(m.Data) != `{"epoch":2,"for":"b"}` {
		t.Fatalf("node B's note: %v %+v", err, m)
	}
	// Machine A cannot read B's note: its account imports no such service.
	if _, err := ask(l.leafA, "onemind.node.bbb222.policyget"); !errors.Is(err, nats.ErrNoResponders) && !errors.Is(err, nats.ErrTimeout) {
		t.Fatalf("node A read node B's note: %v", err)
	}
	// Nor reach the stream any other way through the JetStream API.
	if _, err := ask(l.leafA, "$JS.API.DIRECT.GET.ONEMIND_POLICY.onemind.node.bbb222.policy"); !errors.Is(err, nats.ErrNoResponders) && !errors.Is(err, nats.ErrTimeout) {
		t.Fatalf("node A used the direct get API: %v", err)
	}
}
