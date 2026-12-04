// SPDX-License-Identifier: Apache-2.0

package main

import (
	"bufio"
	"bytes"
	"context"
	"encoding/base64"
	"encoding/json"
	"errors"
	"io"
	"net"
	"net/http"
	"net/netip"
	"strings"
	"sync"
	"testing"
	"time"
)

// fakeMesh stands in for tsnet.Server.Dial: it records what was dialed and echoes bytes back.
type fakeMesh struct {
	mu     sync.Mutex
	dialed []string
	fail   bool
}

func (f *fakeMesh) dial(_ context.Context, network, addr string) (net.Conn, error) {
	f.mu.Lock()
	f.dialed = append(f.dialed, network+" "+addr)
	f.mu.Unlock()
	if f.fail {
		return nil, errors.New("no route")
	}
	a, b := net.Pipe()
	go func() { _, _ = io.Copy(b, b) }()
	return a, nil
}

func startProxy(t *testing.T, m *fakeMesh) (*Proxy, string) {
	t.Helper()
	p := &Proxy{BoxPort: 8443, Token: "t0k3n", Dial: m.dial, DialTimeout: time.Second}
	if !p.SetBox(netip.MustParseAddrPort("100.64.0.1:8443")) {
		t.Fatal("SetBox refused a mesh address")
	}
	addr, err := p.Listen()
	if err != nil {
		t.Fatal(err)
	}
	if !strings.HasPrefix(addr, "127.0.0.1:") {
		t.Fatalf("the proxy must listen on loopback only, got %s", addr)
	}
	ctx, cancel := context.WithCancel(context.Background())
	done := make(chan struct{})
	go func() { p.Serve(ctx); close(done) }()
	t.Cleanup(func() { cancel(); <-done })
	return p, addr
}

func auth(user, pass string) string {
	return "Basic " + base64.StdEncoding.EncodeToString([]byte(user+":"+pass))
}

func send(t *testing.T, addr, method, target, authz string) (int, net.Conn, *bufio.Reader) {
	t.Helper()
	c, err := net.Dial("tcp", addr)
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { c.Close() })
	req := method + " " + target + " HTTP/1.1\r\nHost: " + target + "\r\n"
	if authz != "" {
		req += "Proxy-Authorization: " + authz + "\r\n"
	}
	if _, err := io.WriteString(c, req+"\r\n"); err != nil {
		t.Fatal(err)
	}
	br := bufio.NewReader(c)
	resp, err := http.ReadResponse(br, nil)
	if err != nil {
		t.Fatal(err)
	}
	return resp.StatusCode, c, br
}

func TestProxyTunnelsOnlyToTheBoxWithTheToken(t *testing.T) {
	m := &fakeMesh{}
	_, addr := startProxy(t, m)
	code, c, br := send(t, addr, "CONNECT", "100.64.0.1:8443", auth(ProxyUser, "t0k3n"))
	if code != 200 {
		t.Fatalf("CONNECT to the box: %d", code)
	}
	if _, err := io.WriteString(c, "hello box"); err != nil {
		t.Fatal(err)
	}
	got := make([]byte, 9)
	if _, err := io.ReadFull(br, got); err != nil || string(got) != "hello box" {
		t.Fatalf("tunnel echoed %q, %v", got, err)
	}
	m.mu.Lock()
	defer m.mu.Unlock()
	if len(m.dialed) != 1 || m.dialed[0] != "tcp 100.64.0.1:8443" {
		t.Fatalf("dialed %v", m.dialed)
	}
}

func TestProxyRefusals(t *testing.T) {
	m := &fakeMesh{}
	_, addr := startProxy(t, m)
	good := auth(ProxyUser, "t0k3n")
	for _, c := range []struct {
		name, method, target, authz string
		want                        int
	}{
		{"no token", "CONNECT", "100.64.0.1:8443", "", 407},
		{"wrong token", "CONNECT", "100.64.0.1:8443", auth(ProxyUser, "nope"), 407},
		{"wrong user", "CONNECT", "100.64.0.1:8443", auth("admin", "t0k3n"), 407},
		{"bearer scheme", "CONNECT", "100.64.0.1:8443", "Bearer t0k3n", 407},
		{"plain GET", "GET", "http://100.64.0.1:8443/", good, 405},
		{"another port on the box", "CONNECT", "100.64.0.1:22", good, 403},
		{"another mesh device", "CONNECT", "100.64.0.2:8443", good, 403},
		{"the internet", "CONNECT", "93.184.216.34:443", good, 403},
		{"another name", "CONNECT", "evil.example:8443", good, 403},
		{"the box name on another port", "CONNECT", "hub.onemind.internal:22", good, 403},
		{"loopback", "CONNECT", "127.0.0.1:8443", good, 403},
	} {
		if code, _, _ := send(t, addr, c.method, c.target, c.authz); code != c.want {
			t.Errorf("%s: got %d, want %d", c.name, code, c.want)
		}
	}
	m.mu.Lock()
	defer m.mu.Unlock()
	if len(m.dialed) != 0 {
		t.Fatalf("a refused request must never dial: %v", m.dialed)
	}
}

