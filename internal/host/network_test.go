// SPDX-License-Identifier: Apache-2.0

package host

import (
	"context"
	"errors"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"

	"github.com/onemindos/onemindos/internal/mtr"
)

func TestNetworkRoute(t *testing.T) {
	get := func(srv *Server) *httptest.ResponseRecorder {
		rec := httptest.NewRecorder()
		srv.Handler().ServeHTTP(rec, httptest.NewRequest("GET", "/v1/network", nil))
		return rec
	}
	if rec := get(&Server{}); rec.Code != http.StatusNotFound {
		t.Fatalf("no Network source: the route is off, got %d", rec.Code)
	}
	rec := get(&Server{Network: func() (any, error) { return map[string]any{"schema": "onemind.netview/v1"}, nil }})
	if rec.Code != http.StatusOK || !strings.Contains(rec.Body.String(), `"schema":"onemind.netview/v1"`) {
		t.Fatalf("%d %s", rec.Code, rec.Body)
	}
	rec = get(&Server{Network: func() (any, error) { return nil, errors.New("netlink: secret detail") }})
	if rec.Code != http.StatusInternalServerError || strings.Contains(rec.Body.String(), "secret") {
		t.Fatalf("a read error is 500 and does not leak its text: %d %s", rec.Code, rec.Body)
	}
}

func TestMtrRoute(t *testing.T) {
	get := func(srv *Server, q string) *httptest.ResponseRecorder {
		rec := httptest.NewRecorder()
		srv.Handler().ServeHTTP(rec, httptest.NewRequest("GET", "/v1/network/mtr"+q, nil))
		return rec
	}
	if rec := get(&Server{}, ""); rec.Code == http.StatusOK {
		t.Fatalf("no Mtr source: the route is off, got %d", rec.Code)
	}
	var got string
	srv := &Server{Mtr: func(_ context.Context, target string) (any, error) {
		got = target
		if target == "bad target" {
			return nil, mtr.ErrTarget
		}
		return map[string]any{"schema": mtr.Schema}, nil
	}}
	if rec := get(srv, "?target=example.com"); rec.Code != http.StatusOK || got != "example.com" || !strings.Contains(rec.Body.String(), mtr.Schema) {
		t.Fatalf("%d %s (target %q)", rec.Code, rec.Body, got)
	}
	if rec := get(srv, "?target=bad+target"); rec.Code != http.StatusBadRequest {
		t.Fatalf("a bad target is 400, got %d", rec.Code)
	}
	rec := get(&Server{Mtr: func(context.Context, string) (any, error) { return nil, errors.New("exec: secret detail") }}, "")
	if rec.Code != http.StatusInternalServerError || strings.Contains(rec.Body.String(), "secret") {
		t.Fatalf("a run error is 500 and does not leak its text: %d %s", rec.Code, rec.Body)
	}
}
