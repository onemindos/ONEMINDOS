// SPDX-License-Identifier: Apache-2.0

package backup

import (
	"crypto/sha256"
	"encoding/binary"
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"regexp"
	"time"
)

// Target kinds (BACKUPS.md §4).
const (
	KindUSB  = "usb"  // local path on a disk found by filesystem UUID
	KindNode = "node" // another OneMind node running rest-server
	KindS3   = "s3"   // any S3-compatible endpoint
)

// Config is the agent's settings file (default /data/onemind/backup/agent.json).
// The gateway coordinator (BACKUPS.md K3) writes it; secrets are never inline,
// only paths to files in the secret store.
type Config struct {
	BoxID      string `json:"box_id"`  // instance id, tag box=<id>
	NodeID     string `json:"node_id"` // restic --host, tag node=<id>
	Generation int    `json:"generation"`
	// ExactRecovery writes a complete-run index for supported clean-box restores.
	ExactRecovery bool `json:"exact_recovery,omitempty"`
	// RecoveryProfile names where a whole-box restore finds the live files:
	// "developer" (the default) or "image" (recoveryprofile.go).
	RecoveryProfile string `json:"recovery_profile,omitempty"`

	StateDir   string `json:"state_dir"`   // state.json and hook staging
	ScratchDir string `json:"scratch_dir"` // verified-restore scratch space

	Restic        ResticConfig `json:"restic"`
	SQLite3Binary string       `json:"sqlite3_binary"` // for online SQLite copies

	// DeviceKeyFile holds the repository device key (BACKUPS.md §5.1).
	DeviceKeyFile string `json:"device_key_file"`

	Schedule  Schedule  `json:"schedule"`
	Retention Retention `json:"retention"`
	Targets   []Target  `json:"targets"`
	Units     UnitsSpec `json:"units"`

	// Listen is informational. The agent has no listener of its own: its API is mounted on
	// onemindd's loopback :7480 mux under /api/v1/backup/ (service.go), and the handler refuses
	// non-loopback callers.
	Listen string `json:"listen"`
	// JobPubKeyFile is the gateway's Ed25519 job public key (PEM). Without
	// it, signed jobs (restore, browse, configure) are refused.
	JobPubKeyFile string `json:"job_pubkey_file"`
	// JobNodeID is set on a joined machine (D-029): the agent then takes only
	// onemind.job/v2 jobs addressed to this machine, which its node backup
	// listener forwards; the hub's agent (empty) takes v1 from its gateway.
	// Empty in agent.json means: ONEMIND_NODE_ID when ONEMIND_NODE_ROLE=node.
	JobNodeID string `json:"job_node_id,omitempty"`
	// StorageRoots are the local-path provisioner folders that hold app
	// volumes (<root>/<pv>_<namespace>_<claim>). App volumes named by the
	// gateway must resolve under one of them.
	StorageRoots []string `json:"storage_roots"`
	// CopyRoot is where a restore into a new folder may land: the Files root
	// (ONEMIND_FILES_ROOT on the image). Default /data/onemind/files.
	CopyRoot string `json:"copy_root,omitempty"`
}

// ResticConfig locates the pinned restic binary.
type ResticConfig struct {
	Binary   string `json:"binary"`
	CacheDir string `json:"cache_dir"`
	// SkipPinCheck allows an unpinned binary (tests and development only).
	SkipPinCheck bool `json:"skip_pin_check"`
}

// Schedule sets when jobs run (BACKUPS.md §3). Minute < 0 means "derive a
// fixed minute from the box id", so boxes sharing a target do not all start
// on the hour.
type Schedule struct {
	Minute          int          `json:"minute"`
	MaintenanceHour int          `json:"maintenance_hour"` // daily check, off-site run
	VerifyWeekday   time.Weekday `json:"verify_weekday"`   // weekly verified restore and prune
	VerifyMinAge    Duration     `json:"verify_min_age"`   // newest snapshot at least this old
	// GatewayHourly leaves the hourly run to the gateway, which runs the
	// apps' backup hooks (database dumps) first and then sends a signed
	// backup.run job. The agent keeps the daily check and weekly jobs.
	GatewayHourly bool `json:"gateway_hourly"`
}

