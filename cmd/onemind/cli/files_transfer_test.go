// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"bytes"
	"crypto/sha256"
	"encoding/base64"
	"encoding/hex"
	"io"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"sync"
	"testing"
)

func waitingFileRequest(state string) map[string]any {
	return map[string]any{"id": "frq_1", "type": "files.rename", "state": state, "risk": "low", "plan_sha256": "sha256:abc",
		"plan":         map[string]any{"summary": "Rename a.txt to b.txt", "items": []any{map[string]any{"root": "shared", "path": "/a.txt"}}},
		"requested_by": map[string]any{"id": "usr_2", "kind": "person"}, "expires_at": "2026-12-07T00:00:00Z"}
}

func TestFilesRequestsApproveBindsTheShownPlan(t *testing.T) {
	g := newRouteGW(t, map[string]func(map[string]any) (int, any){
		"GET /v1/files/requests/frq_1":          ok(waitingFileRequest("awaiting_approval")),
		"POST /v1/files/requests/frq_1/approve": ok(map[string]any{"id": "frq_1", "state": "executed"}),
		"POST /v1/files/requests/frq_1/deny":    ok(map[string]any{"id": "frq_1", "state": "denied"}),
		"POST /v1/files/requests/frq_1/cancel":  ok(map[string]any{"id": "frq_1", "state": "cancelled"}),
	})
	// Without a terminal and without --yes nothing is decided.
	if r := run(t, "", false, "files", "requests", "approve", "frq_1"); r.code != ExitUsage {
		t.Fatalf("needs --yes or a terminal %+v", r)
	}
	// Answering no at the prompt decides nothing.
	if r := run(t, "n\n", true, "files", "requests", "approve", "frq_1"); r.code != ExitPending {
		t.Fatalf("declined %+v", r)
	}
	if n := len(g.sent("POST", "/v1/files/requests/frq_1/approve")); n != 0 {
		t.Fatalf("approved without consent: %d", n)
	}
	r := run(t, "y\n", true, "files", "requests", "approve", "frq_1")
	if r.code != 0 {
		t.Fatalf("approve %+v", r)
	}
	outHas(t, r.out, "Approved", "executed")
	outHas(t, r.errOut, "Rename a.txt to b.txt", "shared:/a.txt", "usr_2")
	if b := g.sent("POST", "/v1/files/requests/frq_1/approve")[0].body; b["plan_sha256"] != "sha256:abc" || len(b) != 1 {
		t.Fatalf("approve body %+v", b)
	}
	outHas(t, run(t, "", false, "files", "requests", "deny", "frq_1", "--yes", "--reason", "not now").out, "Turned down", "denied")
	if b := g.sent("POST", "/v1/files/requests/frq_1/deny")[0].body; b["reason"] != "not now" {
		t.Fatalf("deny body %+v", b)
	}
	outHas(t, run(t, "", false, "files", "requests", "cancel", "frq_1").out, "Withdrew", "cancelled")
}

func TestFilesRequestsDecideRefusesAFinishedRequest(t *testing.T) {
	g := newRouteGW(t, map[string]func(map[string]any) (int, any){
		"GET /v1/files/requests/frq_1": ok(waitingFileRequest("executed")),
	})
	for _, verb := range []string{"approve", "deny", "cancel"} {
		if r := run(t, "", false, "files", "requests", verb, "frq_1", "--yes"); verb != "cancel" && (r.code != ExitConflict || !strings.Contains(r.errOut, "executed")) {
			t.Fatalf("%s: %+v", verb, r)
		}
	}
	g.neverApproved(t)
}

func TestFilesRequestsApproveNeedsAPlanFingerprint(t *testing.T) {
	req := waitingFileRequest("awaiting_approval")
	delete(req, "plan_sha256")
	g := newRouteGW(t, map[string]func(map[string]any) (int, any){"GET /v1/files/requests/frq_1": ok(req)})
	if r := run(t, "", false, "files", "requests", "approve", "frq_1", "--yes"); r.code != ExitConflict {
		t.Fatalf("no plan %+v", r)
	}
	g.neverApproved(t)
}

func TestFilesRequestsShowListsThePlan(t *testing.T) {
	newRouteGW(t, map[string]func(map[string]any) (int, any){"GET /v1/files/requests/frq_1": ok(waitingFileRequest("awaiting_approval"))})
	outHas(t, run(t, "", false, "files", "requests", "show", "frq_1").out, "shared:/a.txt", "onemind files requests approve frq_1")
}

