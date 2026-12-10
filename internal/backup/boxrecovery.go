// SPDX-License-Identifier: Apache-2.0

package backup

import (
	"context"
	"errors"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"regexp"
	"runtime"
	"sort"
	"strconv"
	"strings"
)

var (
	recoverySnapshotID = regexp.MustCompile(`^[0-9a-f]{64}$`)
	recoveryAppUnit    = regexp.MustCompile(`^app:[a-z0-9](?:[a-z0-9-]{0,57}[a-z0-9])?$`)
)

// BoxRecoveryPoint fixes every input to one box, node, generation and run.
// A newer app snapshot from another run cannot accidentally be applied.
type BoxRecoveryPoint struct {
	BoxID      string     `json:"box_id"`
	NodeID     string     `json:"node_id"`
	Generation int        `json:"generation"`
	RunID      string     `json:"run_id"`
	Snapshots  []Snapshot `json:"snapshots"`
}

// ExactRecoveryPoint reads the restore point without changing the repository.
// Compatibility is checked before any files or services on the new box change.
func ExactRecoveryPoint(ctx context.Context, repo Repo, boxID, runID, k3sVersion string) (BoxRecoveryPoint, error) {
	if !tagValueRe.MatchString(boxID) || !tagValueRe.MatchString(runID) {
		return BoxRecoveryPoint{}, errors.New("box and run IDs must be present and tag-safe")
	}
	if k3sVersion == "" {
		return BoxRecoveryPoint{}, errors.New("this installation has no k3s version configured")
	}
	snaps, err := repo.Snapshots(ctx, []string{"onemind", "box=" + boxID, "run=" + runID})
	if err != nil {
		return BoxRecoveryPoint{}, err
	}
	point := BoxRecoveryPoint{BoxID: boxID, RunID: runID}
	units := map[string]bool{}
	for _, snap := range snaps {
		unit := snap.Tag("unit")
		if unit == recoveryUnit {
			continue // validated separately before a staged run can be applied
		}
		if unit != "system" && unit != "k3s" && !recoveryAppUnit.MatchString(unit) {
			return BoxRecoveryPoint{}, fmt.Errorf("unsupported unit %q in recovery run", unit)
		}
		if units[unit] {
			return BoxRecoveryPoint{}, fmt.Errorf("recovery run has more than one %s snapshot", unit)
		}
		if snap.Tag("box") != boxID || snap.Tag("run") != runID || !recoverySnapshotID.MatchString(snap.ID) {
			return BoxRecoveryPoint{}, errors.New("backup returned an invalid snapshot for this run")
		}
		node, rawGen := snap.Tag("node"), snap.Tag("gen")
		gen, err := strconv.Atoi(rawGen)
		if !tagValueRe.MatchString(node) || err != nil || gen < 0 {
			return BoxRecoveryPoint{}, errors.New("snapshot has invalid node or generation")
		}
		if point.NodeID == "" {
			point.NodeID, point.Generation = node, gen
		}
		if point.NodeID != node || point.Generation != gen {
			return BoxRecoveryPoint{}, errors.New("exact restore requires all units from one node and generation")
		}
		if unit == "k3s" && snap.Tag("k3s") != k3sVersion {
			return BoxRecoveryPoint{}, fmt.Errorf("exact restore requires k3s %s, backup has %q", k3sVersion, snap.Tag("k3s"))
		}
		if unit == "k3s" && snap.Tag("arch") != runtime.GOARCH {
			return BoxRecoveryPoint{}, fmt.Errorf("exact restore requires architecture %s, backup has %q", runtime.GOARCH, snap.Tag("arch"))
		}
		if strings.HasPrefix(unit, "app:") && unit != "app:"+snap.Tag("app") {
			return BoxRecoveryPoint{}, errors.New("app snapshot does not match its unit name")
		}
		units[unit] = true
		point.Snapshots = append(point.Snapshots, snap)
	}
	if !units["system"] || !units["k3s"] {
		return BoxRecoveryPoint{}, errors.New("recovery run is missing the system or k3s snapshot")
	}
	sort.Slice(point.Snapshots, func(i, j int) bool {
		return point.Snapshots[i].Tag("unit") < point.Snapshots[j].Tag("unit")
	})
	return point, nil
}

