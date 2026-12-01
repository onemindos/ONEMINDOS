// SPDX-License-Identifier: Apache-2.0

package backup

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"slices"
)

const (
	recoveryUnit     = "recovery-index"
	recoveryIndex    = "recovery.json"
	maxRecoveryIndex = 1 << 20
)

// RecoveryIndex lives in the authenticated restic repository. Its existence
// proves that restic reported success for each unit before the run completed.
type RecoveryIndex struct {
	Version    int               `json:"version"`
	TargetUUID string            `json:"target_uuid"`
	Snapshots  map[string]string `json:"snapshots"`
	Apps       []AppSpec         `json:"apps"`
}

func (a *Agent) recordRecoveryPoint(ctx context.Context, repo Repo, target Target, run Run) error {
	cfg := a.conf()
	// This restore path can fence only one local repository. A multi-target
	// box or an app with remote volumes needs a different recovery plan.
	if len(cfg.Targets) != 1 || target.Kind != KindUSB || cfg.Units.K3s == nil || cfg.Units.System == nil {
		return nil
	}
	index := RecoveryIndex{Version: 1, TargetUUID: target.USBUUID, Snapshots: make(map[string]string), Apps: cfg.Units.Apps}
	for _, unit := range run.Units {
		if !recoverySnapshotID.MatchString(unit.SnapshotID) || unit.State != StateSucceeded {
			return errors.New("a run unit has no successful snapshot")
		}
		index.Snapshots[unit.Unit] = unit.SnapshotID
	}
	body, err := json.Marshal(index)
	if err != nil {
		return err
	}
	if len(body) > maxRecoveryIndex {
		return errors.New("the recovery index is too large")
	}
	tags := append(a.baseTags(recoveryUnit), "run="+run.ID, "reason="+run.Reason, "keep="+keepClass(run.Reason))
	result, err := repo.BackupStdin(ctx, recoveryIndex, bytes.NewReader(body), tags, cfg.NodeID)
	if err == nil && result.Incomplete {
		return errors.New("restic could not save the full recovery index")
	}
	return err
}

func recoveryPointIndex(ctx context.Context, repo Repo, point BoxRecoveryPoint, uuid string) (RecoveryIndex, error) {
	var index RecoveryIndex
	snaps, err := repo.Snapshots(ctx, []string{"onemind", "box=" + point.BoxID, "run=" + point.RunID, "unit=" + recoveryUnit})
	if err != nil {
		return index, err
	}
	if len(snaps) != 1 || !recoverySnapshotID.MatchString(snaps[0].ID) {
		return index, errors.New("the chosen run does not have a unique complete-run index")
	}
	snap := snaps[0]
	if snap.Tag("node") != point.NodeID || snap.Tag("gen") != fmt.Sprint(point.Generation) {
		return index, errors.New("recovery index generation or node does not match this run")
	}
	var body bytes.Buffer
	if err := repo.Dump(ctx, snap.ID, "/"+recoveryIndex, &limitedRecoveryIndex{w: &body}); err != nil {
		return index, err
	}
	if err := json.Unmarshal(body.Bytes(), &index); err != nil {
		return index, errors.New("the recovery index is invalid")
	}
	if index.Version != 1 || index.TargetUUID != uuid || len(index.Snapshots) != len(point.Snapshots) {
		return index, errors.New("the recovery index does not match the USB disk and snapshot set")
	}
	for _, snap := range point.Snapshots {
		unit := snap.Tag("unit")
		if unit == "k3s" && !slices.Contains(snap.Paths, restoreNodePassword) {
			return index, errors.New("the backup predates exact restore of the k3s node password")
		}
		if index.Snapshots[unit] != snap.ID {
			return index, errors.New("the recovery index names a different snapshot")
		}
	}
	return index, nil
}

type limitedRecoveryIndex struct {
	w io.Writer
	n int
}

func (w *limitedRecoveryIndex) Write(data []byte) (int, error) {
	if w.n+len(data) > maxRecoveryIndex {
		return 0, errors.New("the recovery index is too large")
	}
	n, err := w.w.Write(data)
	w.n += n
	return n, err
}
