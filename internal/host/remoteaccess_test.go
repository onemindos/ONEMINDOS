// SPDX-License-Identifier: Apache-2.0

package host

import (
	"bytes"
	"context"
	"encoding/base64"
	"encoding/json"
	"errors"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"testing"

	"github.com/onemindos/onemindos/internal/relay"
)

type fakeLink struct {
	set     []string
	removed int
	fail    error
}

func (f *fakeLink) View() relay.LinkView { return relay.LinkView{State: "none"} }
func (f *fakeLink) Set(_ context.Context, p string) (relay.LinkView, error) {
	if _, err := relay.ParsePairingV2(p); err != nil {
		return relay.LinkView{}, err
	}
	f.set = append(f.set, p)
	return relay.LinkView{State: "connecting"}, f.fail
}
func (f *fakeLink) Remove(context.Context) error { f.removed++; return f.fail }

func call(srv *Server, method, path, body string) *httptest.ResponseRecorder {
	rec := httptest.NewRecorder()
	srv.Handler().ServeHTTP(rec, httptest.NewRequest(method, path, strings.NewReader(body)))
	return rec
}

func TestRelayLinkRoutes(t *testing.T) {
	if rec := call(&Server{}, "GET", "/v1/relay-link", ""); rec.Code != 404 {
		t.Fatalf("no manager: the route is off, got %d", rec.Code)
	}
	f := &fakeLink{}
	srv := &Server{RelayLink: f}
	if rec := call(srv, "GET", "/v1/relay-link", ""); rec.Code != 200 || !strings.Contains(rec.Body.String(), `"state":"none"`) {
		t.Fatalf("GET: %d %s", rec.Code, rec.Body)
	}
	good := relay.PairingV2{Host: "relay.example.org", Port: 51821, Key: base64.StdEncoding.EncodeToString(bytes.Repeat([]byte{9}, 32)), URL: "https://relay.example.org"}.String()
	body, _ := json.Marshal(map[string]string{"pairing": good})
	if rec := call(srv, "PUT", "/v1/relay-link", string(body)); rec.Code != 200 || len(f.set) != 1 {
		t.Fatalf("PUT: %d %s", rec.Code, rec.Body)
	}
	body, _ = json.Marshal(map[string]string{"pairing": strings.Replace(good, "relay.example.org", "relay.local", 1)})
	if rec := call(srv, "PUT", "/v1/relay-link", string(body)); rec.Code != 422 || !strings.Contains(rec.Body.String(), "bad_pairing") {
		t.Fatalf("bad pairing: %d %s", rec.Code, rec.Body)
	}
	for _, b := range []string{`{"pairing": 1}`, `{"pairing": "x", "endpoint": "a:1"}`, `not json`} {
		if rec := call(srv, "PUT", "/v1/relay-link", b); rec.Code != 400 {
			t.Fatalf("%s: %d", b, rec.Code)
		}
	}
	if rec := call(srv, "DELETE", "/v1/relay-link", ""); rec.Code != 200 || f.removed != 1 {
		t.Fatalf("DELETE: %d", rec.Code)
	}
	f.fail = errors.New("unit failed")
	body, _ = json.Marshal(map[string]string{"pairing": good})
	if rec := call(srv, "PUT", "/v1/relay-link", string(body)); rec.Code != 502 {
		t.Fatalf("apply failure: %d", rec.Code)
	}
	if rec := call(srv, "DELETE", "/v1/relay-link", ""); rec.Code != 502 {
		t.Fatalf("remove failure: %d", rec.Code)
	}
}

func TestRemotePortOpensExactlyTwoPortsAndOffClosesThem(t *testing.T) {
	d := t.TempDir()
	reloads := 0
	p := &RemotePort{Path: filepath.Join(d, "firewall", "remote.nft"), Reload: func(context.Context) error { reloads++; return nil }}
	if p.Open() {
		t.Fatal("no file: closed")
	}
	want := "# Written by onemindd host serve (Remote access, router port). Do not edit.\n" +
		"flush chain inet onemind_host remote_port\n" +
		"add rule inet onemind_host remote_port tcp dport 8444 accept\n" +
		"add rule inet onemind_host remote_port udp dport 3478 accept\n"
	if p.Render(true) != want {
		t.Fatalf("open render:\n%s", p.Render(true))
	}
	if r := p.Render(false); strings.Contains(r, "add rule") || !strings.Contains(r, "flush chain inet onemind_host remote_port\n") {
		t.Fatalf("closed render must only flush:\n%s", r)
	}
	srv := &Server{RemotePort: p}
	if rec := call(srv, "PUT", "/v1/remote-port", `{"open": true}`); rec.Code != 200 || !p.Open() || reloads != 1 {
		t.Fatalf("open: %d %s reloads %d", rec.Code, rec.Body, reloads)
	}
	if b, _ := os.ReadFile(p.Path); string(b) != want {
		t.Fatalf("file:\n%s", b)
	}
	if rec := call(srv, "PUT", "/v1/remote-port", `{"open": false}`); rec.Code != 200 || p.Open() || reloads != 2 {
		t.Fatalf("close: %d reloads %d", rec.Code, reloads)
	}
	if rec := call(srv, "PUT", "/v1/remote-port", `{"open": false}`); rec.Code != 200 || reloads != 3 {
		t.Fatal("closing again must load the flush again (the chain may have been changed by hand)")
	}
	for _, b := range []string{`{}`, `{"open": "yes"}`, `{"open": true, "port": 22}`} {
		if rec := call(srv, "PUT", "/v1/remote-port", b); rec.Code != 400 {
			t.Fatalf("%s: %d", b, rec.Code)
		}
	}
	p.Reload = func(context.Context) error { return errors.New("nft failed") }
	if rec := call(srv, "PUT", "/v1/remote-port", `{"open": true}`); rec.Code != 502 {
		t.Fatalf("a failed load must be reported: %d", rec.Code)
	}
	if rec := call(srv, "GET", "/v1/remote-port", ""); rec.Code != 200 || !strings.Contains(rec.Body.String(), "tcp dport 8444 accept") {
		t.Fatalf("GET: %d %s", rec.Code, rec.Body)
	}
}
