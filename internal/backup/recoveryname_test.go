// SPDX-License-Identifier: Apache-2.0

package backup

import (
	"os"
	"path/filepath"
	"strings"
	"testing"
)

// Whole-box restore adopts the backed-up box's name (#1719 follow-up). Since #1720 every image box names itself
// onemind-<6 characters> from its machine id, so a factory-reset or replacement box never has the name of the box
// that was backed up. The restore used to refuse unless the two matched; now it writes the old name and the k3s
// node pin into the settings folder it restores, so the restored box is the old box by name and by node.

// imageStage is a staged image backup whose settings folder holds the given files (path relative to the folder).
func imageStage(t *testing.T, files map[string]string) (recoveryProfile, string) {
	t.Helper()
	prof := recoveryProfiles[RecoveryImage]
	root, err := filepath.EvalSymlinks(t.TempDir()) // macOS: /var is a symlink, which safeParent refuses
	if err != nil {
		t.Fatal(err)
	}
	system := filepath.Join(root, "system")
	etc := filepath.Join(system, prof.Etc)
	if err := os.MkdirAll(etc, 0o700); err != nil {
		t.Fatal(err)
	}
	for name, body := range files {
		if err := os.WriteFile(filepath.Join(etc, name), []byte(body), 0o644); err != nil {
			t.Fatal(err)
		}
	}
	return prof, system
}

func stagedFile(t *testing.T, system, path string) string {
	t.Helper()
	b, err := os.ReadFile(filepath.Join(system, path))
	if err != nil {
		t.Fatalf("%s: %v", path, err)
	}
	return string(b)
}

func TestImageProfileKeepsTheBoxNameInTheRestoredSettings(t *testing.T) {
	p := recoveryProfiles[RecoveryImage]
	for _, f := range []string{p.HostnameFile, p.K3sEnv} {
		if !strings.HasPrefix(f, p.Etc+"/") {
			t.Errorf("%s must be inside %s so it moves with the restored settings", f, p.Etc)
		}
	}
	if p.HostnameUnit == "" {
		t.Error("the image needs a unit that applies the adopted name")
	}
	if d := recoveryProfiles[RecoveryDeveloper]; d.HostnameFile != "" || d.K3sEnv != "" || d.HostnameUnit != "" {
		t.Error("the developer hub's name is the machine's own; the restore must not write one")
	}
}

// A Dec-4 box was never renamed and had no saved name: it was "onemind" and so is its k3s node.
func TestRestoreOfAnOldOnemindBackupOntoANewNameBox(t *testing.T) {
	prof, system := imageStage(t, map[string]string{"gateway.env": "ONEMIND_NET_BOX_NAME=onemind\n"})
	name, err := adoptRecoveryName(prof, system, "onemind\n", "onemind-bbbbbb")
	if err != nil || name != "onemind" {
		t.Fatalf("adopt = %q, %v; want onemind", name, err)
	}
	if got := stagedFile(t, system, prof.HostnameFile); got != "onemind\n" {
		t.Fatalf("saved name = %q", got)
	}
	if got := stagedFile(t, system, prof.K3sEnv); got != "K3S_NODE_NAME=onemind\n" {
		t.Fatalf("node pin = %q", got)
	}
}

func TestRestoreOfANewNameBackupOntoAnotherNewNameBox(t *testing.T) {
	prof, system := imageStage(t, map[string]string{"hostname": "onemind-aaaaaa\n"})
	name, err := adoptRecoveryName(prof, system, "onemind-aaaaaa", "onemind-bbbbbb")
	if err != nil || name != "onemind-aaaaaa" {
		t.Fatalf("adopt = %q, %v; want onemind-aaaaaa", name, err)
	}
	if got := stagedFile(t, system, prof.HostnameFile); got != "onemind-aaaaaa\n" {
		t.Fatalf("saved name = %q", got)
	}
	if got := stagedFile(t, system, prof.K3sEnv); got != "K3S_NODE_NAME=onemind-aaaaaa\n" {
		t.Fatalf("node pin = %q", got)
	}
}

