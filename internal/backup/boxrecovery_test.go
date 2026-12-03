// SPDX-License-Identifier: Apache-2.0

package backup

import (
	"context"
	"errors"
	"os"
	"path/filepath"
	"runtime"
	"strings"
	"testing"
	"time"
)

func recoverySnap(unit, run, gen, node string) Snapshot {
	tags := []string{"onemind", "box=old-box", "run=" + run, "gen=" + gen, "node=" + node, "unit=" + unit}
	if unit == "k3s" {
		tags = append(tags, "k3s=v1.37.2-k3s1", "arch="+runtime.GOARCH)
	}
	if app, ok := strings.CutPrefix(unit, "app:"); ok {
		tags = append(tags, "app="+app)
	}
	return Snapshot{ID: randID(), Tags: tags}
}

func TestExactRecoveryPointUsesOneRun(t *testing.T) {
	repo := &fakeRepo{snaps: []*fakeSnap{
		{Snapshot: recoverySnap("system", "chosen", "4", "node-1")},
		{Snapshot: recoverySnap("app:notes", "newer", "4", "node-1")},
		{Snapshot: recoverySnap("k3s", "chosen", "4", "node-1")},
		{Snapshot: recoverySnap("app:notes", "chosen", "4", "node-1")},
	}}
	p, err := ExactRecoveryPoint(t.Context(), repo, "old-box", "chosen", "v1.37.2-k3s1")
	if err != nil {
		t.Fatal(err)
	}
	if p.Generation != 4 || p.NodeID != "node-1" || len(p.Snapshots) != 3 || p.Snapshots[0].ID != repo.snaps[3].ID {
		t.Fatalf("wrong chosen restore point: %+v", p)
	}
}

func TestExactRecoveryPointRefusesInconsistentOrIncompatibleUnits(t *testing.T) {
	system := recoverySnap("system", "run-a", "4", "node-1")
	k3s := recoverySnap("k3s", "run-a", "4", "node-1")
	wrongArch := recoverySnap("k3s", "run-a", "4", "node-1")
	wrongArch.Tags[len(wrongArch.Tags)-1] = "arch=another"
	oldK3s := recoverySnap("k3s", "run-a", "4", "node-1")
	oldK3s.Tags = oldK3s.Tags[:len(oldK3s.Tags)-1]
	for _, tc := range []struct {
		name, version, want string
		units               []Snapshot
	}{
		{"generation", "v1.37.2-k3s1", "one node and generation", []Snapshot{system, recoverySnap("k3s", "run-a", "5", "node-1")}},
		{"node", "v1.37.2-k3s1", "one node and generation", []Snapshot{system, recoverySnap("k3s", "run-a", "4", "node-2")}},
		{"version", "v1.37.1-k3s1", "requires k3s", []Snapshot{system, k3s}},
		{"architecture", "v1.37.2-k3s1", "requires architecture", []Snapshot{system, wrongArch}},
		{"missing architecture tag", "v1.37.2-k3s1", "requires architecture", []Snapshot{system, oldK3s}},
		{"duplicate", "v1.37.2-k3s1", "more than one k3s", []Snapshot{system, k3s, k3s}},
		{"missing", "v1.37.2-k3s1", "missing the system or k3s", []Snapshot{system}},
	} {
		t.Run(tc.name, func(t *testing.T) {
			repo := &fakeRepo{}
			for _, snap := range tc.units {
				repo.snaps = append(repo.snaps, &fakeSnap{Snapshot: snap})
			}
			_, err := ExactRecoveryPoint(t.Context(), repo, "old-box", "run-a", tc.version)
			if err == nil || !strings.Contains(err.Error(), tc.want) {
				t.Fatalf("wanted %q; got %v", tc.want, err)
			}
		})
	}
}

