// SPDX-License-Identifier: Apache-2.0

package netmount

import (
	"context"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
)

type unreadMountBody struct{ t *testing.T }

func (r unreadMountBody) Read([]byte) (int, error) {
	r.t.Error("the disabled handler read the mount request body")
	return 0, http.ErrBodyReadAfterClose
}

func TestShippedMountPolicyRefusesBeforeReadingOrDoingWork(t *testing.T) {
	m, f, _ := newManager(t)
	m.LookPath = func(string) (string, error) { t.Error("looked for a mount helper"); return "", nil }
	m.IsMounted = func(string) (bool, error) { t.Error("read mount table"); return false, nil }
	mux := http.NewServeMux()
	m.Routes(mux)
	rec := httptest.NewRecorder()
	mux.ServeHTTP(rec, httptest.NewRequest("PUT", "/v1/netmounts/nas1", unreadMountBody{t}))
	if rec.Code != 409 || !strings.Contains(rec.Body.String(), "server_identity_unverified") {
		t.Fatalf("disabled PUT: %d %s", rec.Code, rec.Body)
	}
	for _, spec := range []Spec{smbSpec(), {Protocol: NFS, Host: "nas.example", Share: "/export"}} {
		if _, err := m.Mount(context.Background(), "nas1", spec); reason(err) != "server_identity_unverified" {
			t.Errorf("%s: %v", spec.Protocol, err)
		}
	}
	if len(f.argv) != 0 || len(m.List()) != 0 {
		t.Fatal("disabled mount changed manager state")
	}
}

func TestRoutesRefuseWithoutEchoingTheBody(t *testing.T) {
	m, _, _ := newManager(t)
	mux := http.NewServeMux()
	m.routes(mux, func(r *http.Request, s Spec) (Status, error) {
		return m.mount(r.Context(), r.PathValue("id"), s)
	})
	do := func(method, path, body string) *httptest.ResponseRecorder {
		rec := httptest.NewRecorder()
		mux.ServeHTTP(rec, httptest.NewRequest(method, path, strings.NewReader(body)))
		return rec
	}
	if r := do("PUT", "/v1/netmounts/nas1", `{"protocol":"smb","host":"nas","share":"s","user":"guest","password":"`+secret+`"}`); r.Code != 409 ||
		!strings.Contains(r.Body.String(), "guest_refused") || strings.Contains(r.Body.String(), secret) {
		t.Errorf("guest: %d %s", r.Code, r.Body)
	}
	if r := do("PUT", "/v1/netmounts/nas1", `{"protocol":"smb","password":"`+secret+`","vers":"1.0"}`); r.Code != 400 || strings.Contains(r.Body.String(), secret) {
		t.Errorf("unknown field: %d %s", r.Code, r.Body)
	}
	if r := do("PUT", "/v1/netmounts/nas1", `{"protocol":"nfs","host":"nas","share":"/volume1/x"}`); r.Code != 200 || !strings.Contains(r.Body.String(), `"state":"mounted"`) {
		t.Errorf("nfs: %d %s", r.Code, r.Body)
	}
	if r := do("GET", "/v1/netmounts", ""); r.Code != 200 || !strings.Contains(r.Body.String(), `"available":true`) || !strings.Contains(r.Body.String(), `"id":"nas1"`) {
		t.Errorf("list: %d %s", r.Code, r.Body)
	}
	// This manager never claims to prove which server answers; the gateway connects nothing without that.
	if r := do("GET", "/v1/netmounts", ""); !strings.Contains(r.Body.String(), `"smb_server_identity":false`) || !strings.Contains(r.Body.String(), `"nfs_server_identity":false`) {
		t.Errorf("server identity: %s", r.Body)
	}
	if r := do("GET", "/v1/netmounts/NAS!", ""); r.Code != 409 || !strings.Contains(r.Body.String(), "invalid_id") {
		t.Errorf("bad id: %d %s", r.Code, r.Body)
	}
	if r := do("DELETE", "/v1/netmounts/nas1", ""); r.Code != 200 {
		t.Errorf("delete: %d %s", r.Code, r.Body)
	}
}
