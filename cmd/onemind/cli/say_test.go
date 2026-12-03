// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"bytes"
	"encoding/json"
	"path/filepath"
	"strings"
	"testing"
)

func runSay(t *testing.T, args ...string) (string, error) {
	t.Helper()
	var out bytes.Buffer
	root, _ := NewRoot(Env{Stdout: &out, Stderr: &out, Stdin: strings.NewReader("")})
	root.SetArgs(args)
	err := root.Execute()
	return out.String(), err
}

func TestSayOnOffVolumeAndStatus(t *testing.T) {
	f := "--settings-file=" + filepath.Join(t.TempDir(), "say", "settings.json")
	if out, err := runSay(t, "say", "status", f); err != nil || !strings.Contains(out, "off, volume 60") {
		t.Fatalf("fresh box: %q %v", out, err)
	}
	if out, err := runSay(t, "say", "on", f); err != nil || !strings.Contains(out, "on, volume 60") {
		t.Fatalf("on: %q %v", out, err)
	}
	if _, err := runSay(t, "say", "volume", "35", f); err != nil {
		t.Fatal(err)
	}
	out, err := runSay(t, "--json", "say", "status", f)
	var got struct {
		Enabled bool
		Volume  int
	}
	if err != nil || json.Unmarshal([]byte(out), &got) != nil || !got.Enabled || got.Volume != 35 {
		t.Fatalf("status: %q %v", out, err)
	}
	for _, bad := range []string{"101", "-1", "loud"} {
		if _, err := runSay(t, "say", "volume", bad, f); err == nil {
			t.Fatalf("volume %s must be refused", bad)
		}
	}
}

func TestSayRefusesWhileOffAndRunsNothing(t *testing.T) {
	f := "--settings-file=" + filepath.Join(t.TempDir(), "settings.json")
	if _, err := runSay(t, "say", "front door open; reboot", f); err == nil || !strings.Contains(err.Error(), "off") {
		t.Fatalf("while off the command must say so: %v", err)
	}
}