// Retention is the grandfather-father-son ladder applied after every run.
type Retention struct {
	Hourly  int `json:"hourly"`
	Daily   int `json:"daily"`
	Weekly  int `json:"weekly"`
	Monthly int `json:"monthly"`
}

// Target is one backup destination. Exactly the fields of its kind are used.
type Target struct {
	ID      string `json:"id"`
	Kind    string `json:"kind"`
	Name    string `json:"name"`
	Primary bool   `json:"primary"`
	// Sovereign targets use a per-box namespace and keep all snapshots.
	Sovereign bool `json:"sovereign,omitempty"`

	// usb: the disk is mounted at MountRoot/<USBUUID>; the repository is
	// the "onemind-restic" directory on it.
	USBUUID          string `json:"usb_uuid,omitempty"`
	MountRoot        string `json:"mount_root,omitempty"`          // default /run/onemind/backup
	AllowNonMountDir bool   `json:"allow_non_mount_dir,omitempty"` // tests only

	// node: rest-server URL including the per-box repository path.
	URL          string `json:"url,omitempty"`
	CAFile       string `json:"ca_file,omitempty"`
	User         string `json:"user,omitempty"`
	PasswordFile string `json:"password_file,omitempty"`
	AppendOnly   bool   `json:"append_only,omitempty"`

	// s3
	Endpoint      string `json:"endpoint,omitempty"` // https://host[:port]
	Bucket        string `json:"bucket,omitempty"`
	Prefix        string `json:"prefix,omitempty"`
	Region        string `json:"region,omitempty"`
	AccessKeyFile string `json:"access_key_file,omitempty"`
	SecretKeyFile string `json:"secret_key_file,omitempty"`
}

// UnitsSpec says what each unit contains (BACKUPS.md §2).
type UnitsSpec struct {
	System *SystemSpec `json:"system,omitempty"`
	K3s    *K3sSpec    `json:"k3s,omitempty"`
	Apps   []AppSpec   `json:"apps,omitempty"`
	Node   *PathsSpec  `json:"node,omitempty"`
}

// PathsSpec is a set of directories or files copied as they are.
type PathsSpec struct {
	Paths    []string `json:"paths"`
	Excludes []string `json:"excludes,omitempty"`
}

// SQLiteFile is a database copied with the SQLite online backup into the
// unit's staging directory under Name, then integrity-checked.
type SQLiteFile struct {
	Path string `json:"path"`
	Name string `json:"name"`
}

// CommandHook runs Argv and stores its stdout as Name in the staging
// directory (for example pg_dump for a gateway on PostgreSQL).
type CommandHook struct {
	Name string   `json:"name"`
	Argv []string `json:"argv"`
}

// SystemSpec is the hub's `system` unit.
type SystemSpec struct {
	PathsSpec
	SQLite   []SQLiteFile  `json:"sqlite,omitempty"`   // the gateway database
	Commands []CommandHook `json:"commands,omitempty"` // gateway DB dump on PostgreSQL
	AuditLog string        `json:"audit_log,omitempty"`
}

// K3sSpec is the hub's `k3s` unit: the datastore plus token and config files.
type K3sSpec struct {
	PathsSpec
	StateDB string `json:"state_db"`
	Version string `json:"version"`
}

// AppSpec is one `app:<id>` unit on this node. Apps set in agent.json may
// name host Paths; apps sent by the gateway (managed.go) may only name
// volumes, files and SQLite databases inside volumes.
type AppSpec struct {
	ID       string       `json:"id"`
	Revision string       `json:"revision,omitempty"`
	Paths    []string     `json:"paths,omitempty"`
	Excludes []string     `json:"excludes,omitempty"`
	SQLite   []SQLiteFile `json:"sqlite,omitempty"`
	// Volumes are the app's PersistentVolumeClaims, backed up whole.
	Volumes []VolumeRef `json:"volumes,omitempty"`
	// Files are single files inside a volume, e.g. the app's database dump
	// in the shared PostgreSQL volume.
	Files []VolumeFile `json:"files,omitempty"`
	// VolumeSQLite are SQLite databases inside a volume, copied with the
	// online backup into the unit's staging directory.
	VolumeSQLite []VolumeFile `json:"volume_sqlite,omitempty"`
	// Content says whether the app's re-downloadable content (content.go)
	// is in its snapshots: included or excluded, tagged content=<value>.
	Content string `json:"content,omitempty"`
}

