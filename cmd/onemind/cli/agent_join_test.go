// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"crypto/ecdsa"
	"crypto/elliptic"
	"crypto/rand"
	"crypto/sha256"
	"crypto/x509"
	"crypto/x509/pkix"
	"encoding/hex"
	"encoding/json"
	"encoding/pem"
	"math/big"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"github.com/nats-io/nkeys"
)

// A real self-signed CA made for the test, served the way the gateway serves /v1/tls/ca.crt.
func agentJoinHub(t *testing.T) (pemBytes []byte, fp string) {
	t.Helper()
	key, _ := ecdsa.GenerateKey(elliptic.P256(), rand.Reader)
	tpl := &x509.Certificate{SerialNumber: big.NewInt(1), Subject: pkix.Name{CommonName: "box ca"},
		NotBefore: time.Now().Add(-time.Hour), NotAfter: time.Now().Add(time.Hour), IsCA: true, BasicConstraintsValid: true}
	der, err := x509.CreateCertificate(rand.Reader, tpl, tpl, &key.PublicKey, key)
	if err != nil {
		t.Fatal(err)
	}
	pemBytes = pem.EncodeToMemory(&pem.Block{Type: "CERTIFICATE", Bytes: der})
	sum := sha256.Sum256(der)
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/v1/tls/ca.crt" {
			http.NotFound(w, r)
			return
		}
		_, _ = w.Write(pemBytes)
	}))
	t.Cleanup(srv.Close)
	isolate(t)
	t.Setenv("ONEMIND_HUB", srv.URL)
	t.Setenv("ONEMIND_TOKEN", ownerTok)
	return pemBytes, hex.EncodeToString(sum[:])
}

func TestAgentPairingCodeMatchesHub(t *testing.T) {
	// Computed by core/onemind_core/agent_lobby.py pairing_code("UABC").
	if got := AgentPairingCode("UABC"); got != "11NB-BHS2" {
		t.Fatalf("pairing code %q", got)
	}
}

func TestAgentJoinWritesSeedContextAndPrintsSettings(t *testing.T) {
	caPEM, fp := agentJoinHub(t)
	r := run(t, "", false, "agent", "join", "--name", "claude", "--owner", "ada", "--nats-url", "tls://box.lan:4222")
	if r.code != 0 {
		t.Fatalf("agent join %+v", r)
	}
	cfg, _ := configPath("")
	dir := filepath.Dir(cfg)
	seedPath := filepath.Join(dir, "agents", "claude.nk")
	st, err := os.Stat(seedPath)
	if err != nil || st.Mode().Perm() != 0o600 {
		t.Fatalf("seed file %v %v", st, err)
	}
	seed, _ := os.ReadFile(seedPath)
	kp, err := nkeys.FromSeed([]byte(strings.TrimSpace(string(seed))))
	if err != nil {
		t.Fatal(err)
	}
	pub, _ := kp.PublicKey()
	if !strings.HasPrefix(string(seed), "SU") {
		t.Fatalf("not a user seed")
	}
	// The seed never reaches the terminal.
	if strings.Contains(r.out, strings.TrimSpace(string(seed))) || strings.Contains(r.errOut, strings.TrimSpace(string(seed))) {
		t.Fatal("the seed was printed")
	}
	for _, want := range []string{"Pairing code: " + AgentPairingCode(pub), "NATS_CONTEXT=claude", "SYNADIA_OWNER=ada", pub, fp, "agents lobby approve " + AgentPairingCode(pub)} {
		if !strings.Contains(r.out, want) {
			t.Errorf("output lacks %q:\n%s", want, r.out)
		}
	}
	ctxPath := filepath.Join(filepath.Dir(dir), "nats", "context", "claude.json")
	cst, err := os.Stat(ctxPath)
	if err != nil || cst.Mode().Perm() != 0o600 {
		t.Fatalf("context file %v %v", cst, err)
	}
	var c natsContextFile
	raw, _ := os.ReadFile(ctxPath)
	if err := json.Unmarshal(raw, &c); err != nil {
		t.Fatal(err)
	}
	if c.URL != "tls://box.lan:4222" || c.NKey != seedPath || strings.Contains(string(raw), string(seed)) {
		t.Fatalf("context %+v", c)
	}
	if got, _ := os.ReadFile(c.CA); string(got) != string(caPEM) {
		t.Fatal("saved CA differs from the box CA")
	}

	// A second run reuses the key: same code, seed untouched.
	r2 := run(t, "", false, "agent", "join", "--name", "claude", "--owner", "ada", "--nats-url", "tls://box.lan:4222")
	seed2, _ := os.ReadFile(seedPath)
	if r2.code != 0 || string(seed2) != string(seed) || !strings.Contains(r2.out, "Pairing code: "+AgentPairingCode(pub)) {
		t.Fatalf("second join %+v", r2)
	}
}

func TestAgentJoinRefusesWrongCAPinAndSavesNothing(t *testing.T) {
	agentJoinHub(t)
	r := run(t, "", false, "agent", "join", "--pin", strings.Repeat("ab", 32))
	if r.code == 0 || !strings.Contains(r.errOut+r.out, "nothing saved") {
		t.Fatalf("expected a pin refusal: %+v", r)
	}
	cfg, _ := configPath("")
	if _, err := os.Stat(filepath.Join(filepath.Dir(cfg), "agents")); err == nil {
		t.Fatal("something was saved despite the pin mismatch")
	}
}

func TestAgentJoinDoesNotOverwriteAForeignSeedFile(t *testing.T) {
	agentJoinHub(t)
	cfg, _ := configPath("")
	p := filepath.Join(filepath.Dir(cfg), "agents", "x.nk")
	_ = os.MkdirAll(filepath.Dir(p), 0o700)
	_ = os.WriteFile(p, []byte("not a seed"), 0o600)
	r := run(t, "", false, "agent", "join", "--name", "x")
	if r.code == 0 {
		t.Fatalf("expected refusal: %+v", r)
	}
	if got, _ := os.ReadFile(p); string(got) != "not a seed" {
		t.Fatal("file was overwritten")
	}
}

func TestAgentJoinRejectsBadName(t *testing.T) {
	agentJoinHub(t)
	if r := run(t, "", false, "agent", "join", "--name", "../x"); r.code == 0 {
		t.Fatalf("bad name accepted: %+v", r)
	}
}
