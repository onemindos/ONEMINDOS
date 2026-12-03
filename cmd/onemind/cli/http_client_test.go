// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"bytes"
	"crypto/ecdsa"
	"crypto/elliptic"
	"crypto/rand"
	"crypto/tls"
	"crypto/x509"
	"crypto/x509/pkix"
	"encoding/pem"
	"math/big"
	"net"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync/atomic"
	"testing"
	"time"
)

// throwawayCA makes an in-memory CA and a 127.0.0.1 server certificate. Test data only.
func throwawayCA(t *testing.T) (string, tls.Certificate) {
	t.Helper()
	caKey, _ := ecdsa.GenerateKey(elliptic.P256(), rand.Reader)
	caTpl := &x509.Certificate{SerialNumber: big.NewInt(1), Subject: pkix.Name{CommonName: "cli-test-ca"},
		NotBefore: time.Now().Add(-time.Hour), NotAfter: time.Now().Add(time.Hour),
		IsCA: true, BasicConstraintsValid: true, KeyUsage: x509.KeyUsageCertSign}
	caDER, err := x509.CreateCertificate(rand.Reader, caTpl, caTpl, &caKey.PublicKey, caKey)
	if err != nil {
		t.Fatal(err)
	}
	caCert, _ := x509.ParseCertificate(caDER)
	key, _ := ecdsa.GenerateKey(elliptic.P256(), rand.Reader)
	leaf := &x509.Certificate{SerialNumber: big.NewInt(2), Subject: pkix.Name{CommonName: "gw"},
		NotBefore: time.Now().Add(-time.Hour), NotAfter: time.Now().Add(time.Hour),
		IPAddresses: []net.IP{net.ParseIP("127.0.0.1")}, KeyUsage: x509.KeyUsageDigitalSignature,
		ExtKeyUsage: []x509.ExtKeyUsage{x509.ExtKeyUsageServerAuth}}
	der, err := x509.CreateCertificate(rand.Reader, leaf, caCert, &key.PublicKey, caKey)
	if err != nil {
		t.Fatal(err)
	}
	return string(pem.EncodeToMemory(&pem.Block{Type: "CERTIFICATE", Bytes: caDER})),
		tls.Certificate{Certificate: [][]byte{der}, PrivateKey: key}
}

func tlsHub(t *testing.T, cert tls.Certificate, h http.HandlerFunc) string {
	t.Helper()
	srv := httptest.NewUnstartedServer(h)
	srv.TLS = &tls.Config{Certificates: []tls.Certificate{cert}}
	srv.StartTLS()
	t.Cleanup(srv.Close)
	return srv.URL
}

func newTestApp(t *testing.T) *App {
	t.Helper()
	return &App{Env: Env{Stdout: &bytes.Buffer{}, Stderr: &bytes.Buffer{}},
		G: Global{Timeout: 5 * time.Second, ConfigFile: t.TempDir() + "/config.json"}}
}

// F1: fabric, migrate, mcp and the log stream honour ONEMIND_GATEWAY_CA like every other command.
func TestEveryHTTPPathTrustsGatewayCA(t *testing.T) {
	ca, cert := throwawayCA(t)
	var sawToken atomic.Value
	url := tlsHub(t, cert, func(w http.ResponseWriter, r *http.Request) {
		sawToken.Store(r.Header.Get("Authorization"))
		if strings.HasPrefix(r.URL.Path, "/v1/migrate/plans") {
			w.Write([]byte("[]"))
			return
		}
		w.Write([]byte("{}"))
	})
	a := newTestApp(t)
	tg := &target{hub: url, token: "tok-test"}

	t.Setenv("ONEMIND_GATEWAY_CA", "")
	if _, _, err := a.mcpPost(tg, "{}", 3*time.Second); err == nil {
		t.Fatal("mcp: an unknown CA must be refused")
	}
	if err := httpSend(http.MethodGet, url, "/v1/fabric", "tok-test", nil, &map[string]any{}); err == nil {
		t.Fatal("fabric: an unknown CA must be refused")
	}

	t.Setenv("ONEMIND_GATEWAY_CA", ca)
	if st, _, err := a.mcpPost(tg, "{}", 3*time.Second); err != nil || st != 200 {
		t.Fatalf("mcp: %d %v", st, err)
	}
	if sawToken.Load() != "Bearer tok-test" {
		t.Errorf("mcp token: %v", sawToken.Load())
	}
	if err := httpSend(http.MethodGet, url, "/v1/fabric", "tok-test", nil, &map[string]any{}); err != nil {
		t.Fatalf("fabric: %v", err)
	}
	mc, err := a.clientFor(tg)
	if err != nil {
		t.Fatal(err)
	}
	if _, _, err := send(mc, http.MethodGet, "/v1/migrate/plans", nil); err != nil {
		t.Fatalf("migrate: %v", err)
	}
	t.Setenv("ONEMIND_TOKEN", "tok-test")
	a.G.Hub = url
	if err := a.streamLogs("/v1/services/x/logs", nil, "x", false); err != nil {
		t.Fatalf("logs: %v", err)
	}
	if sawToken.Load() != "Bearer tok-test" {
		t.Errorf("logs token: %v", sawToken.Load())
	}
}

// F1: no path follows a redirect with the bearer token.
func TestNoPathFollowsRedirectWithToken(t *testing.T) {
	var leaked atomic.Bool
	other := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Header.Get("Authorization") != "" {
			leaked.Store(true)
		}
		w.Write([]byte("{}"))
	}))
	defer other.Close()
	hub := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		http.Redirect(w, r, other.URL+r.URL.Path, http.StatusTemporaryRedirect)
	}))
	defer hub.Close()
	a := newTestApp(t)
	tg := &target{hub: hub.URL, token: "tok-test"}

	if st, _, _ := a.mcpPost(tg, "{}", 3*time.Second); st == 200 {
		t.Error("mcp followed a redirect")
	}
	_ = httpSend(http.MethodGet, hub.URL, "/v1/fabric", "tok-test", nil, &map[string]any{})
	mc, _ := a.clientFor(tg)
	_, _, _ = send(mc, http.MethodGet, "/v1/migrate/plans", nil)
	t.Setenv("ONEMIND_TOKEN", "tok-test")
	a.G.Hub = hub.URL
	_ = a.streamLogs("/v1/services/x/logs", nil, "x", false)
	if leaked.Load() {
		t.Fatal("the bearer token reached the redirect target")
	}
}