// VolumeRef names a local-path volume: <root>/<Volume>_<Namespace>_<Claim>.
type VolumeRef struct {
	Namespace string `json:"namespace"`
	Claim     string `json:"claim"`
	Volume    string `json:"volume"` // the PersistentVolume name (pvc-<uid>)
}

// VolumeFile is one path inside a volume.
type VolumeFile struct {
	VolumeRef
	Path string `json:"path"` // relative to the volume root
}

// Duration is a time.Duration that reads "1h" style strings from JSON.
type Duration struct{ time.Duration }

// UnmarshalJSON implements json.Unmarshaler.
func (d *Duration) UnmarshalJSON(b []byte) error {
	var s string
	if err := json.Unmarshal(b, &s); err != nil {
		return err
	}
	v, err := time.ParseDuration(s)
	d.Duration = v
	return err
}

// MarshalJSON implements json.Marshaler.
func (d Duration) MarshalJSON() ([]byte, error) { return json.Marshal(d.String()) }

// DefaultConfig returns the documented defaults (BACKUPS.md §3).
func DefaultConfig() Config {
	return Config{
		StateDir:      "/data/onemind/backup",
		ScratchDir:    "/data/onemind/scratch",
		Restic:        ResticConfig{Binary: "/usr/lib/onemind/restic", CacheDir: "/var/cache/onemind-backup"},
		SQLite3Binary: "/usr/bin/sqlite3",
		DeviceKeyFile: "/data/onemind/secrets/backup-device.key",
		Schedule:      Schedule{Minute: -1, MaintenanceHour: 3, VerifyWeekday: time.Sunday, VerifyMinAge: Duration{time.Hour}},
		Retention:     Retention{Hourly: 24, Daily: 7, Weekly: 4, Monthly: 12},
		Listen:        "127.0.0.1:7480",
		StorageRoots:  []string{"/data/onemind/storage", "/var/lib/rancher/k3s/storage"},
	}
}

// LoadConfig reads a JSON settings file over the defaults and validates it.
// The gateway's targets and app list (managed.json in the state directory)
// replace those of agent.json when present.
func LoadConfig(path string) (Config, error) {
	c := DefaultConfig()
	b, err := os.ReadFile(path)
	if err != nil {
		return c, err
	}
	if err := json.Unmarshal(b, &c); err != nil {
		return c, fmt.Errorf("%s: %w", path, err)
	}
	if err := c.Validate(); err != nil {
		return c, err
	}
	m, err := readManaged(c.StateDir)
	if err != nil {
		return c, err
	}
	if m != nil {
		c.Targets, c.Units.Apps = m.Targets, m.Apps
	}
	return c, c.Validate()
}

// tagValueRe is the charset allowed in ids that end up in restic tags.
// restic splits tag lists on ',' and OneMind tags use '=' as separator.
var tagValueRe = regexp.MustCompile(`^[A-Za-z0-9._:-]{1,128}$`)