// StageExactRecovery reads the chosen snapshots into a new private scratch
// tree. No backup contents are written to their live paths by this operation.
func StageExactRecovery(ctx context.Context, repo Repo, cfg Config, point BoxRecoveryPoint, parent string) (string, error) {
	if err := safeParent(filepath.Join(parent, "recovery")); err != nil {
		return "", err
	}
	stage, err := os.MkdirTemp(parent, "box-recovery-")
	if err != nil {
		return "", err
	}
	ok := false
	defer func() {
		if !ok {
			os.RemoveAll(stage)
		}
	}()
	hooksByUnit := map[string][]Hook{}
	for _, unit := range BuildUnits(&cfg, nil) {
		if unit.Name == "system" || unit.Name == "k3s" {
			hooksByUnit[unit.Name] = unit.Hooks
		}
	}
	for _, snap := range point.Snapshots {
		name := snap.Tag("unit")
		if (name != "system" && name != "k3s" && !recoveryAppUnit.MatchString(name)) || !recoverySnapshotID.MatchString(snap.ID) {
			return "", errors.New("invalid unit in recovery plan")
		}
		target := filepath.Join(stage, stagingName(name))
		if err := os.Mkdir(target, 0o700); err != nil {
			return "", err
		}
		if err := repo.Restore(ctx, snap.ID, "/", target); err != nil {
			return "", fmt.Errorf("restore %s: %w", name, err)
		}
		nodes, err := repo.Ls(ctx, snap.ID, "/", true)
		if err != nil {
			return "", fmt.Errorf("list %s: %w", name, err)
		}
		for _, n := range nodes {
			clean := filepath.ToSlash(filepath.Clean(n.Path))
			if !strings.HasPrefix(clean, "/") || clean != n.Path {
				return "", fmt.Errorf("unsafe entry in %s snapshot", name)
			}
			if n.Type == "file" {
				file := filepath.Join(target, n.Path)
				if err := safeParent(file); err != nil {
					return "", fmt.Errorf("unsafe file in %s snapshot: %w", name, err)
				}
				info, err := os.Lstat(file)
				if err != nil || !info.Mode().IsRegular() {
					return "", fmt.Errorf("restored %s file missing or not regular: %s", name, n.Path)
				}
			}
		}
		if _, _, err := compareRestored(target, nodes); err != nil {
			return "", fmt.Errorf("verify %s: %w", name, err)
		}
		if len(hooksByUnit[name]) == 0 {
			continue
		}
		dir := filepath.Join(target, cfg.StateDir, "staging", stagingName(name))
		if err := safeParent(filepath.Join(dir, "hook")); err != nil {
			return "", fmt.Errorf("invalid %s hook staging: %w", name, err)
		}
		for _, hook := range hooksByUnit[name] {
			if err := hook.VerifyRestored(ctx, dir, snap); err != nil {
				return "", fmt.Errorf("verify %s %s: %w", name, hookKind(hook), err)
			}
		}
	}
	ok = true
	return stage, nil
}

// Use the kit password only for this restic client. Activation still checks
// the installed configuration, including the real device key path.
func recoveryUSBRepository(cfg Config, mount, keyFile string) (*Restic, error) {
	cfg.DeviceKeyFile = keyFile
	cfg.Restic.CacheDir = ""
	return NewRestic(&cfg, Target{Kind: KindUSB, MountRoot: filepath.Dir(mount), USBUUID: filepath.Base(mount)}, nil)
}

// RecoverExactUSB opens the existing repository with the kit's password.
// Staging is read-only; explicit activation writes one fence to the USB disk.
func RecoverExactUSB(ctx context.Context, cfg Config, mount, box, run string, key io.Reader, parent string, apply bool) (string, error) {
	prof, err := recoveryProfileFor(cfg)
	if err != nil {
		return "", err
	}
	// Refuse an activation this install cannot do before reading the key or the disk.
	if apply {
		if _, err := activationProfile(cfg); err != nil {
			return "", err
		}
	}
	mount = filepath.Clean(mount)
	if !filepath.IsAbs(mount) {
		return "", errors.New("the USB mount must be an absolute path")
	}
	if err := safeParent(filepath.Join(mount, "onemind-restic")); err != nil {
		return "", err
	}
	mounted, err := isMountPoint(mount)
	if err != nil || !mounted {
		return "", errors.New("plug in and mount the USB backup disk first")
	}
	info, err := os.Lstat(filepath.Join(mount, "onemind-restic"))
	if err != nil || !info.IsDir() {
		return "", errors.New("the backup repository must be a real directory on the mounted USB disk")
	}
	if cfg.Units.K3s == nil || cfg.Units.System == nil {
		return "", errors.New("this installation has no system or k3s backup profile")
	}
	pin, ok := PinFor("restic", runtime.GOARCH)
	if !ok {
		return "", errors.New("no pinned restic for this architecture")
	}
	if err := VerifyBinary(cfg.Restic.Binary, pin); err != nil {
		return "", err
	}
	pw, err := io.ReadAll(io.LimitReader(key, 259))
	if err != nil {
		return "", errors.New("could not read the recovery key")
	}
	defer clear(pw)
	text := strings.TrimSuffix(strings.TrimSuffix(string(pw), "\n"), "\r")
	if len(text) < 32 || len(text) > 256 || strings.ContainsAny(text, "\r\n\x00") {
		return "", errors.New("enter one recovery key from the kit on standard input")
	}
	keyFile, err := os.CreateTemp(prof.live(prof.KeyDir), ".onemind-recovery-key-")
	if err != nil {
		return "", err
	}
	defer os.Remove(keyFile.Name())
	if _, err := keyFile.WriteString(text + "\n"); err != nil {
		keyFile.Close()
		return "", err
	}
	if err := keyFile.Close(); err != nil {
		return "", err
	}
	repo, err := recoveryUSBRepository(cfg, mount, keyFile.Name())
	if err != nil {
		return "", err
	}
	// The owner may mount a detached backup disk read-only.
	if !apply {
		repo.Flags = append(repo.Flags, "--no-lock")
	}
	point, err := ExactRecoveryPoint(ctx, repo, box, run, cfg.Units.K3s.Version)
	if err != nil {
		return "", err
	}
	if !apply {
		return StageExactRecovery(ctx, repo, cfg, point, parent)
	}
	index, err := recoveryPointIndex(ctx, repo, point, filepath.Base(mount))
	if err != nil {
		return "", err
	}
	stage, err := StageExactRecovery(ctx, repo, cfg, point, parent)
	if err != nil {
		return "", err
	}
	if err := applyExactInstall(ctx, cfg, repo, point, index, stage); err != nil {
		return "", fmt.Errorf("exact activation failed: %w; staged files kept in %s", err, stage)
	}
	return stage, nil
}
