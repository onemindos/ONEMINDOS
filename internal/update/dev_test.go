// SPDX-License-Identifier: Apache-2.0

package update

import (
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestDevHostOptIn(t *testing.T) {
	dir := t.TempDir()
	image := filepath.Join(dir, "image")
	flag := filepath.Join(dir, "enabled")
	state := filepath.Join(dir, "state")
	write := func(path, value string) {
		t.Helper()
		if err := os.WriteFile(path, []byte(value), 0o600); err != nil {
			t.Fatal(err)
		}
	}
	check := func(want string) {
		t.Helper()
		err := checkDevHost(image, flag, state, func(os.FileInfo) bool { return true })
		if want == "" && err == nil {
			return
		}
		if want == "" || err == nil || !strings.Contains(err.Error(), want) {
			t.Fatalf("checkDevHost returned %v, want %q", err, want)
		}
	}
	check("lab image")
	write(image, "lab-dev-v1\n")
	check("off until enabled")
	write(flag, "enabled\n")
	write(state, `{"role":"leaf"}`)
	check("lab hub")
	write(state, `{"role":"hub"}`)
	check("")
	if err := os.Chmod(flag, 0o666); err != nil {
		t.Fatal(err)
	}
	check("off until enabled")
	if err := os.Rename(flag, flag+".old"); err != nil {
		t.Fatal(err)
	}
	if err := os.Chmod(flag+".old", 0o600); err != nil {
		t.Fatal(err)
	}
	if err := os.Symlink(flag+".old", flag); err != nil {
		t.Fatal(err)
	}
	check("off until enabled")
}

func TestDevUsesImmutableTrustAndFreshMetadata(t *testing.T) {
	const valid = "channel = dev\nurl = https://example.org/dev\n"
	c, err := ParseConfig([]byte(valid))
	if err != nil || c.Policy != PolicyNotify || c.OfflineGrace != 0 {
		t.Fatalf("unexpected dev channel defaults: %+v, %v", c, err)
	}
	for _, setting := range []string{"tuf_root_dir = /data/lab", "os_release = /data/os-release",
		"rauc_conf = /data/rauc.conf", "offline_grace = 1h"} {
		if _, err := ParseConfig([]byte(valid + setting)); err == nil {
			t.Fatalf("unsafe setting accepted: %s", setting)
		}
	}
}