func TestRestoreOntoTheSameBox(t *testing.T) {
	prof, system := imageStage(t, map[string]string{"hostname": "onemind-aaaaaa\n"})
	name, err := adoptRecoveryName(prof, system, "onemind-aaaaaa", "onemind-aaaaaa")
	if err != nil || name != "onemind-aaaaaa" {
		t.Fatalf("adopt = %q, %v", name, err)
	}
}

// A box the owner renamed keeps its chosen name, and its existing node pin (with any other lines) stays as it was.
func TestRestoreOfARenamedBoxKeepsItsNameAndPin(t *testing.T) {
	pin := "# kept\nK3S_NODE_NAME=onemind-aaaaaa\n"
	prof, system := imageStage(t, map[string]string{"hostname": "garage\n", "k3s.env": pin})
	name, err := adoptRecoveryName(prof, system, "onemind-aaaaaa", "onemind-bbbbbb")
	if err != nil || name != "garage" {
		t.Fatalf("adopt = %q, %v; want garage", name, err)
	}
	if got := stagedFile(t, system, prof.K3sEnv); got != pin {
		t.Fatalf("node pin changed to %q", got)
	}
}

func TestRestoreRefusesOnlyWhenTheNameCannotBeAdopted(t *testing.T) {
	cases := []struct {
		name  string
		files map[string]string
		nodes string
		want  string
	}{
		{"no node", nil, "", "exactly one Kubernetes node"},
		{"two nodes", nil, "a\nb\n", "exactly one Kubernetes node"},
		{"pin disagrees", map[string]string{"hostname": "garage\n", "k3s.env": "K3S_NODE_NAME=other\n"}, "onemind-aaaaaa", "does not match"},
		{"bad saved name", map[string]string{"hostname": "Not A Name\n"}, "onemind", "not a host name"},
		{"node is no host name", nil, "box.example", "not a host name"},
	}
	for _, c := range cases {
		t.Run(c.name, func(t *testing.T) {
			prof, system := imageStage(t, c.files)
			if _, err := adoptRecoveryName(prof, system, c.nodes, "onemind-bbbbbb"); err == nil || !strings.Contains(err.Error(), c.want) {
				t.Fatalf("err = %v, want it to say %q", err, c.want)
			}
		})
	}
}

func TestRestoreRefusesASymlinkedSavedName(t *testing.T) {
	prof, system := imageStage(t, nil)
	target := filepath.Join(t.TempDir(), "elsewhere")
	if err := os.WriteFile(target, []byte("onemind\n"), 0o644); err != nil {
		t.Fatal(err)
	}
	if err := os.Symlink(target, filepath.Join(system, prof.HostnameFile)); err != nil {
		t.Fatal(err)
	}
	if _, err := adoptRecoveryName(prof, system, "onemind", "onemind-bbbbbb"); err == nil {
		t.Fatal("a symlinked saved name was followed")
	}
}

// The developer hub keeps the machine's own name: the restore still needs it to match, and says how to fix it.
func TestDeveloperHubNeedsTheSameHostName(t *testing.T) {
	prof := recoveryProfiles[RecoveryDeveloper]
	system := t.TempDir()
	if name, err := adoptRecoveryName(prof, system, "hub\n", "hub"); err != nil || name != "hub" {
		t.Fatalf("matching name refused: %q, %v", name, err)
	}
	_, err := adoptRecoveryName(prof, system, "hub", "other")
	if err == nil || !strings.Contains(err.Error(), "hostnamectl set-hostname hub") {
		t.Fatalf("err = %v", err)
	}
	if entries, _ := os.ReadDir(system); len(entries) != 0 {
		t.Fatalf("the developer restore wrote %v", entries)
	}
}
