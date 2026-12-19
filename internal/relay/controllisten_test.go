// SPDX-License-Identifier: Apache-2.0

package relay

import (
	"context"
	"crypto/tls"
	"io"
	"log/slog"
	"net"
	"net/http"
	"path/filepath"
	"testing"
	"time"
)

// A device away from home dials the control name on the mesh coordinator's port (Headscale's server_url and its
// embedded DERP, :8444), so a relay answers there too, with the same routes and the same default deny.
func TestInitListensOnTheCoordinatorPortTooUnlessToldNot(t *testing.T) {
	dir := t.TempDir()
	base := []string{"--addr", "203.0.113.7", "--route", hubName + "=192.0.2.1:8444"}
	path := filepath.Join(dir, "a.json")
	if err := cliInit(append(base, "--config", path), io.Discard); err != nil {
		t.Fatal(err)
	}
	if cfg, err := Load(path); err != nil || cfg.Listen != ":443" || cfg.ControlListen != ":8444" {
		t.Fatalf("cfg %+v err %v", cfg, err)
	}
	path = filepath.Join(dir, "b.json")
	if err := cliInit(append(base, "--control-listen", "", "--config", path), io.Discard); err != nil {
		t.Fatal(err)
	}
	if cfg, err := Load(path); err != nil || cfg.ControlListen != "" {
		t.Fatalf("cfg %+v err %v", cfg, err)
	}
	ok := Route{Name: hubName, Upstream: "192.0.2.1:8444"}
	for _, bad := range []string{"8444", ":0", ":443", "host:port"} {
		if (&Config{Listen: ":443", ControlListen: bad, Routes: []Route{ok}}).Validate() == nil {
			t.Errorf("control_listen %q accepted", bad)
		}
	}
}

func TestBothListenersCarryTheSameRoutesAndRefuseTheSameNames(t *testing.T) {
	hub, pool := startHub(t)
	// Port 0: the OS picks two different free ports (a saved config needs real ones; Validate checks that above).
	cfg := &Config{Listen: "127.0.0.1:0", ControlListen: "127.0.0.1:0", Routes: []Route{{Name: hubName, Upstream: hub}}}
	lns, err := listenAll(cfg)
	if err != nil {
		t.Fatal(err)
	}
	if len(lns) != 2 {
		t.Fatalf("%d listeners", len(lns))
	}
	rt := NewRouter(cfg, slog.New(slog.NewTextHandler(io.Discard, nil)))
	rt.HelloTimeout = time.Second
	ctx, cancel := context.WithCancel(context.Background())
	done := make(chan error, 1)
	go func() { done <- serveAll(ctx, rt, lns) }()
	for _, ln := range lns {
		addr := ln.Addr().String()
		c := &http.Client{Transport: &http.Transport{
			TLSClientConfig: &tls.Config{RootCAs: pool, ServerName: hubName},
			DialContext: func(ctx context.Context, n, _ string) (net.Conn, error) {
				return (&net.Dialer{}).DialContext(ctx, n, addr)
			},
		}}
		resp, err := c.Get("https://" + hubName + "/")
		if err != nil {
			t.Fatalf("%s: %v", addr, err)
		}
		body, _ := io.ReadAll(resp.Body)
		resp.Body.Close()
		if string(body) != "hub says hello" {
			t.Fatalf("%s: body %q", addr, body)
		}
		denied(t, addr, &tls.Config{InsecureSkipVerify: true, ServerName: "dashboard.example.com"})
	}
	cancel()
	select {
	case err := <-done:
		if err != nil {
			t.Fatal(err)
		}
	case <-time.After(5 * time.Second):
		t.Fatal("serveAll did not stop with its context")
	}
}

func TestOneListenerFailingStopsBoth(t *testing.T) {
	cfg := &Config{Listen: "127.0.0.1:0", ControlListen: "127.0.0.1:0", Routes: []Route{{Name: hubName, Upstream: "192.0.2.1:8444"}}}
	lns, err := listenAll(cfg)
	if err != nil {
		t.Fatal(err)
	}
	done := make(chan error, 1)
	go func() { done <- serveAll(context.Background(), NewRouter(cfg, nil), lns) }()
	lns[0].Close() // the first listener dies on its own
	select {
	case err := <-done:
		if err == nil {
			t.Fatal("a dead listener must be reported")
		}
	case <-time.After(5 * time.Second):
		t.Fatal("serveAll kept serving on one listener")
	}
	if c, err := net.DialTimeout("tcp", lns[1].Addr().String(), time.Second); err == nil {
		c.Close()
		t.Fatal("the other listener is still open")
	}
}
