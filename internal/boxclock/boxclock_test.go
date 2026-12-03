// SPDX-License-Identifier: Apache-2.0

package boxclock

import (
	"os"
	"path/filepath"
	"runtime"
	"testing"
	"time"
)

func zoneFile(t *testing.T, name string) string {
	t.Helper()
	for _, dir := range []string{"/usr/share/zoneinfo", filepath.Join(runtime.GOROOT(), "lib", "time")} {
		p := filepath.Join(dir, name)
		if _, err := os.Stat(p); err == nil {
			return p
		}
	}
	t.Skip("no tzdata on this machine")
	return ""
}

// The owner sets the zone after onemindd started: the next call must see it, without a restart.
func TestFollowsALinkChangedAfterStart(t *testing.T) {
	dir := t.TempDir()
	link := filepath.Join(dir, "localtime")
	if err := os.Symlink(zoneFile(t, "UTC"), link); err != nil {
		t.Fatal(err)
	}
	at := time.Date(2026, 12, 3, 7, 30, 0, 0, time.UTC) // 02:30 in New York (EST, UTC-5)
	if got := In(link, at); got.Hour() != 7 {
		t.Fatalf("UTC box: hour %d, want 7", got.Hour())
	}
	if err := os.Remove(link); err != nil {
		t.Fatal(err)
	}
	if err := os.Symlink(zoneFile(t, "America/New_York"), link); err != nil {
		t.Fatal(err)
	}
	got := In(link, at)
	if got.Hour() != 2 || got.Minute() != 30 {
		t.Fatalf("New York box: %s, want 02:30", got.Format("15:04"))
	}
	if !got.Equal(at) {
		t.Fatal("the instant must not change, only its zone")
	}
}

func TestMissingFileKeepsTheTime(t *testing.T) {
	at := time.Date(2026, 12, 3, 7, 30, 0, 0, time.UTC)
	if got := In(filepath.Join(t.TempDir(), "none"), at); !got.Equal(at) || got.Location() != time.UTC {
		t.Fatalf("got %v", got)
	}
}
