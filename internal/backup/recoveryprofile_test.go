// SPDX-License-Identifier: Apache-2.0
package backup

import (
	"context"
	"os"
	"path/filepath"
	"slices"
	"strings"
	"testing"
)

// failingReader fails the test if anything reads the kit key.
type failingReader struct{ t *testing.T }

func (r failingReader) Read([]byte) (int, error) {
	r.t.Fatal("the recovery key was read before the refusal")
	return 0, nil
}

func TestRecoveryProfileDefaultsToTheDeveloperHub(t *testing.T) {
	p, err := recoveryProfileFor(Config{})
	if err != nil || p.Name != RecoveryDeveloper {
		t.Fatalf("empty profile = %q, %v; want the developer hub", p.Name, err)
	}
	if _, err := recoveryProfileFor(Config{RecoveryProfile: "laptop"}); err == nil {
		t.Fatal("an unknown profile was accepted")
	}
	c, err := LoadConfig("testdata/image-agent.json")
	if err != nil {
		t.Fatal(err)
	}
	c.RecoveryProfile = "../etc"
	if err := c.Validate(); err == nil || !strings.Contains(err.Error(), "recovery_profile") {
		t.Fatalf("Validate accepted an unknown recovery_profile: %v", err)
	}
}

// The developer hub's paths and service order are the ones the drill proves
// (test/restore-drill). Moving them into a profile must not change them.
func TestDeveloperProfileKeepsTheDrilledPaths(t *testing.T) {
	p := recoveryProfiles[RecoveryDeveloper]
	if p.Etc != "/etc/onemind" || p.AgentConf != "/etc/onemind/backup-agent.json" || p.AgentState != "/var/lib/onemind-backup" ||
		p.GatewayDB != "/var/lib/onemind/onemind.db" || p.AuditLog != "/var/lib/onemind/audit.jsonl" ||
		!slices.Equal(p.Custodians, []string{"/var/lib/onemind/custodian"}) || p.K3sData != "/var/lib/rancher/k3s" ||
		p.KeyDir != "/run" || p.Guard != "/etc/systemd/system/k3s.service.d/box-restore.conf" || p.NotYet != "" {
		t.Fatalf("developer profile changed: %+v", p)
	}
	if p.marker() != "/var/lib/onemind-backup/box-restore.json" || p.lockFile() != "/var/lib/onemind-backup/box-restore.lock" {
		t.Fatalf("marker or lock moved: %s %s", p.marker(), p.lockFile())
	}
	if !slices.Equal(p.Stop, []string{"onemind-gateway-token.timer", "onemind-gateway.service", "onemindd.service", "k3s.service"}) ||
		!slices.Equal(p.Start, []string{"k3s.service", "onemindd.service", "onemind-gateway-token.timer", "onemind-gateway.service"}) {
		t.Fatalf("service order changed: %v %v", p.Stop, p.Start)
	}
	if !p.agentConfInEtc() {
		t.Fatal("the developer settings file moves with /etc/onemind")
	}
}

// Every image path lives on /data: the root file system is read-only.
func TestImageProfileStaysOnData(t *testing.T) {
	p := recoveryProfiles[RecoveryImage]
	paths := append([]string{p.Etc, p.AgentConf, p.AgentState, p.GatewayDB, p.AuditLog, p.K3sData}, p.Custodians...)
	for _, path := range paths {
		if !strings.HasPrefix(path, "/data/") || filepath.Clean(path) != path {
			t.Errorf("%s is not a clean path on /data", path)
		}
	}
	if p.agentConfInEtc() {
		t.Fatal("the image keeps agent.json in the agent's state folder, not in the settings folder")
	}
	if slices.Contains(p.Stop, "onemind-gateway-token.timer") {
		t.Fatal("the image has no gateway token timer")
	}
	if p.NotYet == "" {
		t.Fatal("activation on the image must stay off until the identity step (steps 4-6) lands")
	}
}

