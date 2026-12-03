// SPDX-License-Identifier: Apache-2.0

package update

import (
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

// deadMirror is a loopback URL nothing listens on (connection refused).
func deadMirror(t *testing.T) string {
	t.Helper()
	s := httptest.NewServer(http.NotFoundHandler())
	u := s.URL
	s.Close()
	return u
}

// serveCopy copies the fixture repo, letting edit change or drop (nil) each
// file, and serves the copy over HTTP.
func (f *fixture) serveCopy(edit func(name string, b []byte) []byte) string {
	f.t.Helper()
	dst := filepath.Join(f.t.TempDir(), "mirror")
	if err := os.MkdirAll(dst, 0o755); err != nil {
		f.t.Fatal(err)
	}
	ents, err := os.ReadDir(f.served)
	if err != nil {
		f.t.Fatal(err)
	}
	for _, e := range ents {
		if e.IsDir() {
			continue
		}
		b, err := os.ReadFile(filepath.Join(f.served, e.Name()))
		if err != nil {
			f.t.Fatal(err)
		}
		if b = edit(e.Name(), b); b == nil {
			continue
		}
		if err := os.WriteFile(filepath.Join(dst, e.Name()), b, 0o644); err != nil {
			f.t.Fatal(err)
		}
	}
	s := httptest.NewServer(http.FileServer(http.Dir(dst)))
	f.t.Cleanup(s.Close)
	return s.URL
}

func (f *fixture) useMirrors(m ...string) {
	f.t.Helper()
	f.cfg.Mirrors = m
	f.eng.Mirror = ""
}

func TestMirrorsFallBackFromUnreachableFirst(t *testing.T) {
	f := newFixture(t, "security", "window = any\n")
	f.add("vm", "0.1.1", true)
	f.publish(0)
	dead := deadMirror(t)
	f.useMirrors(dead, f.srv.URL)
	res, err := f.run(ModeApply)
	if err != nil {
		t.Fatal(err)
	}
	if res.Decision != DecideInstall {
		t.Fatalf("decision %s", res.Decision)
	}
	wantCalls(t, f.calls, "snapshot 0.1.0->0.1.1", "install onemind-vm-0.1.1.raucb", "reboot")
	if st := f.status(); st.Mirror != f.srv.URL {
		t.Fatalf("recorded mirror %q, want %q", st.Mirror, f.srv.URL)
	}
}

func TestMirrorServingTamperedMetadataIsRefusedAndNextTried(t *testing.T) {
	f := newFixture(t, "security", "window = any\n")
	f.add("vm", "0.1.1", true)
	f.publish(0)
	changed := false
	evil := f.serveCopy(func(name string, b []byte) []byte {
		if strings.Contains(name, "targets") && strings.HasSuffix(name, ".json") {
			if n := strings.ReplaceAll(string(b), "0.1.1", "0.1.9"); n != string(b) {
				changed = true
				return []byte(n)
			}
		}
		return b
	})
	if !changed {
		t.Fatal("fixture has no targets metadata to tamper with")
	}
	f.useMirrors(evil, f.srv.URL)
	if _, err := f.run(ModeApply); err != nil {
		t.Fatal(err)
	}
	wantCalls(t, f.calls, "snapshot 0.1.0->0.1.1", "install onemind-vm-0.1.1.raucb", "reboot")
	if st := f.status(); st.Mirror != f.srv.URL {
		t.Fatalf("recorded mirror %q, want the honest one %q", st.Mirror, f.srv.URL)
	}
}

func TestOnlyTamperedMirrorsInstallsNothing(t *testing.T) {
	f := newFixture(t, "security", "window = any\n")
	f.add("vm", "0.1.1", true)
	f.publish(0)
	evil := f.serveCopy(func(name string, b []byte) []byte {
		if strings.Contains(name, "targets") {
			return []byte(strings.ReplaceAll(string(b), "0.1.1", "0.1.9"))
		}
		return b
	})
	dead := deadMirror(t)
	f.useMirrors(dead, evil)
	_, err := f.run(ModeApply)
	if err == nil || !strings.Contains(err.Error(), dead) || !strings.Contains(err.Error(), evil) {
		t.Fatalf("err = %v, want both mirrors named", err)
	}
	wantCalls(t, f.calls)
	if st := f.status(); st.Mirror != "" {
		t.Fatalf("recorded mirror %q after total failure", st.Mirror)
	}
}

func TestOfflineDirectoryMirrorInConfigList(t *testing.T) {
	f := newFixture(t, "security", "window = any\n")
	f.srv.Close()
	f.add("vm", "0.1.1", true)
	usb := f.usbStick(2 * day)
	f.useMirrors(deadMirror(t), filepath.Join(f.dir, "unplugged"), usb)
	if _, err := f.run(ModeApply); err != nil {
		t.Fatal(err)
	}
	wantCalls(t, f.calls, "snapshot 0.1.0->0.1.1", "install onemind-vm-0.1.1.raucb", "reboot")
	st := f.status()
	if st.Mirror != usb || len(st.Warnings) == 0 || !strings.Contains(st.Warnings[0], "mirror") {
		t.Fatalf("status %+v", st)
	}
}

// Metadata verifies on the first mirror but its bundle is missing: the bundle
// comes from the next mirror, checked against the same signed hashes.
func TestBundleDownloadFallsBackToNextMirror(t *testing.T) {
	f := newFixture(t, "security", "window = any\n")
	f.add("vm", "0.1.1", true)
	f.publish(0)
	noBundles := f.serveCopy(func(name string, b []byte) []byte {
		if strings.HasSuffix(name, ".raucb") {
			return nil
		}
		return b
	})
	f.useMirrors(noBundles, f.srv.URL)
	if _, err := f.run(ModeApply); err != nil {
		t.Fatal(err)
	}
	wantCalls(t, f.calls, "snapshot 0.1.0->0.1.1", "install onemind-vm-0.1.1.raucb", "reboot")
	if st := f.status(); st.Mirror != f.srv.URL {
		t.Fatalf("recorded mirror %q, want %q", st.Mirror, f.srv.URL)
	}
}

func TestMirrorTimeoutSkipsSlowHost(t *testing.T) {
	f := newFixture(t, "security", "window = any\n")
	f.add("vm", "0.1.1", true)
	f.publish(0)
	release := make(chan struct{})
	slow := httptest.NewServer(http.HandlerFunc(func(http.ResponseWriter, *http.Request) { <-release }))
	t.Cleanup(func() { close(release); slow.Close() })
	f.useMirrors(slow.URL, f.srv.URL)
	f.cfg.MirrorTimeout = 200 * time.Millisecond
	if _, err := f.run(ModeCheck); err != nil {
		t.Fatal(err)
	}
	if st := f.status(); st.Mirror != f.srv.URL {
		t.Fatalf("recorded mirror %q", st.Mirror)
	}
}

func TestParseMirrors(t *testing.T) {
	base := "channel = security\nurl = https://example.org/s\n"
	c, err := ParseConfig([]byte(base))
	if err != nil || len(c.Mirrors) != 0 || c.MirrorTimeout != 30*time.Second {
		t.Fatalf("default: %+v %v", c, err)
	}
	c, err = ParseConfig([]byte(base + "mirrors = https://a.example/s, /media/usb/onemind/ http://127.0.0.1:8080/s\nmirror_timeout = 5s\n"))
	if err != nil {
		t.Fatal(err)
	}
	want := []string{"https://a.example/s", "/media/usb/onemind", "http://127.0.0.1:8080/s"}
	if strings.Join(c.Mirrors, "|") != strings.Join(want, "|") || c.MirrorTimeout != 5*time.Second {
		t.Fatalf("got %q %v", c.Mirrors, c.MirrorTimeout)
	}
	for _, bad := range []string{"mirrors = http://192.0.2.1/s", "mirrors = ftp://x/y", "mirrors = https://u:p@a.example/s",
		"mirrors = /", "mirrors = https://a.example/s, https://a.example/s/", "mirrors = ", "mirrors = relative/dir", "mirror_timeout = 0s"} {
		if _, err := ParseConfig([]byte(base + bad + "\n")); err == nil {
			t.Errorf("%q accepted", bad)
		}
	}
}