// Validate checks the settings without touching the system.
func (c *Config) Validate() error {
	for name, v := range map[string]string{"box_id": c.BoxID, "node_id": c.NodeID} {
		if !tagValueRe.MatchString(v) {
			return fmt.Errorf("%s %q must be 1-128 characters of A-Z a-z 0-9 . _ : -", name, v)
		}
	}
	for name, p := range map[string]string{"state_dir": c.StateDir, "scratch_dir": c.ScratchDir,
		"restic.binary": c.Restic.Binary, "device_key_file": c.DeviceKeyFile} {
		if !filepath.IsAbs(p) {
			return fmt.Errorf("%s must be an absolute path, got %q", name, p)
		}
	}
	if c.Schedule.Minute > 59 || c.Schedule.MaintenanceHour < 0 || c.Schedule.MaintenanceHour > 23 {
		return fmt.Errorf("schedule: minute must be -1..59 and maintenance_hour 0..23")
	}
	r := c.Retention
	if r.Hourly < 0 || r.Daily < 0 || r.Weekly < 0 || r.Monthly < 0 || r.Hourly+r.Daily+r.Weekly+r.Monthly == 0 {
		return fmt.Errorf("retention: counts must be >= 0 and keep at least one snapshot")
	}
	seen, primaries := map[string]bool{}, 0
	for i := range c.Targets {
		t := &c.Targets[i]
		if err := t.validate(); err != nil {
			return fmt.Errorf("target %q: %w", t.ID, err)
		}
		if t.Sovereign && !copyBoxID(c.BoxID) {
			return fmt.Errorf("box_id is not a safe copy namespace")
		}
		if seen[t.ID] {
			return fmt.Errorf("target id %q used twice", t.ID)
		}
		seen[t.ID] = true
		if t.Primary {
			primaries++
		}
	}
	if len(c.Targets) > 0 && primaries != 1 {
		return fmt.Errorf("exactly one target must be primary, found %d", primaries)
	}
	for _, a := range c.Units.Apps {
		if !tagValueRe.MatchString(a.ID) || (a.Revision != "" && !tagValueRe.MatchString(a.Revision)) {
			return fmt.Errorf("app %q: id and revision must be tag-safe", a.ID)
		}
		if err := a.validateVolumes(); err != nil {
			return fmt.Errorf("app %q: %w", a.ID, err)
		}
	}
	for _, r := range c.StorageRoots {
		if !filepath.IsAbs(r) {
			return fmt.Errorf("storage_roots must be absolute paths, got %q", r)
		}
	}
	if filepath.Dir(c.DeviceKeyFile) == filepath.Join(c.StateDir, targetSecretsDir) {
		return fmt.Errorf("device_key_file must not be in %s/%s (destination credentials are pruned there)", c.StateDir, targetSecretsDir)
	}
	if c.JobPubKeyFile != "" && !filepath.IsAbs(c.JobPubKeyFile) {
		return fmt.Errorf("job_pubkey_file must be an absolute path")
	}
	if _, err := recoveryProfileFor(*c); err != nil {
		return err
	}
	if k := c.Units.K3s; k != nil && k.Version != "" && !tagValueRe.MatchString(k.Version) {
		return fmt.Errorf("k3s version %q is not tag-safe", k.Version)
	}
	return nil
}

func (t *Target) validate() error {
	if !tagValueRe.MatchString(t.ID) {
		return fmt.Errorf("id must be tag-safe")
	}
	if t.Sovereign && t.Kind != KindUSB && t.Kind != KindS3 {
		return fmt.Errorf("sovereign copies require a mounted path or S3")
	}
	switch t.Kind {
	case KindUSB:
		if !regexp.MustCompile(`^[A-Za-z0-9-]{1,64}$`).MatchString(t.USBUUID) {
			return fmt.Errorf("usb_uuid must be a filesystem UUID")
		}
		if t.MountRoot == "" {
			t.MountRoot = "/run/onemind/backup"
		}
	case KindNode:
		if len(t.URL) < 9 || t.URL[:8] != "https://" {
			return fmt.Errorf("node url must be https:// (fabric TLS)")
		}
		if t.User == "" || t.PasswordFile == "" {
			return fmt.Errorf("node target needs user and password_file")
		}
	case KindS3:
		if t.Endpoint == "" || t.Bucket == "" || t.AccessKeyFile == "" || t.SecretKeyFile == "" {
			return fmt.Errorf("s3 target needs endpoint, bucket, access_key_file and secret_key_file")
		}
	default:
		return fmt.Errorf("kind must be usb, node or s3, got %q", t.Kind)
	}
	return nil
}

// Primary returns the primary target.
func (c *Config) Primary() (Target, bool) {
	for _, t := range c.Targets {
		if t.Primary {
			return t, true
		}
	}
	return Target{}, false
}

// Target returns the target with id.
func (c *Config) Target(id string) (Target, bool) {
	for _, t := range c.Targets {
		if t.ID == id {
			return t, true
		}
	}
	return Target{}, false
}

// RunMinute is the minute past the hour the hourly run starts.
func (c *Config) RunMinute() int {
	if c.Schedule.Minute >= 0 {
		return c.Schedule.Minute
	}
	h := sha256.Sum256([]byte("onemind-backup-minute:" + c.BoxID))
	return int(binary.BigEndian.Uint32(h[:4]) % 60)
}