func TestStageExactRecoveryVerifiesBytesAndCleansFailedStage(t *testing.T) {
	parent, err := filepath.EvalSymlinks(t.TempDir())
	if err != nil {
		t.Fatal(err)
	}
	repo := &fakeRepo{now: time.Now}
	for _, unit := range []string{"system", "k3s", "app:notes"} {
		snap := recoverySnap(unit, "run-a", "4", "node-1")
		if _, err := repo.BackupStdin(t.Context(), "saved-data", strings.NewReader(unit), snap.Tags, "node-1"); err != nil {
			t.Fatal(err)
		}
	}
	point, err := ExactRecoveryPoint(t.Context(), repo, "old-box", "run-a", "v1.37.2-k3s1")
	if err != nil {
		t.Fatal(err)
	}
	stage, err := StageExactRecovery(t.Context(), repo, Config{}, point, parent)
	if err != nil {
		t.Fatal(err)
	}
	got, err := os.ReadFile(filepath.Join(stage, "app_notes", "saved-data"))
	if err != nil || string(got) != "app:notes" {
		t.Fatalf("restored app data = %q, err = %v", got, err)
	}
	repo.corrupt = "/saved-data"
	if _, err := StageExactRecovery(t.Context(), repo, Config{}, point, parent); err == nil {
		t.Fatal("corrupt copy was accepted")
	}
	children, err := os.ReadDir(parent)
	if err != nil || len(children) != 1 || children[0].Name() != filepath.Base(stage) {
		t.Fatalf("failed restore left files: %v, err = %v", children, err)
	}
}

func TestRecoveryRollbackPreservesOldBytesAfterInterruptedSwaps(t *testing.T) {
	flush := syncRecoveryFS
	syncRecoveryFS = func(context.Context, string) error { return nil }
	t.Cleanup(func() { syncRecoveryFS = flush })
	for _, step := range []string{"prepared", "old moved", "applied", "new destination"} {
		t.Run(step, func(t *testing.T) {
			dir := t.TempDir()
			dest, work := filepath.Join(dir, "live"), filepath.Join(dir, "work")
			if err := os.Mkdir(work, 0o700); err != nil {
				t.Fatal(err)
			}
			next, original := filepath.Join(work, "new"), filepath.Join(work, "old")
			write := func(path, value string) {
				t.Helper()
				if err := os.WriteFile(path, []byte(value), 0o600); err != nil {
					t.Fatal(err)
				}
			}
			tx := recoveryTransaction{Swaps: []recoverySwap{{Dest: dest, Work: work, Existing: step != "new destination"}}}
			switch step {
			case "prepared":
				write(dest, "original")
				write(next, "candidate")
			case "old moved":
				write(original, "original")
				write(next, "candidate")
			case "applied":
				write(original, "original")
				write(dest, "candidate")
			case "new destination":
				write(dest, "candidate")
			}
			// Repeat recovery to prove it is safe after an interruption of rollback itself.
			for range 2 {
				if err := tx.rollback(t.Context()); err != nil {
					t.Fatal(err)
				}
				got, err := os.ReadFile(dest)
				if step == "new destination" {
					if !errors.Is(err, os.ErrNotExist) {
						t.Fatalf("new path remained: %q (%v)", got, err)
					}
				} else if err != nil || string(got) != "original" {
					t.Fatalf("original path after rollback = %q (%v)", got, err)
				}
			}
		})
	}
}