func TestFilesDownloadsCommands(t *testing.T) {
	g := newRouteGW(t, map[string]func(map[string]any) (int, any){
		"GET /v1/files/downloads":               ok(map[string]any{"items": []any{map[string]any{"id": "dl_1", "name": "setup.exe", "size": 2048.0, "verdict": "executable", "state": "held", "received_at": "2026-12-06T10:00:00Z"}}}),
		"POST /v1/files/downloads/dl_1/release": waitingAction,
		"DELETE /v1/files/downloads/dl_1":       ok(map[string]any{"id": "dl_1", "discarded": true}),
	})
	outHas(t, run(t, "", false, "files", "downloads", "list").out, "setup.exe", "executable", "held")
	outHas(t, run(t, "", false, "files", "downloads", "release", "dl_1").out, "Requested", "act_7")
	if k := g.sent("POST", "/v1/files/downloads/dl_1/release")[0].idem; k == "" {
		t.Fatal("release must send an Idempotency-Key")
	}
	if r := run(t, "", false, "files", "downloads", "discard", "dl_1"); r.code != ExitUsage {
		t.Fatalf("discard needs --yes %+v", r)
	}
	outHas(t, run(t, "", false, "files", "downloads", "discard", "dl_1", "--yes").out, "Deleted")
	if n := len(g.sent("DELETE", "/v1/files/downloads/dl_1")); n != 1 {
		t.Fatalf("discards sent %d", n)
	}
	g.neverApproved(t)
}

func TestFilesDownloadsShow(t *testing.T) {
	at := func(state, verdict string) func(map[string]any) (int, any) {
		return ok(map[string]any{"id": "dl_1", "name": "report.pdf", "state": state, "verdict": verdict, "reason": "It is held for a test.",
			"root": "home:ana", "path": "/Downloads/report.pdf"})
	}
	newRouteGW(t, map[string]func(map[string]any) (int, any){
		"GET /v1/files/downloads/dl_1": at("in_files", "unscanned"),
		"GET /v1/files/downloads/dl_2": at("gone", "clean"),
		"GET /v1/files/downloads/dl_3": at("waiting_for_space", "unscanned"),
		"GET /v1/files/downloads/dl_4": at("held", "executable"),
	})
	outHas(t, run(t, "", false, "files", "downloads", "show", "dl_1").out, "in Files: home:ana/Downloads/report.pdf", "Not checked for viruses.")
	outHas(t, run(t, "", false, "files", "downloads", "show", "dl_2").out, "report.pdf is no longer there")
	outHas(t, run(t, "", false, "files", "downloads", "show", "dl_3").out, "waits until there is room in Files", "Not checked for viruses.")
	outHas(t, run(t, "", false, "files", "downloads", "show", "dl_4").out, "report.pdf is held. It is held for a test.")
	if r := run(t, "", false, "files", "downloads", "show"); r.code != ExitUsage {
		t.Fatalf("show needs an id %+v", r)
	}
}

func TestFilesDownloadsListEmpty(t *testing.T) {
	newRouteGW(t, map[string]func(map[string]any) (int, any){"GET /v1/files/downloads": ok(map[string]any{"items": []any{}})})
	outHas(t, run(t, "", false, "files", "downloads", "list").out, "No downloads are held.")
}

