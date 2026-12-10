// SPDX-License-Identifier: Apache-2.0

package update

import (
	"net/http"
	"net/http/httptest"
	"os"
	"path"
	"path/filepath"
	"strings"
	"testing"
)

// The storage migration (#2077) keeps signed metadata at the channel origin
// and sets targets_url to a separate HTTPS origin for the bundle objects.
func TestSignedUpdateWithSeparateBundleOrigin(t *testing.T) {
	const board = "x86_64-efi"
	const version = "0.1.20261208232607"

	for _, tc := range []struct {
		name    string
		payload string
		wantErr string
	}{
		{name: "signed bytes", payload: string(bundle(version))},
		{name: "wrong digest", payload: string(bundle("0.1.20261208232608")), wantErr: "sha256 mismatch"},
		{name: "wrong length", payload: "short bundle", wantErr: "signed length"},
	} {
		t.Run(tc.name, func(t *testing.T) {
			targetName := "onemind-" + board + "-" + version + ".raucb"
			bundles := httptest.NewTLSServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
				if r.URL.Path != "/releases/"+board+"/"+version+"/"+targetName {
					t.Errorf("unexpected bundle origin request: %s", r.URL.Path)
					http.NotFound(w, r)
					return
				}
				_, _ = w.Write([]byte(tc.payload))
			}))
			defer bundles.Close()

			f := newFixture(t, ChannelSecurity, "window = any\ntargets_url = "+bundles.URL+"/releases/{path}\n")
			f.write("os-release", "ONEMIND_VERSION="+curVersion+"\nONEMIND_BOARD="+board+"\n")
			f.write("system.conf", "[system]\ncompatible=onemind-"+board+"\nbootloader=efi\n")
			target := f.add(board, version, true)
			f.publish(0)
			// The metadata origin cannot serve the bundle, even as a fallback.
			if err := os.Remove(filepath.Join(f.served, path.Base(target))); err != nil {
				t.Fatal(err)
			}
			files := http.FileServer(http.Dir(f.served))
			channel := httptest.NewTLSServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
				if strings.HasSuffix(r.URL.Path, ".raucb") {
					t.Errorf("bundle requested from the metadata origin: %s", r.URL.Path)
					http.NotFound(w, r)
					return
				}
				files.ServeHTTP(w, r)
			}))
			defer channel.Close()
			f.cfg.URL, f.eng.HTTP = channel.URL, channel.Client()

			result, err := f.run(ModeScheduled)
			if tc.wantErr != "" {
				if err == nil || !strings.Contains(err.Error(), tc.wantErr) {
					t.Fatalf("error = %v, want %s", err, tc.wantErr)
				}
				wantCalls(t, f.calls)
				return
			}
			if err != nil {
				t.Fatal(err)
			}
			if result.Candidate == nil || result.Candidate.Meta.Version != version {
				t.Fatalf("candidate = %+v, want version %s", result.Candidate, version)
			}
			wantCalls(t, f.calls, "snapshot "+curVersion+"->"+version, "install "+targetName, "reboot")
		})
	}
}
