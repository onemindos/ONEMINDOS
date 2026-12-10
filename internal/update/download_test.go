// SPDX-License-Identifier: Apache-2.0

package update

import (
	"errors"
	"os"
	"path"
	"path/filepath"
	"strings"
	"testing"
)

func TestInterruptedBundleDoesNotBlockSpaceCheck(t *testing.T) {
	const version = "0.1.1"
	for _, tc := range []struct {
		name          string
		roomAfterDrop uint64
		wantInstall   bool
	}{
		{name: "fits after cleanup", roomAfterDrop: freeMargin + uint64(len(bundle(version))), wantInstall: true},
		{name: "still too large", roomAfterDrop: freeMargin},
	} {
		t.Run(tc.name, func(t *testing.T) {
			f := newFixture(t, ChannelSecurity, "window = any\n")
			target := f.add("vm", version, true)
			f.publish(0)
			if err := os.MkdirAll(f.cfg.DownloadDir, 0o700); err != nil {
				t.Fatal(err)
			}
			part := filepath.Join(f.cfg.DownloadDir, path.Base(target)+".part")
			if err := os.WriteFile(part, []byte("bundle "), 0o600); err != nil {
				t.Fatal(err)
			}
			f.eng.Free = func(dir string) (uint64, error) {
				if dir != f.cfg.DownloadDir {
					t.Errorf("space check used %q, want %q", dir, f.cfg.DownloadDir)
				}
				info, err := os.Stat(part)
				switch {
				case err == nil:
					return tc.roomAfterDrop - uint64(info.Size()), nil
				case errors.Is(err, os.ErrNotExist):
					return tc.roomAfterDrop, nil
				default:
					t.Fatalf("stat interrupted bundle: %v", err)
					return 0, err
				}
			}

			_, err := f.run(ModeScheduled)
			if tc.wantInstall {
				if err != nil {
					t.Fatalf("retry after interruption: %v", err)
				}
				wantCalls(t, f.calls, "snapshot 0.1.0->0.1.1", "install onemind-vm-0.1.1.raucb", "reboot")
			} else {
				if err == nil || !strings.Contains(err.Error(), "not enough space") {
					t.Fatalf("error = %v, want not enough space", err)
				}
				wantCalls(t, f.calls)
			}
			if _, err := os.Stat(part); !errors.Is(err, os.ErrNotExist) {
				t.Fatalf("interrupted download remained after retry: %v", err)
			}
		})
	}
}
