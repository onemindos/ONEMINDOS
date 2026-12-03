// SPDX-License-Identifier: Apache-2.0

package nodebackup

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
	"net/http"
	"net/http/httptest"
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

func params(units ...string) map[string]any {
	return map[string]any{"reason": "scheduled", "run_id": "run_20261202T100000Z_ab12cd.pi5",
		"apps":  []any{map[string]any{"id": "immich", "volumes": []any{map[string]any{"namespace": "app-immich", "claim": "data", "volume": "pvc-1"}}}},
		"units": toAny(units)}
}

func toAny(s []string) []any {
	out := make([]any, len(s))
	for i, v := range s {
		out[i] = v
	}
	return out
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
		job := map[string]any{"schema": backup.JobSchema, "job_id": id, "action_id": nil, "kind": Kind,
			"params": p, "params_sha256": fmt.Sprintf("sha256:%x", sha256.Sum256(pc)),
			"issued_at": now.Format(time.RFC3339), "expires_at": now.Add(30 * time.Minute).Format(time.RFC3339)}
		canon, _ := backup.CanonicalJSON(job)
		job["sig"] = base64.StdEncoding.EncodeToString(ed25519.Sign(key, canon))
		body, _ := json.Marshal(job)
		return body
	}
	return sign, &backup.JobVerifier{PubKeyFile: pub, DonePath: filepath.Join(root, "done.json"), Now: func() time.Time { return now }}, private
}

func TestDecodeAcceptsOnlyAnAppRun(t *testing.T) {
	job := func(kind string, p map[string]any) backup.Job {
		raw, _ := json.Marshal(p)
		return backup.Job{ID: "job_12345678", Kind: kind, Params: raw}
	}
	if p, err := Decode(job(Kind, params("app:immich"))); err != nil || p.Units[0] != "app:immich" {
		t.Fatalf("a valid job: %+v %v", p, err)
	}
	noApps := params("app:immich")
	noApps["apps"] = []any{}
	extra := params("app:immich")
	extra["target_id"] = "dst_x"
	for name, c := range map[string]struct {
		j    backup.Job
		want string
	}{
		"system unit":   {job(Kind, params("system")), "not an app unit"},
		"k3s unit":      {job(Kind, params("app:immich", "k3s")), "not an app unit"},
		"no units":      {job(Kind, params()), "units must name"},
		"no apps":       {job(Kind, noApps), "1 to"},
		"another kind":  {job("backup.restore", params("app:immich")), "not a backup.run"},
		"unknown field": {job(Kind, extra), "unknown field"},
	} {
		if _, err := Decode(c.j); err == nil || !strings.Contains(err.Error(), c.want) {
			t.Errorf("%s: want an error with %q, got %v", name, c.want, err)
		}
	}
}

func TestSignedJobsAreForwardedOnceAndReported(t *testing.T) {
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
	var forwarded [][]byte
	forward := func(_ context.Context, body []byte) (string, error) {
		mu.Lock()
		defer mu.Unlock()
		forwarded = append(forwarded, body)
		return "succeeded", nil
	}
	results, _ := nc.SubscribeSync("onemind.node.pi5.jobresult.>")
	_ = nc.Flush()
	before := s.NumSubscriptions()
	ctx, cancel := context.WithCancel(context.Background())
	t.Cleanup(cancel)
	go func() { _ = Listen(ctx, nc, "pi5", verify, forward, slog.New(slog.NewTextHandler(io.Discard, nil))) }()
	for deadline := time.Now().Add(5 * time.Second); s.NumSubscriptions() <= before; time.Sleep(10 * time.Millisecond) {
		if time.Now().After(deadline) {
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
	good := sign("job_good00001", params("app:immich"), key)
	_ = nc.Publish(subject, sign("job_forged0001", params("app:immich"), stranger)) // not the gateway's key: silence
	_ = nc.Publish(subject, good)
	if v := next(); v["job_id"] != "job_good00001" || v["state"] != "running" {
		t.Fatalf("first result %+v", v)
	}
	if v := next(); v["state"] != "succeeded" {
		t.Fatalf("second result %+v", v)
	}
	_ = nc.Publish(subject, good) // a replay is refused by the verifier
	_ = nc.Publish(subject, sign("job_system0001", params("system"), key))
	if v := next(); v["job_id"] != "job_system0001" || v["state"] != "failed" || v["reason"] != "bad_job" {
		t.Fatalf("system-unit result %+v", v)
	}
	mu.Lock()
	defer mu.Unlock()
	if len(forwarded) != 1 || string(forwarded[0]) != string(good) {
		t.Fatalf("forwarded %d jobs; only the one valid, unreplayed job, byte for byte, may reach the agent", len(forwarded))
	}
}

func TestLoopbackPostsTheEnvelopeAndReadsTheState(t *testing.T) {
	var got []byte
	var path string
	state := "succeeded"
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		path = r.URL.Path
		got, _ = io.ReadAll(r.Body)
		_ = json.NewEncoder(w).Encode(map[string]string{"state": state, "error": "no destination"})
	}))
	t.Cleanup(srv.Close)
	if st, err := Loopback(srv.URL)(context.Background(), []byte("{}")); err != nil || st != "succeeded" || path != "/api/v1/backup/jobs" || string(got) != "{}" {
		t.Fatalf("state %q err %v path %q body %q", st, err, path, got)
	}
	state = "failed"
	if st, err := Loopback(srv.URL)(context.Background(), []byte("{}")); err == nil || st != "failed" || err.Error() != "no destination" {
		t.Fatalf("a failed job must surface the agent's reason: %q %v", st, err)
	}
}
