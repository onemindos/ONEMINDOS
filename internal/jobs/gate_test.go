// SPDX-License-Identifier: Apache-2.0

package jobs

import (
	"encoding/json"
	"io"
	"log/slog"
	"path/filepath"
	"sync"
	"testing"
	"time"

	"github.com/nats-io/nats-server/v2/server"
	"github.com/nats-io/nats.go"

	"github.com/onemindos/onemindos/internal/backup"
)

// fakeNotes answers onemind.node.<id>.policyget the way the hub's direct get of ONEMIND_POLICY does:
// the newest note, or a 404 status when the hub holds none for this machine.
type fakeNotes struct {
	mu   sync.Mutex
	note []byte
	sub  *nats.Subscription
}

func (f *fakeNotes) set(b []byte) { f.mu.Lock(); f.note = b; f.mu.Unlock() }

func startNotes(t *testing.T, node string) (*nats.Conn, *fakeNotes) {
	t.Helper()
	s, err := server.NewServer(&server.Options{Host: "127.0.0.1", Port: -1, NoLog: true})
	if err != nil {
		t.Fatal(err)
	}
	go s.Start()
	t.Cleanup(s.Shutdown)
	if !s.ReadyForConnections(5 * time.Second) {
		t.Fatal("NATS did not start")
	}
	nc, err := nats.Connect(s.ClientURL())
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(nc.Close)
	f := &fakeNotes{}
	f.sub, err = nc.Subscribe(PolicyGetSubject(node), func(m *nats.Msg) {
		f.mu.Lock()
		body := f.note
		f.mu.Unlock()
		out := nats.NewMsg(m.Reply)
		if body == nil {
			out.Header.Set("Status", "404")
		} else {
			out.Data = body
		}
		_ = nc.PublishMsg(out)
	})
	if err != nil {
		t.Fatal(err)
	}
	return nc, f
}

// D-029 N7 on a machine: the newest note from the hub wins, a stop and an older epoch are refused, and
// once the hub is gone the note on disk keeps refusing them (also after a restart), while a job that
// actuates something is refused because the note cannot be read fresh.
func TestGateEnforcesTheSnapshotOnlineAndOffline(t *testing.T) {
	nc, notes := startNotes(t, "n1")
	dir := t.TempDir()
	s, pub, err := newTestSigner(dir)
	if err != nil {
		t.Fatal(err)
	}
	now := time.Now()
	quiet := slog.New(slog.NewTextHandler(io.Discard, nil))
	path := filepath.Join(dir, "policy.json")
	g := &Gate{NC: nc, NodeID: "n1", Log: quiet, Timeout: 500 * time.Millisecond,
		Store: &PolicyStore{Path: path, NodeID: "n1", PubKeyFile: pub}}
	job := func(kind string, epoch uint64) backup.Job {
		return backup.Job{ID: "job_x", Kind: kind, KeyID: s.Kid, PolicyEpoch: epoch}
	}
	expect := func(g *Gate, j backup.Job, want string) {
		t.Helper()
		code, err := g.Admit(j)
		if code != want || (want == "") != (err == nil) {
			t.Errorf("%s epoch %d: code %q err %v, want %q", j.Kind, j.PolicyEpoch, code, err, want)
		}
	}

	// No note on the hub yet and none on disk: nothing that actuates runs; other jobs do.
	expect(g, job("relay.set", 1), "no_policy")
	expect(g, job("update.apply", 1), "")

	// The owner pressed Stop: epoch 2 with the motion lockout on.
	notes.set(s.Policy("n1", 2, true, false, nil, nil, now))
	expect(g, job("relay.set", 2), "stopped")
	expect(g, job("update.apply", 1), "stale_epoch") // signed before the stop
	expect(g, job("update.apply", 2), "")

	// An older note from the hub never replaces the newer one held.
	notes.set(s.Policy("n1", 1, false, false, nil, nil, now))
	expect(g, job("update.apply", 1), "stale_epoch")

	// The hub goes away: the note on disk still holds, and an actuating job is refused outright.
	_ = notes.sub.Unsubscribe()
	expect(g, job("update.apply", 1), "stale_epoch")
	expect(g, job("relay.set", 2), "policy_unreachable")
	expect(g, job("update.apply", 2), "")

	// A power cut: a new gate with no bus at all reads the note from disk and keeps the stop.
	offline := &Gate{NodeID: "n1", Log: quiet, Store: &PolicyStore{Path: path, NodeID: "n1", PubKeyFile: pub}}
	expect(offline, job("update.apply", 1), "stale_epoch")
	expect(offline, job("relay.set", 9), "policy_unreachable")
	if p := offline.Store.Current(); p == nil || p.Epoch != 2 || !p.Stop.MotionLockout {
		t.Fatalf("note after restart: %+v", p)
	}
}

// A revoked key or a kind not allowed is refused, and through a listener's verifier the refusal is a
// verified job: recorded (never retried) and reported failed on its jobresult subject with the code.
func TestGateThroughTheVerifierReportsTheRefusal(t *testing.T) {
	nc, notes := startNotes(t, "n1")
	dir := t.TempDir()
	s, pub, err := newTestSigner(dir)
	if err != nil {
		t.Fatal(err)
	}
	now := time.Now()
	notes.set(s.Policy("n1", 3, false, false, []string{"job-00000000deadbeef"}, []string{"update.apply"}, now))
	g := &Gate{NC: nc, NodeID: "n1", Log: slog.New(slog.NewTextHandler(io.Discard, nil)),
		Store: &PolicyStore{Path: filepath.Join(dir, "policy.json"), NodeID: "n1", PubKeyFile: pub}}
	v := backup.NewNodeJobVerifier("n1", pub, filepath.Join(dir, "jobs.json"))
	v.Admit = g.Admit

	results := make(chan map[string]string, 4)
	if _, err := nc.Subscribe("onemind.node.n1.jobresult.*", func(m *nats.Msg) {
		var r map[string]string
		_ = json.Unmarshal(m.Data, &r)
		results <- r
	}); err != nil {
		t.Fatal(err)
	}
	body, id := s.Job("n1", "image.fetch", nil, 3, now, nil)
	j, err := v.Verify(body)
	if !ReportRefusal(nc, "n1", j, err) || j.ID != id {
		t.Fatalf("not a reported refusal: %+v %v", j, err)
	}
	select {
	case r := <-results:
		if r["job_id"] != id || r["state"] != "failed" || r["reason"] != "kind_not_allowed" {
			t.Fatalf("result %v", r)
		}
	case <-time.After(5 * time.Second):
		t.Fatal("no jobresult")
	}
	if _, err := v.Verify(body); err == nil || ReportRefusal(nc, "n1", backup.Job{}, err) {
		t.Fatalf("a refused job came back: %v", err) // recorded: a replay, not a second refusal
	}
	if ok, _ := v.Verify(func() []byte { b, _ := s.Job("n1", "update.apply", nil, 3, now, nil); return b }()); ok.ID == "" {
		t.Fatal("an allowed job was refused")
	}
	revoked := &Policy{Epoch: 3, RevokedKids: []string{s.Kid}}
	if code := revoked.Check(backup.Job{Kind: "update.apply", KeyID: s.Kid, PolicyEpoch: 3}); code != "revoked_key" {
		t.Fatalf("revoked key: %q", code)
	}
}
