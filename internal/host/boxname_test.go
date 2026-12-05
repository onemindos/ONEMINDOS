// SPDX-License-Identifier: Apache-2.0

package host

import (
	"os"
	"path/filepath"
	"strings"
	"testing"
)

const (
	idBox1 = "4c2a9f0e8b7d4e1f9a3b6c5d2e1f0a9b"
	idBox2 = "d1e2f3a4b5c6d7e8f9a0b1c2d3e4f5a6"
)

// #1719: every box kept the image's name "onemind", so two boxes on one LAN fought over onemind.local.
// The default name comes from the box's own machine id: the same id always gives the same name, two ids two names.
func TestDefaultBoxNameIsUniqueAndStable(t *testing.T) {
	a, err := DefaultBoxName(idBox1)
	if err != nil {
		t.Fatal(err)
	}
	b, err := DefaultBoxName(idBox2)
	if err != nil {
		t.Fatal(err)
	}
	if a == b {
		t.Fatalf("two boxes got the same name %q", a)
	}
	for _, n := range []string{a, b} {
		if n == "onemind" || !strings.HasPrefix(n, "onemind-") || len(n) != len("onemind-")+6 || !hostnameRe.MatchString(n) {
			t.Fatalf("name %q is not onemind-<6 chars> as a DNS label", n)
		}
	}
	again, _ := DefaultBoxName(strings.ToUpper(idBox1) + "\n")
	if again != a {
		t.Fatalf("same machine id gave %q then %q", a, again)
	}
	for _, bad := range []string{"", "uninitialized", strings.Repeat("0", 32), "4c2a9f0e8b7d4e1f9a3b6c5d2e1f0a9", idBox1 + "00", "zz2a9f0e8b7d4e1f9a3b6c5d2e1f0a9b"} {
		if n, err := DefaultBoxName(bad); err == nil {
			t.Fatalf("machine id %q gave a name %q", bad, n)
		}
	}
}

func seedDirs(t *testing.T, machineID string) (name, saved, etcID, state string) {
	t.Helper()
	d := t.TempDir()
	saved, etcID, state = filepath.Join(d, "state-machine-id"), filepath.Join(d, "etc-machine-id"), filepath.Join(d, "firstboot", "state.json")
	if machineID != "" {
		if err := os.WriteFile(etcID, []byte(machineID+"\n"), 0o644); err != nil {
			t.Fatal(err)
		}
	}
	return filepath.Join(d, "onemind", "etc", "hostname"), saved, etcID, state
}

// Two boxes from the same image, first boot: each saves its own name before avahi starts, and applying it
// afterwards gives each box that name (so <name>.local, the box CA and the join QR follow).
func TestSeedHostnameGivesTwoBoxesTwoNames(t *testing.T) {
	var got []string
	for _, id := range []string{idBox1, idBox2} {
		file, saved, etcID, state := seedDirs(t, id)
		n, err := SeedHostname(file, []string{saved, etcID}, []string{state})
		if err != nil || n == "" {
			t.Fatalf("seed: %q %v", n, err)
		}
		var set string
		applied, err := ApplyHostname(file, filepath.Join(t.TempDir(), "hosts"), func(s string) error { set = s; return nil })
		if err != nil || applied != n || set != n {
			t.Fatalf("applied %q (set %q), want %q: %v", applied, set, n, err)
		}
		got = append(got, n)
	}
	if got[0] == got[1] || got[0] == "onemind" || got[1] == "onemind" {
		t.Fatalf("names %v", got)
	}
}

// The name never changes after it is saved: a later boot (or a new machine id) keeps it, and the owner's own
// name (written by a rename to the same file) always wins.
func TestSeedHostnameNeverReplacesASavedName(t *testing.T) {
	file, saved, etcID, state := seedDirs(t, idBox1)
	first, err := SeedHostname(file, []string{saved, etcID}, []string{state})
	if err != nil || first == "" {
		t.Fatal(first, err)
	}
	if err := os.WriteFile(etcID, []byte(idBox2+"\n"), 0o644); err != nil {
		t.Fatal(err)
	}
	if n, err := SeedHostname(file, []string{saved, etcID}, []string{state}); err != nil || n != "" {
		t.Fatalf("second seed wrote %q (%v)", n, err)
	}
	if b, _ := os.ReadFile(file); strings.TrimSpace(string(b)) != first {
		t.Fatalf("saved name changed to %q", b)
	}
	if err := os.WriteFile(file, []byte("kitchen\n"), 0o644); err != nil {
		t.Fatal(err)
	}
	if n, _ := SeedHostname(file, []string{saved, etcID}, []string{state}); n != "" {
		t.Fatalf("seed replaced the owner's name with %q", n)
	}
	if b, _ := os.ReadFile(file); strings.TrimSpace(string(b)) != "kitchen" {
		t.Fatalf("owner's name lost: %q", b)
	}
}

// The machine id the box keeps on /data (onemind-machine-id.service) is preferred over this boot's /etc/machine-id.
func TestSeedHostnamePrefersTheKeptMachineID(t *testing.T) {
	file, saved, etcID, state := seedDirs(t, idBox2)
	if err := os.WriteFile(saved, []byte(idBox1+"\n"), 0o644); err != nil {
		t.Fatal(err)
	}
	n, err := SeedHostname(file, []string{saved, etcID}, []string{state})
	want, _ := DefaultBoxName(idBox1)
	if err != nil || n != want {
		t.Fatalf("seed %q (%v), want %q", n, err, want)
	}
}

// A box that finished first boot under the image's name keeps it (an update must not rename a box its phone,
// desktop, certificate and k3s node already know), and without a usable machine id nothing is invented.
func TestSeedHostnameLeavesSetUpBoxesAndUnknownIDsAlone(t *testing.T) {
	file, saved, etcID, state := seedDirs(t, idBox1)
	if err := os.MkdirAll(filepath.Dir(state), 0o755); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(state, []byte("{}\n"), 0o644); err != nil {
		t.Fatal(err)
	}
	if n, err := SeedHostname(file, []string{saved, etcID}, []string{state}); err != nil || n != "" {
		t.Fatalf("set-up box seeded %q (%v)", n, err)
	}
	if _, err := os.Stat(file); !os.IsNotExist(err) {
		t.Fatalf("a name file appeared on a set-up box: %v", err)
	}
	file, saved, etcID, state = seedDirs(t, "")
	if n, err := SeedHostname(file, []string{saved, etcID}, []string{state}); err == nil || n != "" {
		t.Fatalf("no machine id: seeded %q (%v)", n, err)
	}
	if _, err := os.Stat(file); !os.IsNotExist(err) {
		t.Fatal("a name was invented without a machine id")
	}
}