func TestRecoveryPointRequiresCompleteRunIndex(t *testing.T) {
	repo := &fakeRepo{now: time.Now}
	point := BoxRecoveryPoint{BoxID: "old-box", RunID: "run-a", NodeID: "node-1", Generation: 4}
	run := Run{ID: point.RunID, Reason: ReasonManual}
	for _, unit := range []string{"system", "k3s", "app:notes"} {
		snap := recoverySnap(unit, point.RunID, "4", point.NodeID)
		point.Snapshots = append(point.Snapshots, snap)
		run.Units = append(run.Units, UnitResult{Unit: unit, State: StateSucceeded, SnapshotID: snap.ID})
	}
	if _, err := recoveryPointIndex(t.Context(), repo, point, "disk-uuid"); err == nil {
		t.Fatal("an unindexed recovery was accepted")
	}
	target := Target{Kind: KindUSB, USBUUID: "disk-uuid"}
	a := &Agent{Cfg: Config{BoxID: point.BoxID, NodeID: point.NodeID, Generation: 4, Targets: []Target{target},
		Units: UnitsSpec{System: &SystemSpec{}, K3s: &K3sSpec{}, Apps: []AppSpec{{ID: "notes"}}}}}
	if err := a.recordRecoveryPoint(t.Context(), repo, target, run); err != nil {
		t.Fatal(err)
	}
	if _, err := recoveryPointIndex(t.Context(), repo, point, "disk-uuid"); err == nil {
		t.Fatal("a complete index without the k3s password path was accepted")
	}
	for i := range point.Snapshots {
		if point.Snapshots[i].Tag("unit") == "k3s" {
			point.Snapshots[i].Paths = []string{restoreNodePassword}
		}
	}
	restore, err := recoveryPointIndex(t.Context(), repo, point, "disk-uuid")
	if err != nil || len(restore.Snapshots) != 3 {
		t.Fatalf("complete index: %+v, err=%v", restore, err)
	}
	point.Snapshots[0].ID = randID()
	if _, err := recoveryPointIndex(t.Context(), repo, point, "disk-uuid"); err == nil {
		t.Fatal("substituted snapshot was accepted")
	}
}

func TestRecoveryPostgresWaitsForARealQuery(t *testing.T) {
	ctx, cancel := context.WithTimeout(t.Context(), time.Second)
	defer cancel()
	calls := 0
	err := waitForRecoveryPostgres(ctx, time.Millisecond, func(attempt context.Context) ([]byte, error) {
		calls++
		deadline, ok := attempt.Deadline()
		if outer, _ := ctx.Deadline(); !ok || deadline.After(outer) {
			t.Fatal("probe can outlast the restore readiness deadline")
		}
		switch calls {
		case 1:
			return nil, errors.New("Pod exists in the restored API, but its container does not exist yet")
		case 2:
			return []byte("\n"), nil // the socket-only initialization server
		default:
			return []byte("1\n"), nil
		}
	})
	if err != nil || calls != 3 {
		t.Fatalf("wait returned %v after %d probes", err, calls)
	}
}

func TestRecoveryPostgresReportsCancellationWithoutProbeDetails(t *testing.T) {
	ctx, cancel := context.WithCancel(t.Context())
	defer cancel()
	err := waitForRecoveryPostgres(ctx, time.Millisecond, func(context.Context) ([]byte, error) {
		cancel()
		return nil, errors.New("captured child output")
	})
	if !errors.Is(err, context.Canceled) || strings.Contains(err.Error(), "captured child output") {
		t.Fatalf("unexpected wait error: %v", err)
	}
}

func TestExactRecoveryNeedsPrivateNodePassword(t *testing.T) {
	stage, err := filepath.EvalSymlinks(t.TempDir())
	if err != nil {
		t.Fatal(err)
	}
	path := filepath.Join(stage, "k3s", restoreNodePassword)
	if _, err := recoveryNodePassword(stage); err == nil {
		t.Fatal("an older snapshot without the node password was accepted")
	}
	if err := os.MkdirAll(filepath.Dir(path), 0o700); err != nil {
		t.Fatal(err)
	}
	example := []byte("k3s-password-fixture")
	if err := os.WriteFile(path, example, 0o644); err != nil {
		t.Fatal(err)
	}
	if err := os.Chmod(path, 0o644); err != nil {
		t.Fatal(err)
	}
	if _, err := recoveryNodePassword(stage); err == nil {
		t.Fatal("a nonprivate node password was accepted")
	}
	if err := os.Chmod(path, 0o600); err != nil {
		t.Fatal(err)
	}
	if got, err := recoveryNodePassword(stage); err != nil || got != path {
		t.Fatalf("the private node password was refused: %v", err)
	}
	if err := os.Rename(path, path+".original"); err != nil {
		t.Fatal(err)
	}
	if err := os.Symlink(path+".original", path); err != nil {
		t.Fatal(err)
	}
	if _, err := recoveryNodePassword(stage); err == nil {
		t.Fatal("a node-password symlink was accepted")
	}
}
