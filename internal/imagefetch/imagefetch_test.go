// SPDX-License-Identifier: Apache-2.0

package imagefetch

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
	"strings"
	"sync"
	"testing"
	"time"

	"github.com/nats-io/nats-server/v2/server"
	"github.com/nats-io/nats.go"

	"github.com/onemindos/onemindos/internal/backup"
)

const ref = "docker.io/louislam/uptime-kuma@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"

func params(node string, images ...string) map[string]any {
	list := make([]any, len(images))
	for i, s := range images {
		list[i] = s
	}
	return map[string]any{"node_id": node, "app_id": "uptime-kuma", "arch": "arm64", "images": list}
}

func signer(t *testing.T) (func(id string, p map[string]any, key ed25519.PrivateKey) []byte, *backup.JobVerifier, ed25519.PrivateKey) {
	t.Helper()
	public, private, err := ed25519.GenerateKey(rand.Reader)
	if err != nil {
		t.Fatal(err)
	}
	der, _ := x509.MarshalPKIXPublicKey(public)
	root := t.TempDir()
	pub := filepath.Join(root, "job.pub")
	if err := os.WriteFile(pub, pem.EncodeToMemory(&pem.Block{Type: "PUBLIC KEY", Bytes: der}), 0o644); err != nil {
		t.Fatal(err)
	}
	now := time.Now().UTC()
	sign := func(id string, p map[string]any, key ed25519.PrivateKey) []byte {
		pc, _ := backup.CanonicalJSON(p)
		job := map[string]any{"schema": backup.JobSchema, "job_id": id, "action_id": "act-approved", "kind": Kind,
			"params": p, "params_sha256": fmt.Sprintf("sha256:%x", sha256.Sum256(pc)),
			"issued_at": now.Format(time.RFC3339), "expires_at": now.Add(30 * time.Minute).Format(time.RFC3339)}
		canon, _ := backup.CanonicalJSON(job)
		job["sig"] = base64.StdEncoding.EncodeToString(ed25519.Sign(key, canon))
		body, _ := json.Marshal(job)
		return body
	}
	return sign, &backup.JobVerifier{PubKeyFile: pub, DonePath: filepath.Join(root, "done.json"), Now: func() time.Time { return now }}, private
}

func TestDecodeRefusesWhatThisMachineMustNotRun(t *testing.T) {
	ok := func(p map[string]any) backup.Job {
		raw, _ := json.Marshal(p)
		return backup.Job{ID: "job_12345678", ActionID: "act", Kind: Kind, Params: raw}
	}
	if job, err := Decode(ok(params("pi5", ref)), "pi5", "arm64"); err != nil || job.Images[0] != ref {
		t.Fatalf("a valid job: %+v %v", job, err)
	}
	for name, c := range map[string]struct {
		j          backup.Job
		node, arch string
		want       string
	}{
		"other node":    {ok(params("hub1", ref)), "pi5", "arm64", "for machine"},
		"other cpu":     {ok(params("pi5", ref)), "pi5", "amd64", "this machine is amd64"},
		"a tag":         {ok(params("pi5", "docker.io/louislam/uptime-kuma:2")), "pi5", "arm64", "digest-pinned"},
		"a flag":        {ok(params("pi5", "--help@sha256:"+strings.Repeat("a", 64))), "pi5", "arm64", "digest-pinned"},
		"no images":     {ok(params("pi5")), "pi5", "arm64", "1 to 32"},
		"other kind":    {backup.Job{ActionID: "act", Kind: "update.apply", Params: ok(params("pi5", ref)).Params}, "pi5", "arm64", "approved"},
		"no approval":   {backup.Job{Kind: Kind, Params: ok(params("pi5", ref)).Params}, "pi5", "arm64", "approved"},
		"unknown field": {ok(map[string]any{"node_id": "pi5", "app_id": "a", "arch": "arm64", "images": []any{ref}, "x": 1}), "pi5", "arm64", "unknown field"},
	} {
		if _, err := Decode(c.j, c.node, c.arch); err == nil || !strings.Contains(err.Error(), c.want) {
			t.Errorf("%s: want an error with %q, got %v", name, c.want, err)
		}
	}
}

func TestSignedJobsPullAndReport(t *testing.T) {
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
	sign, verify, key := signer(t)
	_, stranger, _ := ed25519.GenerateKey(rand.Reader)

	var mu sync.Mutex
	var pulled []string
	pull := func(_ context.Context, r string) error {
		mu.Lock()
		defer mu.Unlock()
		pulled = append(pulled, r)
		return nil
	}
	results, _ := nc.SubscribeSync("onemind.node.pi5.jobresult.>")
	_ = nc.Flush()
	before := s.NumSubscriptions()
	ctx, cancel := context.WithCancel(context.Background())
	t.Cleanup(cancel)
	go func() {
		_ = Listen(ctx, nc, "pi5", "arm64", verify, pull, slog.New(slog.NewTextHandler(io.Discard, nil)))
	}()
	for deadline := time.Now().Add(5 * time.Second); s.NumSubscriptions() <= before; time.Sleep(10 * time.Millisecond) {
		if time.Now().After(deadline) { // the listener subscribes before the first job is sent
			t.Fatal("the listener did not subscribe")
		}
	}
	next := func() map[string]string {
		t.Helper()
		m, err := results.NextMsg(5 * time.Second)
		if err != nil {
			t.Fatal(err)
		}
		var v map[string]string
		_ = json.Unmarshal(m.Data, &v)
		return v
	}
	subject := "onemind.node.pi5.job." + Kind
	good := sign("job_good00001", params("pi5", ref), key)
	_ = nc.Publish(subject, sign("job_forged0001", params("pi5", ref), stranger)) // not the gateway's key: silence
	_ = nc.Publish(subject, good)
	if v := next(); v["job_id"] != "job_good00001" || v["state"] != "running" {
		t.Fatalf("first result %+v", v)
	}
	if v := next(); v["state"] != "succeeded" {
		t.Fatalf("second result %+v", v)
	}
	_ = nc.Publish(subject, good) // a replay is refused by the verifier
	_ = nc.Publish(subject, sign("job_other0001", params("hub1", ref), key))
	if v := next(); v["job_id"] != "job_other0001" || v["state"] != "failed" || v["reason"] != "bad_job" {
		t.Fatalf("wrong-node result %+v", v)
	}
	mu.Lock()
	defer mu.Unlock()
	if len(pulled) != 1 || pulled[0] != ref {
		t.Fatalf("pulled %v; only the one valid, unreplayed job may pull", pulled)
	}
}

func TestCrictlRunsTheFixedBinaryWithOneCheckedArgument(t *testing.T) {
	dir := t.TempDir()
	bin, log := filepath.Join(dir, "k3s"), filepath.Join(dir, "args")
	if err := os.WriteFile(bin, []byte("#!/bin/sh\necho \"$@\" > "+log+"\n"), 0o755); err != nil {
		t.Fatal(err)
	}
	if err := Crictl(bin, time.Minute)(context.Background(), ref); err != nil {
		t.Fatal(err)
	}
	if got, _ := os.ReadFile(log); strings.TrimSpace(string(got)) != "crictl pull "+ref {
		t.Fatalf("args %q", got)
	}
	if err := Crictl(bin, time.Minute)(context.Background(), "-x"); err == nil {
		t.Fatal("a reference that is not digest-pinned must not reach crictl")
	}
}
