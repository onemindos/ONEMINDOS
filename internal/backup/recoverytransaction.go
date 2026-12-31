// SPDX-License-Identifier: Apache-2.0

package backup

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
)

type recoveryReplacement struct {
	Source        string
	Dest          string
	KeepOwnership bool
}
type recoverySwap struct {
	Dest     string `json:"dest"`
	Work     string `json:"work"`
	Existing bool   `json:"existing"`
	Remove   bool   `json:"remove,omitempty"`
}

type recoveryTransaction struct {
	Swaps        []recoverySwap `json:"swaps"`
	FenceStarted bool           `json:"fence_started,omitempty"`
}

// prepare copies onto the destination filesystems before publishing the
// journal. Each live rename can then be reversed after a crash.
func prepareRecoveryTransaction(ctx context.Context, marker string, replacements []recoveryReplacement) (recoveryTransaction, error) {
	var tx recoveryTransaction
	if _, err := os.Lstat(marker); !errors.Is(err, os.ErrNotExist) {
		return tx, errors.New("an unfinished recovery already exists; roll it back before starting again")
	}
	destinations := make(map[string]bool)
	for _, r := range replacements {
		if !filepath.IsAbs(r.Dest) || (r.Source != "" && !filepath.IsAbs(r.Source)) || destinations[r.Dest] {
			return tx, errors.New("duplicate or invalid restore path")
		}
		destinations[r.Dest] = true
	}
	for _, r := range replacements {
		for parent := filepath.Dir(r.Dest); parent != "/"; parent = filepath.Dir(parent) {
			if destinations[parent] {
				return tx, errors.New("one recovery path is inside another")
			}
		}
	}
	published := false
	defer func() {
		if !published {
			tx.cleanup()
		}
	}()
	for _, r := range replacements {
		if err := safeParent(r.Dest); err != nil {
			return tx, err
		}
		if r.Source != "" {
			if err := safeParent(r.Source); err != nil {
				return tx, err
			}
			fi, err := os.Lstat(r.Source)
			if err != nil || (!fi.IsDir() && !fi.Mode().IsRegular()) {
				return tx, fmt.Errorf("backup is missing expected file or directory %s", r.Dest)
			}
		}
		_, err := os.Lstat(r.Dest)
		if err != nil && !errors.Is(err, os.ErrNotExist) {
			return tx, err
		}
		existing := err == nil
		work, err := os.MkdirTemp(filepath.Dir(r.Dest), ".onemind-recovery-")
		if err != nil {
			return tx, err
		}
		tx.Swaps = append(tx.Swaps, recoverySwap{Dest: r.Dest, Work: work, Existing: existing, Remove: r.Source == ""})
		if r.Source != "" {
			next := filepath.Join(work, "new")
			if err := exec.CommandContext(ctx, "/usr/bin/cp", "-a", "--", r.Source, next).Run(); err != nil {
				return tx, fmt.Errorf("stage %s: %w", r.Dest, err)
			}
			if existing && r.KeepOwnership {
				if err := copyOwnerAndMode(r.Dest, next); err != nil {
					return tx, err
				}
			}
		}
		if err := syncRecoveryFS(ctx, work); err != nil {
			return tx, err
		}
	}
	if err := tx.publish(marker); err != nil {
		return tx, err
	}
	// The journal now names these directories. Keep them even if the directory sync fails.
	published = true
	return tx, syncRecoveryFS(ctx, filepath.Dir(marker))
}

func (tx recoveryTransaction) publish(marker string) error {
	body, err := json.Marshal(tx)
	if err != nil {
		return err
	}
	return writeFileAtomic(marker, body, 0o600)
}

func (tx recoveryTransaction) persist(ctx context.Context, marker string) error {
	if err := tx.publish(marker); err != nil {
		return err
	}
	// The marker must survive any crash from the next live rename onward.
	return syncRecoveryFS(ctx, filepath.Dir(marker))
}

func (tx recoveryTransaction) apply(ctx context.Context) error {
	for _, s := range tx.Swaps {
		if s.Existing {
			if err := os.Rename(s.Dest, filepath.Join(s.Work, "old")); err != nil {
				return err
			}
			if err := syncRecoveryFS(ctx, s.Work); err != nil {
				return err
			}
		}
		if !s.Remove {
			if err := os.Rename(filepath.Join(s.Work, "new"), s.Dest); err != nil {
				return err
			}
		}
		if err := syncRecoveryFS(ctx, s.Work); err != nil {
			return err
		}
	}
	return nil
}

// rollback is idempotent even when interrupted between moving the candidate
// away and moving the old copy back. The journal stays until rollback finishes.
func (tx recoveryTransaction) rollback(ctx context.Context) error {
	for i := len(tx.Swaps) - 1; i >= 0; i-- {
		s := tx.Swaps[i]
		old, staged := filepath.Join(s.Work, "old"), filepath.Join(s.Work, "new")
		_, oldErr := os.Lstat(old)
		_, stagedErr := os.Lstat(staged)
		if (oldErr == nil || !s.Existing) && errors.Is(stagedErr, os.ErrNotExist) {
			if err := os.Rename(s.Dest, staged); err != nil && !errors.Is(err, os.ErrNotExist) {
				return err
			}
		}
		if oldErr == nil {
			if err := os.Rename(old, s.Dest); err != nil {
				return err
			}
		}
		if err := syncRecoveryFS(ctx, s.Work); err != nil {
			return err
		}
	}
	return nil
}

func (tx recoveryTransaction) cleanup() {
	for _, s := range tx.Swaps {
		_ = os.RemoveAll(s.Work)
	}
}

var syncRecoveryFS = func(ctx context.Context, path string) error {
	// Linux syncfs also flushes both parent directory entries in a rename.
	return exec.CommandContext(ctx, "/usr/bin/sync", "-f", "--", path).Run()
}