func TestFilesAppPasswords(t *testing.T) {
	g := newRouteGW(t, map[string]func(map[string]any) (int, any){
		"GET /v1/files/app-passwords": ok(map[string]any{"app_passwords": []any{map[string]any{"id": "apw_1", "label": "MacBook Finder", "scopes": []any{"home:rw"}, "created_at": "2026-12-01T00:00:00Z", "last_used_at": nil}},
			"webdav": map[string]any{"enabled": true, "path": "/dav/"}}),
		"POST /v1/files/app-passwords": func(map[string]any) (int, any) {
			return 201, map[string]any{"id": "apw_2", "username": "usr_1", "label": "Phone", "password": "ABCD-EFGH-JKLM-NPQR-STUV", "shown_once": true}
		},
		"POST /v1/files/app-passwords/apw_1/revoke": ok(map[string]any{"revoked": true, "id": "apw_1"}),
	})
	outHas(t, run(t, "", false, "files", "app-passwords", "list").out, "MacBook Finder", "home:rw", "/dav/")
	r := run(t, "", false, "files", "app-passwords", "create", "--label", "Phone", "--scope", "home:rw", "--scope", "shared:r")
	outHas(t, r.out, "ABCD-EFGH-JKLM-NPQR-STUV", "usr_1", "only this once")
	b := g.sent("POST", "/v1/files/app-passwords")[0].body
	if b["label"] != "Phone" || len(list(b["scopes"])) != 2 {
		t.Fatalf("create body %+v", b)
	}
	if r := run(t, "", false, "files", "app-passwords", "create", "--label", "x", "--scope", "everything"); r.code != ExitUsage {
		t.Fatalf("bad scope %+v", r)
	}
	if r := run(t, "", false, "files", "app-passwords", "create", "--scope", "home:r"); r.code != ExitUsage {
		t.Fatalf("needs a label %+v", r)
	}
	if r := run(t, "", false, "files", "app-passwords", "revoke", "apw_1"); r.code != ExitUsage {
		t.Fatalf("revoke needs --yes %+v", r)
	}
	outHas(t, run(t, "", false, "files", "app-passwords", "revoke", "apw_1", "--yes").out, "Revoked")
	if n := len(g.sent("POST", "/v1/files/app-passwords")); n != 1 {
		t.Fatalf("refused creates reached the box: %d", n)
	}
}

func TestFilesUploadsStatusAndCancel(t *testing.T) {
	g := newRouteGW(t, map[string]func(map[string]any) (int, any){
		"GET /v1/files/uploads/upl_1":    ok(map[string]any{"id": "upl_1", "root": "shared", "path": "/big.iso", "length": 1000.0, "offset": 250.0, "state": "open", "expires_at": "2026-12-07T00:00:00Z"}),
		"DELETE /v1/files/uploads/upl_1": func(map[string]any) (int, any) { return http.StatusNoContent, nil },
	})
	outHas(t, run(t, "", false, "files", "uploads", "status", "upl_1").out, "shared:/big.iso", "open", "250 B of 1.0 KB")
	outHas(t, run(t, "", false, "files", "uploads", "cancel", "upl_1").out, "Cancelled")
	if h := g.header("DELETE", "/v1/files/uploads/upl_1", "Tus-Resumable"); len(h) != 1 || h[0] != "1.0.0" {
		t.Fatalf("cancel must speak tus: %v", h)
	}
}

// tusBox is just enough of the tus server for `files upload`: create, PATCH at the right offset, status.
type tusBox struct {
	mu       sync.Mutex
	meta     string
	got      bytes.Buffer
	length   int
	patches  int
	paceOnce bool
}

func (b *tusBox) serve(t *testing.T) http.HandlerFunc {
	return func(w http.ResponseWriter, r *http.Request) {
		b.mu.Lock()
		defer b.mu.Unlock()
		if r.Header.Get("Authorization") != "Bearer "+ownerTok || r.Header.Get("Tus-Resumable") != "1.0.0" && r.Method != http.MethodGet {
			jsonOut(w, 401, map[string]string{"error": "unauthenticated"})
			return
		}
		switch {
		case r.Method == http.MethodPost && r.URL.Path == "/v1/files/uploads":
			b.meta = r.Header.Get("Upload-Metadata")
			b.length, _ = strconv.Atoi(r.Header.Get("Upload-Length"))
			w.Header().Set("Location", "/v1/files/uploads/upl_01ABC")
			w.Header().Set("Upload-Offset", "0")
			jsonOut(w, 201, map[string]any{"id": "upl_01ABC"})
		case r.Method == http.MethodPatch && r.URL.Path == "/v1/files/uploads/upl_01ABC":
			if b.paceOnce {
				b.paceOnce = false
				w.Header().Set("Retry-After", "1")
				jsonOut(w, 429, map[string]string{"error": "rate_limited"})
				return
			}
			if r.Header.Get("Upload-Offset") != strconv.Itoa(b.got.Len()) || r.Header.Get("Content-Type") != "application/offset+octet-stream" {
				jsonOut(w, 409, map[string]string{"error": "conflict", "message": "offset mismatch"})
				return
			}
			raw, _ := io.ReadAll(r.Body)
			if len(raw) > uploadChunk {
				t.Errorf("a chunk of %d bytes is over the limit", len(raw))
			}
			b.got.Write(raw)
			b.patches++
			w.Header().Set("Upload-Offset", strconv.Itoa(b.got.Len()))
			w.WriteHeader(http.StatusNoContent)
		case r.Method == http.MethodGet && r.URL.Path == "/v1/files/uploads/upl_01ABC":
			sum := sha256.Sum256(b.got.Bytes())
			state := "open"
			if b.got.Len() == b.length {
				state = "done"
			}
			jsonOut(w, 200, map[string]any{"id": "upl_01ABC", "root": "shared", "path": "/docs/report.bin", "length": float64(b.length), "offset": float64(b.got.Len()), "state": state, "sha256": hex.EncodeToString(sum[:])})
		default:
			jsonOut(w, 404, map[string]string{"error": "not_found"})
		}
	}
}