func TestImageFixtureIsAnImageInstall(t *testing.T) {
	c, err := LoadConfig("testdata/image-agent.json")
	if err != nil {
		t.Fatal(err)
	}
	if !c.ExactRecovery || c.RecoveryProfile != RecoveryImage {
		t.Fatalf("the image must write the recovery index with the image profile: %v %q", c.ExactRecovery, c.RecoveryProfile)
	}
	if !recoveryProfiles[RecoveryImage].matches(c) {
		t.Fatal("the image's agent.json does not match the image profile")
	}
	// A developer-hub restore never takes an image backup, or the reverse.
	if recoveryProfiles[RecoveryDeveloper].matches(c) {
		t.Fatal("the developer profile accepted an image agent.json")
	}
	c.RecoveryProfile = RecoveryDeveloper
	if recoveryProfiles[RecoveryImage].matches(c) || recoveryProfiles[RecoveryDeveloper].matches(c) {
		t.Fatal("a profile name that disagrees with the paths was accepted")
	}
}

func TestActivationOnTheImageIsRefusedBeforeTheKeyOrDisk(t *testing.T) {
	c, err := LoadConfig("testdata/image-agent.json")
	if err != nil {
		t.Fatal(err)
	}
	stage := t.TempDir()
	_, err = RecoverExactUSB(context.Background(), c, "/no/such/usb", "0123456789ab", "run-1", failingReader{t}, stage, true)
	if err == nil || !strings.Contains(err.Error(), "only stage and verify") {
		t.Fatalf("activation on the image: %v", err)
	}
	if entries, _ := os.ReadDir(stage); len(entries) != 0 {
		t.Fatalf("a refused activation wrote %v", entries)
	}
}

func TestActivationNeedsACleanMatchingInstall(t *testing.T) {
	dev := Config{StateDir: "/var/lib/onemind-backup", DeviceKeyFile: "/var/lib/onemind-backup/secrets/device.key",
		Units: UnitsSpec{K3s: &K3sSpec{StateDB: "/var/lib/rancher/k3s/server/db/state.db"}}}
	if _, err := activationProfile(dev); err != nil {
		t.Fatalf("a clean developer hub was refused: %v", err)
	}
	withTarget := dev
	withTarget.Targets = []Target{{Kind: KindUSB}}
	if _, err := activationProfile(withTarget); err == nil {
		t.Fatal("a box with a backup destination was allowed to activate")
	}
	moved := dev
	moved.StateDir = "/srv/backup"
	if _, err := activationProfile(moved); err == nil {
		t.Fatal("a developer hub with moved agent state was allowed to activate")
	}

	keyFile := filepath.Join(t.TempDir(), "owner.key")
	repo, err := recoveryUSBRepository(dev, "/run/onemind/backup/usb", keyFile)
	if err != nil {
		t.Fatal(err)
	}
	if repo.KeyFile != keyFile {
		t.Fatal("USB repository did not use the temporary owner key")
	}
	if _, err := activationProfile(dev); err != nil {
		t.Fatalf("opening the USB repository made a clean developer hub ineligible: %v", err)
	}
}

func TestRollbackFindsTheOneUnfinishedRestore(t *testing.T) {
	root := t.TempDir()
	dev, img := recoveryProfiles[RecoveryDeveloper], recoveryProfiles[RecoveryImage]
	dev.root, img.root = root, root
	all := []recoveryProfile{dev, img}
	if _, err := unfinishedRestore(all); err == nil || !strings.Contains(err.Error(), "no unfinished") {
		t.Fatalf("no marker: %v", err)
	}
	for _, p := range all {
		if err := os.MkdirAll(filepath.Dir(p.marker()), 0o700); err != nil {
			t.Fatal(err)
		}
	}
	if err := os.WriteFile(img.marker(), []byte("{}"), 0o600); err != nil {
		t.Fatal(err)
	}
	got, err := unfinishedRestore(all)
	if err != nil || got.Name != RecoveryImage {
		t.Fatalf("one marker: %q, %v", got.Name, err)
	}
	if err := os.WriteFile(dev.marker(), []byte("{}"), 0o600); err != nil {
		t.Fatal(err)
	}
	if _, err := unfinishedRestore(all); err == nil || !strings.Contains(err.Error(), "more than one") {
		t.Fatalf("two markers must stop the rollback: %v", err)
	}
}
