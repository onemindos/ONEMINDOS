// SPDX-License-Identifier: Apache-2.0

package backup

import (
	"fmt"
	"path/filepath"
	"strings"
)

// Recovery profiles (Lane S, part S-X; final review 2, C-03). A whole-box
// restore replaces live files as root and stops and starts services. Where
// those files live depends on the install: the Debian developer hub keeps
// them in /etc and /var/lib, the OneMind image keeps them on /data.
//
// The paths are fixed here, in code. agent.json only picks a profile by
// name. The restore also writes a backed-up agent.json back to the box, so a
// settings file from a backup can never point a root restore somewhere else.
const (
	RecoveryDeveloper = "developer"
	RecoveryImage     = "image"
)

type recoveryProfile struct {
	Name       string
	Etc        string   // settings folder, replaced whole
	AgentConf  string   // the backup agent's settings file
	AgentState string   // the agent's state folder: restore marker, lock, device key
	GatewayDB  string   // the gateway's SQLite database
	AuditLog   string   // the gateway's audit chain
	Custodians []string // key folders, replaced whole; the first holds the secret-store key
	K3sData    string   // k3s --data-dir
	KeyDir     string   // tmpfs folder where the kit key waits while restic reads it
	Guard      string   // drop-in that keeps services off after a crash mid-restore
	Stop       []string // services stopped before files are replaced, in order
	Start      []string // services started again after a rollback, in order
	// The box's saved name, the k3s node-name pin and the unit that applies the saved name, all inside Etc so they
	// move with it. Empty on an install whose name is the machine's own (the developer hub): a restore there
	// needs the same host name. Set: the restore adopts the backed-up name (recoveryname.go).
	HostnameFile string
	K3sEnv       string
	HostnameUnit string
	// NotYet is empty when this profile may activate a restore. Otherwise it
	// says why not; staging (read and verify only) still works.
	NotYet string

	root string // tests only: live paths resolve under this folder
}

var recoveryProfiles = map[string]recoveryProfile{
	RecoveryDeveloper: {
		Name:       RecoveryDeveloper,
		Etc:        "/etc/onemind",
		AgentConf:  "/etc/onemind/backup-agent.json",
		AgentState: "/var/lib/onemind-backup",
		GatewayDB:  "/var/lib/onemind/onemind.db",
		AuditLog:   "/var/lib/onemind/audit.jsonl",
		Custodians: []string{"/var/lib/onemind/custodian"},
		K3sData:    "/var/lib/rancher/k3s",
		KeyDir:     "/run",
		Guard:      "/etc/systemd/system/k3s.service.d/box-restore.conf",
		Stop:       []string{"onemind-gateway-token.timer", "onemind-gateway.service", "onemindd.service", "k3s.service"},
		Start:      []string{"k3s.service", "onemindd.service", "onemind-gateway-token.timer", "onemind-gateway.service"},
	},
	// The image (os/rootfs/layers/onemind/usr/lib/onemind/onemind_firstboot.py Paths, and the k3s unit's
	// --data-dir). test/unit/test_image_backups.py checks these against the image's own files.
	RecoveryImage: {
		Name:       RecoveryImage,
		Etc:        "/data/onemind/etc",
		AgentConf:  "/data/onemind/backup/agent.json",
		AgentState: "/data/onemind/backup",
		GatewayDB:  "/data/onemind/gateway/onemind.db",
		AuditLog:   "/data/onemind/gateway/audit.jsonl",
		// The gateway's secret-store key ($ONEMIND_DATA_DIR/custodian), then the backup job key.
		Custodians: []string{"/data/onemind/gateway/custodian", "/data/onemind/custodian"},
		K3sData:    "/data/k3s",
		KeyDir:     "/run/onemind/box-recovery",
		Guard:      "/usr/lib/systemd/system/k3s.service.d/40-onemind-box-restore.conf",
		Stop:       []string{"onemind-gateway.service", "onemindd.service", "k3s.service"},
		Start:      []string{"k3s.service", "onemindd.service", "onemind-gateway.service"},
		// internal/host/rename.go DefaultHostnameFile and DefaultK3sEnv (this package cannot import host).
		HostnameFile: "/data/onemind/etc/hostname",
		K3sEnv:       "/data/onemind/etc/k3s.env",
		HostnameUnit: "onemind-hostname.service",
		NotYet: "activating a whole-box restore on the OneMind image waits for the identity step " +
			"(box CA, mesh, first-boot state and the restore boot guard); this run can only stage and verify the backup",
	},
}

// recoveryProfileFor returns the profile agent.json names. An empty name is
// the developer hub, so agent.json files written before profiles keep working.
func recoveryProfileFor(cfg Config) (recoveryProfile, error) {
	name := cfg.RecoveryProfile
	if name == "" {
		name = RecoveryDeveloper
	}
	p, ok := recoveryProfiles[name]
	if !ok {
		return recoveryProfile{}, fmt.Errorf("recovery_profile must be %q or %q, got %q", RecoveryDeveloper, RecoveryImage, cfg.RecoveryProfile)
	}
	return p, nil
}

// live is where a path of this profile is on the running box.
func (p recoveryProfile) live(path string) string { return filepath.Join(p.root, path) }

func (p recoveryProfile) marker() string   { return p.live(p.AgentState + "/box-restore.json") }
func (p recoveryProfile) lockFile() string { return p.live(p.AgentState + "/box-restore.lock") }
func (p recoveryProfile) deviceKey() string {
	return p.AgentState + "/secrets/device.key"
}
func (p recoveryProfile) k3sDB() string { return p.K3sData + "/server/db/state.db" }

// matches says whether the agent settings describe this install.
func (p recoveryProfile) matches(cfg Config) bool {
	name := cfg.RecoveryProfile
	if name == "" {
		name = RecoveryDeveloper
	}
	return name == p.Name && cfg.StateDir == p.AgentState && cfg.DeviceKeyFile == p.deviceKey() &&
		cfg.Units.K3s != nil && cfg.Units.K3s.StateDB == p.k3sDB()
}

// agentConfInEtc is true when the settings file moves with the settings folder.
func (p recoveryProfile) agentConfInEtc() bool {
	return strings.HasPrefix(p.AgentConf, p.Etc+"/")
}