func TestFilesUploadSendsTheWholeFileInChunks(t *testing.T) {
	isolate(t)
	box := &tusBox{paceOnce: true}
	srv := httptest.NewServer(box.serve(t))
	t.Cleanup(srv.Close)
	t.Setenv("ONEMIND_HUB", srv.URL)
	t.Setenv("ONEMIND_TOKEN", ownerTok)
	waited := 0
	old := uploadWait
	uploadWait = func(string) { waited++ }
	t.Cleanup(func() { uploadWait = old })

	data := bytes.Repeat([]byte("onemind!"), (uploadChunk*2+100)/8)
	path := filepath.Join(t.TempDir(), "report.bin")
	if err := os.WriteFile(path, data, 0o600); err != nil {
		t.Fatal(err)
	}
	r := run(t, "", false, "files", "upload", path, "--root", "shared", "--to", "/docs")
	if r.code != 0 {
		t.Fatalf("upload %+v", r)
	}
	outHas(t, r.out, "Uploaded report.bin", "shared:/docs/report.bin")
	if !bytes.Equal(box.got.Bytes(), data) || box.patches != 3 || waited != 1 {
		t.Fatalf("got %d bytes in %d patches (waited %d), want %d in 3", box.got.Len(), box.patches, waited, len(data))
	}
	sum := sha256.Sum256(data)
	for _, want := range []string{"filename " + base64.StdEncoding.EncodeToString([]byte("report.bin")),
		"root " + base64.StdEncoding.EncodeToString([]byte("shared")), "path " + base64.StdEncoding.EncodeToString([]byte("/docs")),
		"sha256 " + base64.StdEncoding.EncodeToString([]byte(hex.EncodeToString(sum[:])))} {
		if !strings.Contains(box.meta, want) {
			t.Fatalf("metadata %q lacks %q", box.meta, want)
		}
	}
	if strings.Contains(box.meta, "overwrite") {
		t.Fatal("overwrite only on --overwrite")
	}
}

func TestFilesUploadRefusesBadInput(t *testing.T) {
	g := newRouteGW(t, map[string]func(map[string]any) (int, any){})
	if r := run(t, "", false, "files", "upload", "/no/such/file", "--root", "shared"); r.code != ExitUsage {
		t.Fatalf("missing file %+v", r)
	}
	if r := run(t, "", false, "files", "upload", t.TempDir(), "--root", "shared"); r.code != ExitUsage {
		t.Fatalf("a folder %+v", r)
	}
	if r := run(t, "", false, "files", "upload", "x"); r.code != ExitUsage {
		t.Fatalf("needs --root %+v", r)
	}
	if len(g.log) != 0 {
		t.Fatalf("refused uploads reached the box: %+v", g.log)
	}
}

func TestFilesUploadResumeRefusesADifferentFile(t *testing.T) {
	newRouteGW(t, map[string]func(map[string]any) (int, any){
		"GET /v1/files/uploads/upl_1": ok(map[string]any{"id": "upl_1", "length": 5.0, "offset": 2.0, "state": "open"}),
	})
	path := filepath.Join(t.TempDir(), "a.txt")
	if err := os.WriteFile(path, []byte("longer than five"), 0o600); err != nil {
		t.Fatal(err)
	}
	if r := run(t, "", false, "files", "upload", path, "--root", "shared", "--resume", "upl_1"); r.code != ExitConflict || !strings.Contains(r.errOut, "different file") {
		t.Fatalf("resume %+v", r)
	}
}
