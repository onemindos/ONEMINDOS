// SPDX-License-Identifier: Apache-2.0

package backup

import (
	"context"
	"fmt"
	"path/filepath"
)

// PreUpdateSnapshot takes the updater's existing /data safety snapshot on the
// configured primary. It does not change the backup daemon's job ledger.
func (a *Agent) PreUpdateSnapshot(ctx context.Context, from, to string, excludes []string) (string, error) {
	c := a.conf()
	t, ok := c.Primary()
	if !ok {
		return "", fmt.Errorf("no backup destination is configured")
	}
	if a.Store.View().FencedBy > c.Generation {
		return "", fmt.Errorf("this box was replaced by a restore; backups stopped")
	}
	repo, err := a.readyRepo(ctx, t)
	if err != nil {
		return "", err
	}
	gen, err := a.newestFence(ctx, repo)
	if err != nil {
		return "", fmt.Errorf("check backup generation: %w", err)
	}
	if gen > c.Generation {
		return "", fmt.Errorf("this box was replaced by a restore; backups stopped")
	}
	excludes = append(excludes, c.ScratchDir, filepath.Join(c.StateDir, "staging"))
	if c.Restic.CacheDir != "" {
		excludes = append(excludes, c.Restic.CacheDir)
	}
	if c.Units.System != nil {
		excludes = append(excludes, c.Units.System.Excludes...)
	}
	if t.Kind == KindUSB {
		excludes = append(excludes, filepath.Join(t.MountRoot, t.USBUUID))
	}
	res, err := repo.Backup(ctx, BackupRequest{Paths: []string{"/data"}, Excludes: excludes, Host: c.NodeID,
		Tags: []string{"onemind-pre-update", "from=" + from, "to=" + to}})
	if err != nil {
		return "", err
	}
	if res.Incomplete || res.SnapshotID == "" {
		return "", fmt.Errorf("the pre-update backup was incomplete")
	}
	return res.SnapshotID, nil
}
