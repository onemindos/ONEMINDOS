// SPDX-License-Identifier: Apache-2.0

package update

import (
	"bufio"
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"os/exec"
	"strings"
	"time"

	"github.com/onemindos/onemindos/internal/backup"
)

// Installer installs a verified bundle into the inactive slot.
type Installer interface {
	Install(ctx context.Context, bundle string) error
}

// Snapshotter takes the pre-update backup of /data and returns its id.
type Snapshotter interface {
	Snapshot(ctx context.Context, from, to string) (string, error)
}

var errNoBackupDestination = errors.New("no backup destination is configured")

const noBackupDestinationWarning = "no pre-update snapshot: restic is not configured (no backup destination is configured)"

type managedRestic struct {
	ConfigPath string
	Excludes   []string
}

func (m managedRestic) Snapshot(ctx context.Context, from, to string) (string, error) {
	// Read the latest owner-approved destinations at install time, so an
	// update daemon restart is not needed after adding or removing one.
	c, err := backup.LoadConfig(m.ConfigPath)
	if errors.Is(err, os.ErrNotExist) {
		return "", errNoBackupDestination
	}
	if err != nil {
		return "", fmt.Errorf("load backup destinations: %w", err)
	}
	if _, ok := c.Primary(); !ok {
		return "", errNoBackupDestination
	}
	a, err := backup.New(c)
	if err != nil {
		return "", err
	}
	return a.PreUpdateSnapshot(ctx, from, to, m.Excludes)
}

// Rebooter restarts the box into the newly installed slot.
type Rebooter interface {
	Reboot(ctx context.Context) error
}

// RAUC runs `rauc install`. RAUC itself re-verifies the bundle signature
// against /etc/rauc/keyring.pem and the compatible string, and its
// pre-install handler writes the gate's trial marker (os/rauc/handlers).
type RAUC struct{ Binary string }

// Install implements Installer.
func (r RAUC) Install(ctx context.Context, bundle string) error {
	out, err := exec.CommandContext(ctx, r.Binary, "install", bundle).CombinedOutput()
	if err != nil {
		return fmt.Errorf("rauc install: %w: %s", err, lastLine(out))
	}
	return nil
}

// raucOperation reads RAUC's Operation property over D-Bus ("idle" or "installing";
// https://rauc.readthedocs.io/en/latest/reference.html#the-installer-interface). busctl
// prints it as `s "idle"`.
func raucOperation(ctx context.Context) (string, error) {
	ctx, cancel := context.WithTimeout(ctx, 15*time.Second)
	defer cancel()
	out, err := exec.CommandContext(ctx, "busctl", "get-property", "de.pengutronix.rauc", "/",
		"de.pengutronix.rauc.Installer", "Operation").CombinedOutput()
	if err != nil {
		return "", fmt.Errorf("busctl get-property rauc Operation: %w: %s", err, lastLine(out))
	}
	return parseBusctlString(out)
}

// parseBusctlString reads one busctl string value (`s "idle"`).
func parseBusctlString(out []byte) (string, error) {
	f := strings.TrimSpace(string(out))
	v, ok := strings.CutPrefix(f, "s ")
	if !ok || len(v) < 2 || v[0] != '"' || v[len(v)-1] != '"' {
		return "", fmt.Errorf("unexpected busctl output %q", lastLine(out))
	}
	return v[1 : len(v)-1], nil
}

// Restic snapshots paths into the configured repository.
type Restic struct {
	Binary, Repository, PasswordFile string
	Paths, Excludes                  []string
}

// Snapshot implements Snapshotter.
func (r Restic) Snapshot(ctx context.Context, from, to string) (string, error) {
	args := []string{"backup", "--json", "--tag", "onemind-pre-update", "--tag", "from=" + from, "--tag", "to=" + to}
	for _, e := range r.Excludes {
		args = append(args, "--exclude", e)
	}
	args = append(args, r.Paths...)
	cmd := exec.CommandContext(ctx, r.Binary, args...)
	cmd.Env = append(os.Environ(), "RESTIC_REPOSITORY="+r.Repository)
	if r.PasswordFile != "" {
		cmd.Env = append(cmd.Env, "RESTIC_PASSWORD_FILE="+r.PasswordFile)
	}
	var stderr bytes.Buffer
	cmd.Stderr = &stderr
	out, err := cmd.Output()
	if err != nil {
		return "", fmt.Errorf("restic backup: %w: %s", err, lastLine(stderr.Bytes()))
	}
	return parseResticSummary(out)
}

// parseResticSummary finds the snapshot id in `restic backup --json` output
// (one JSON object per line; the last has message_type "summary").
func parseResticSummary(out []byte) (string, error) {
	sc := bufio.NewScanner(bytes.NewReader(out))
	sc.Buffer(make([]byte, 64<<10), 1<<20)
	for sc.Scan() {
		var m struct {
			MessageType string `json:"message_type"`
			SnapshotID  string `json:"snapshot_id"`
		}
		if json.Unmarshal(sc.Bytes(), &m) == nil && m.MessageType == "summary" && m.SnapshotID != "" {
			return m.SnapshotID, nil
		}
	}
	return "", fmt.Errorf("restic backup: no summary with snapshot_id in output")
}

// Command reboots by running argv (default `systemctl reboot`).
type Command struct{ Argv []string }

// Reboot implements Rebooter.
func (c Command) Reboot(ctx context.Context) error {
	ctx, cancel := context.WithTimeout(ctx, 30*time.Second)
	defer cancel()
	out, err := exec.CommandContext(ctx, c.Argv[0], c.Argv[1:]...).CombinedOutput()
	if err != nil {
		return fmt.Errorf("%s: %w: %s", strings.Join(c.Argv, " "), err, lastLine(out))
	}
	return nil
}

func lastLine(b []byte) string {
	s := strings.TrimSpace(string(b))
	if i := strings.LastIndexByte(s, '\n'); i >= 0 {
		s = s[i+1:]
	}
	if len(s) > 300 {
		s = s[:300]
	}
	return s
}