// The desktop app names the box by its own TLS name; the proxy maps it to the box's mesh address and
// never resolves it.
func TestTheBoxNameMapsToTheBoxMeshAddress(t *testing.T) {
	m := &fakeMesh{}
	_, addr := startProxy(t, m)
	if code, _, _ := send(t, addr, "CONNECT", "HUB.onemind.internal.:8443", auth(ProxyUser, "t0k3n")); code != 200 {
		t.Fatalf("CONNECT by the box name: %d", code)
	}
	m.mu.Lock()
	defer m.mu.Unlock()
	if len(m.dialed) != 1 || m.dialed[0] != "tcp 100.64.0.1:8443" {
		t.Fatalf("dialed %v", m.dialed)
	}
}

func TestNoDialBeforeTheBoxIsKnown(t *testing.T) {
	m := &fakeMesh{}
	p := &Proxy{BoxPort: 443, Token: "t0k3n", Dial: m.dial}
	addr, err := p.Listen()
	if err != nil {
		t.Fatal(err)
	}
	ctx, cancel := context.WithCancel(context.Background())
	done := make(chan struct{})
	go func() { p.Serve(ctx); close(done) }()
	defer func() { cancel(); <-done }()
	if code, _, _ := send(t, addr, "CONNECT", "hub.onemind.internal:443", auth(ProxyUser, "t0k3n")); code != 503 {
		t.Fatalf("got %d, want 503", code)
	}
	if p.SetBox(netip.MustParseAddrPort("192.0.2.1:443")) {
		t.Fatal("SetBox must refuse an address outside the mesh")
	}
	if len(m.dialed) != 0 {
		t.Fatalf("dialed %v", m.dialed)
	}
}

func TestTheBoxComesOnlyFromAMeshRecordForItsName(t *testing.T) {
	recs := [][3]string{
		{"other.onemind.internal.", "A", "100.64.0.9"},
		{"hub.onemind.internal.", "TXT", "100.64.0.8"},
		{"hub.onemind.internal.", "A", "192.0.2.4"},
		{"hub.onemind.internal.", "A", "100.64.0.1"},
	}
	got, ok := BoxFromRecords(recs, 443)
	if !ok || got.String() != "100.64.0.1:443" {
		t.Fatalf("got %v %v", got, ok)
	}
	if _, ok := BoxFromRecords(recs[:3], 443); ok {
		t.Fatal("no mesh A record for the box name: no box")
	}
}

func TestProxySaysWhenTheMeshCannotReachTheBox(t *testing.T) {
	_, addr := startProxy(t, &fakeMesh{fail: true})
	if code, _, _ := send(t, addr, "CONNECT", "100.64.0.1:8443", auth(ProxyUser, "t0k3n")); code != 502 {
		t.Fatalf("got %d, want 502", code)
	}
}

func TestAnEmptyTokenNeverAuthorizes(t *testing.T) {
	p := &Proxy{Token: ""}
	if p.authorized(auth(ProxyUser, "")) {
		t.Fatal("an empty token must not open the proxy")
	}
}

func TestTokensAreRandomAndLong(t *testing.T) {
	a, err := NewToken()
	if err != nil {
		t.Fatal(err)
	}
	b, _ := NewToken()
	if len(a) != 64 || a == b {
		t.Fatalf("tokens %q %q", a, b)
	}
}

func TestEventsAreJSONLines(t *testing.T) {
	var buf bytes.Buffer
	e := &Emitter{W: &buf}
	e.Emit(Event{Event: "proxy", Addr: "127.0.0.1:5000", Token: "x"})
	e.Emit(Event{Event: "state", State: StateWord("Running"), IP: "100.64.0.7"})
	lines := strings.Split(strings.TrimSpace(buf.String()), "\n")
	if len(lines) != 2 {
		t.Fatalf("lines: %q", lines)
	}
	var ev Event
	if err := json.Unmarshal([]byte(lines[1]), &ev); err != nil || ev.State != "connected" || ev.IP != "100.64.0.7" {
		t.Fatalf("%s -> %+v %v", lines[1], ev, err)
	}
	for in, want := range map[string]string{"NeedsLogin": "needs_key", "NeedsMachineAuth": "needs_key", "Starting": "connecting", "Stopped": "stopped", "NoState": "starting"} {
		if StateWord(in) != want {
			t.Errorf("StateWord(%s) = %s, want %s", in, StateWord(in), want)
		}
	}
}
