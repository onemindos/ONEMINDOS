// SPDX-License-Identifier: Apache-2.0

package update

import (
	"context"
	"errors"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"

	"github.com/onemindos/onemindos/internal/datasnap"
)

// LocalSnapshotter takes the local btrfs snapshot of the data subvolume
// before an install (internal/datasnap). It needs no backup destination.
type LocalSnapshotter interface {
	Take(ctx context.Context, from, to string) (LocalSnapshot, error)
}

// LocalSnapshot is what one Take did: a snapshot name, or why there is none.
type LocalSnapshot struct {
	Name    string
	Skipped string
}

// localSnapshotUnit asks onemind-data-snapshot.service for the snapshot: the
// update engine runs without CAP_SYS_ADMIN (onemind-update.service and the host
// service), so it may neither mount the btrfs top level nor create subvolumes.
// It writes the request into the update state directory, starts the oneshot
// unit (systemctl waits for it to finish) and reads the unit's result.
type localSnapshotUnit struct {
	StateDir string
	Keep     int
	UnitFile string                          // missing = not an A/B image: skipped with that reason
	Start    func(ctx context.Context) error // default: systemctl start <unit>
}

const localSnapshotUnitFile = "/usr/lib/systemd/system/" + datasnap.Unit

// Take implements LocalSnapshotter.
func (u localSnapshotUnit) Take(ctx context.Context, from, to string) (LocalSnapshot, error) {
	if _, err := os.Stat(u.UnitFile); errors.Is(err, os.ErrNotExist) {
		return LocalSnapshot{Skipped: "this system has no " + datasnap.Unit + " (not a OneMind A/B image)"}, nil
	}
	if err := datasnap.WriteRequest(u.StateDir, datasnap.Request{From: from, To: to, Keep: u.Keep}); err != nil {
		return LocalSnapshot{}, fmt.Errorf("write the snapshot request: %w", err)
	}
	start := u.Start
	if start == nil {
		start = func(ctx context.Context) error {
			out, err := exec.CommandContext(ctx, "systemctl", "start", datasnap.Unit).CombinedOutput()
			if err != nil {
				return fmt.Errorf("systemctl start %s: %w: %s", datasnap.Unit, err, lastLine(out))
			}
			return nil
		}
	}
	startErr := start(ctx)
	res, err := datasnap.ReadResult(u.StateDir)
	switch {
	case err != nil && startErr != nil:
		return LocalSnapshot{}, startErr
	case err != nil:
		return LocalSnapshot{}, fmt.Errorf("%s left no result: %w", datasnap.Unit, err)
	case res.From != from || res.To != to:
		return LocalSnapshot{}, fmt.Errorf("%s answered for %s -> %s, not %s -> %s", datasnap.Unit, res.From, res.To, from, to)
	case res.Error != "":
		return LocalSnapshot{}, errors.New(res.Error)
	case startErr != nil:
		return LocalSnapshot{}, startErr
	case res.Skipped != "":
		return LocalSnapshot{Skipped: res.Skipped}, nil
	case res.Snapshot == "":
		return LocalSnapshot{}, fmt.Errorf("%s named no snapshot", datasnap.Unit)
	}
	return LocalSnapshot{Name: res.Snapshot}, nil
}

// localSnapshotOff is the engine's snapshotter when update.conf says local_snapshot = off.
type localSnapshotOff struct{}

func (localSnapshotOff) Take(context.Context, string, string) (LocalSnapshot, error) {
	return LocalSnapshot{Skipped: "turned off in update.conf (local_snapshot = off)"}, nil
}

// localSnapshot takes the snapshot for the install of to over from and records
// it in the status. A box that cannot have one installs and says why; a btrfs
// box whose snapshot fails stops, unless require_local_snapshot = false.
func (e *Engine) localSnapshot(ctx context.Context, st *Status, from, to string) error {
	if e.Local == nil {
		return nil
	}
	ls, err := e.Local.Take(ctx, from, to)
	switch {
	case err != nil && e.Cfg.RequireLocalSnapshot:
		return fmt.Errorf("local data snapshot: %w (require_local_snapshot = false installs without one)", err)
	case err != nil:
		st.LocalSnapshotSkipped = "failed: " + err.Error()
	case ls.Skipped != "":
		st.LocalSnapshotSkipped = ls.Skipped
	default:
		st.LocalSnapshot = ls.Name
		return nil
	}
	st.Warnings = append(st.Warnings, localSnapshotWarning+st.LocalSnapshotSkipped)
	return nil
}

const localSnapshotWarning = "no local data snapshot (a rollback cannot bring the data back): "

// refreshLocalSnapshot retakes the snapshot right before the reboot into the
// new slot, so data the old version wrote between the install and the reboot
// comes back too after a rollback. On failure the earlier snapshot stays.
func (e *Engine) refreshLocalSnapshot(ctx context.Context, st *Status) {
	if e.Local == nil || st.LocalSnapshot == "" || st.FromVersion == "" || st.TargetVersion == "" {
		return
	}
	ls, err := e.Local.Take(ctx, st.FromVersion, st.TargetVersion)
	if err != nil || ls.Name == "" {
		e.Log.Warn("could not refresh the local data snapshot before the reboot; the one from before the install stays",
			"snapshot", st.LocalSnapshot, "err", err, "skipped", ls.Skipped)
		return
	}
	st.LocalSnapshot = ls.Name
}

// dataRestoreNote describes the restore the boot after the rollback from
// turnedAway to back did, or "". The note is used once: it is removed here.
func dataRestoreNote(c *Config, back, turnedAway string) string {
	n, ok := datasnap.ReadNote(c.StateDir)
	if !ok || n.To != turnedAway || n.From != back {
		return ""
	}
	_ = os.Remove(filepath.Join(c.StateDir, datasnap.NoteName))
	return fmt.Sprintf("data from before the update put back from local snapshot %s; what %s wrote is kept read-only as %s",
		n.RestoredFrom, n.To, n.KeptAs)
}
