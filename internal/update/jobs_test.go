// SPDX-License-Identifier: Apache-2.0

package update

import (
	"context"
	"crypto/ed25519"
	"crypto/rand"
	"crypto/sha256"
	"crypto/x509"
	"encoding/base64"
	"encoding/json"
	"encoding/pem"
	"fmt"
	"io"
	"log/slog"
	"os"
	"path/filepath"
	"testing"
	"time"

	"github.com/nats-io/nats-server/v2/server"
	"github.com/nats-io/nats.go"

	"github.com/onemindos/onemindos/internal/backup"
)

func TestSignedUpdateJobs(t *testing.T) {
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

	public, private, err := ed25519.GenerateKey(rand.Reader)
	if err != nil {
		t.Fatal(err)
	}
	der, err := x509.MarshalPKIXPublicKey(public)
	if err != nil {
		t.Fatal(err)
	}
	root := t.TempDir()
	pub, done := filepath.Join(root, "job.pub"), filepath.Join(root, "done.json")
	if err := os.WriteFile(pub, pem.EncodeToMemory(&pem.Block{Type: "PUBLIC KEY", Bytes: der}), 0o644); err != nil {
		t.Fatal(err)
	}
	now := time.Now().UTC()
	// D-029: the listener's verifier is a machine's (onemind.job/v2 for n1 only, pinned kid, epoch mark).
	verify := backup.NewNodeJobVerifier("n1", pub, done)
	verify.Now = func() time.Time { return now }
	v1 := false
	signed := func(id, node, version string, issued time.Time, automatic ...bool) []byte {
		t.Helper()
		params := map[string]any{"node_id": node, "rollout_id": "rol_01234567890123456789012345", "version": version}
		kind, actionID := "update.apply", "approved"
		if len(automatic) > 0 {
			kind, actionID = "update.auto", ""
			delete(params, "rollout_id")
			params["channel"] = "security"
		}
		p, err := backup.CanonicalJSON(params)
		if err != nil {
			t.Fatal(err)
		}
		job := map[string]any{"schema": backup.JobSchema, "job_id": id, "action_id": actionID, "kind": kind,
			"params": params, "params_sha256": fmt.Sprintf("sha256:%x", sha256.Sum256(p)),
			"issued_at": issued.Format(time.RFC3339), "expires_at": issued.Add(time.Minute).Format(time.RFC3339)}
		if !v1 {
			job["schema"], job["aud"], job["kid"], job["policy_epoch"] = backup.JobSchemaV2, "node:"+node, backup.JobKeyID(public), json.Number("1")
		}
		canon, err := backup.CanonicalJSON(job)
		if err != nil {
			t.Fatal(err)
		}
		job["sig"] = base64.StdEncoding.EncodeToString(ed25519.Sign(private, canon))
		body, err := json.Marshal(job)
		if err != nil {
			t.Fatal(err)
		}
		return body
	}

	ctx, stop := context.WithTimeout(context.Background(), 5*time.Second)
	defer stop()
	calls := make(chan string, 8)
	finished := make(chan error, 1)
	go func() {
		finished <- listenJobs(ctx, nc, "n1", verify, func(_ context.Context, version string) (*Result, error) {
			calls <- version
			return &Result{}, nil
		}, func(_ context.Context, version, channel string, until time.Time) (*Result, error) {
			if channel != "security" || !until.Equal(now.Add(time.Minute).Truncate(time.Second)) {
				t.Error("automatic job lost its signed channel or deadline")
			}
			calls <- "auto:" + version
			return &Result{}, nil
		}, slog.New(slog.NewTextHandler(io.Discard, nil)))
	}()
	for nc.NumSubscriptions() != 1 && ctx.Err() == nil {
		time.Sleep(time.Millisecond)
	}
	if err := nc.FlushWithContext(ctx); err != nil {
		t.Fatal(err)
	}
	valid := signed("job_accepted0001", "n1", "1.2.3", now)
	v1 = true
	unaddressed := signed("job_version1001", "n1", "9.0.0", now) // a v1 job names no machine: refused
	v1 = false
	for _, body := range [][]byte{unaddressed, []byte(`{"kind":"update.apply"}`), signed("job_foreign0001", "n2", "9.0.0", now),
		signed("job_expired0001", "n1", "9.0.0", now.Add(-time.Hour)), valid, valid,
		signed("job_accepted0002", "n1", "1.2.4", now),
		signed("job_auto000003", "n1", "1.2.5", now, true)} {
		if err := nc.Publish("onemind.node.n1.job.update.apply", body); err != nil {
			t.Fatal(err)
		}
	}
	for _, want := range []string{"1.2.3", "1.2.4", "auto:1.2.5"} {
		select {
		case got := <-calls:
			if got != want {
				t.Fatalf("applied unexpected version %q; wanted %q", got, want)
			}
		case <-ctx.Done():
			t.Fatalf("never applied %q", want)
		}
	}
	stop()
	<-finished
	restarted := backup.NewNodeJobVerifier("n1", pub, done)
	restarted.Now = verify.Now
	if _, err := restarted.Verify(valid); err == nil {
		t.Fatal("accepted a replay after listener restart")
	}
}
