// SPDX-License-Identifier: Apache-2.0

package update

import (
	"context"
	"errors"
	"os"
	"path/filepath"
	"strings"
	"testing"

	"github.com/onemindos/onemindos/internal/datasnap"
	"github.com/onemindos/onemindos/internal/heartbeat"
)

type fakeLocal struct {
	c    *calls
	n    int
	skip string
	err  error
}

func (f *fakeLocal) Take(_ context.Context, from, to string) (LocalSnapshot, error) {
	f.c.log = append(f.c.log, "local "+from+"->"+to)
	f.n++
	if f.err != nil || f.skip != "" {
		return LocalSnapshot{Skipped: f.skip}, f.err
	}
	return LocalSnapshot{Name: "snap" + string(rune('0'+f.n))}, nil
}

// Gap 1 of note 20 section 4: a box with no backup destination still gets a
// local snapshot, taken after restic and right before RAUC writes the slot,
// and taken again right before the reboot.
func TestLocalSnapshotBeforeEveryInstallEvenWithoutBackup(t *testing.T) {
	f := newFixture(t, "security", "window = any\n")
	f.eng.Snapshotter = nil // no backup destination
	f.eng.Local = &fakeLocal{c: f.calls}
	f.add("vm", "0.1.1", true)
	f.publish(0)
	if _, err := f.run(ModeScheduled); err != nil {
		t.Fatal(err)
	}
	wantCalls(t, f.calls, "local 0.1.0->0.1.1", "install onemind-vm-0.1.1.raucb", "local 0.1.0->0.1.1", "reboot")
	st := f.status()
	if st.LocalSnapshot != "snap2" || st.LocalSnapshotSkipped != "" || st.Snapshot != "none" {
		t.Fatalf("status %+v", st)
	}
	for _, w := range st.Warnings {
		if strings.Contains(w, "local data snapshot") {
			t.Fatalf("warned although the snapshot was taken: %q", w)
		}
	}
}

func TestLocalSnapshotOrderWithRestic(t *testing.T) {
	f := newFixture(t, "stable", "window = any\n")
	f.eng.Local = &fakeLocal{c: f.calls}
	f.add("vm", "0.1.1", true)
	f.publish(0)
	if _, err := f.eng.RunTarget(context.Background(), "0.1.1"); err != nil {
		t.Fatal(err)
	}
	wantCalls(t, f.calls, "snapshot 0.1.0->0.1.1", "local 0.1.0->0.1.1", "install onemind-vm-0.1.1.raucb", "local 0.1.0->0.1.1", "reboot")
}

func TestLocalSnapshotSkipIsRecordedAndTheUpdateGoesOn(t *testing.T) {
	f := newFixture(t, "security", "window = any\n")
	f.eng.Local = &fakeLocal{c: f.calls, skip: "the data disk is ext4, not btrfs"}
	f.add("vm", "0.1.1", true)
	f.publish(0)
	if _, err := f.run(ModeScheduled); err != nil {
		t.Fatal(err)
	}
	// No refresh before the reboot: there is no snapshot to refresh.
	wantCalls(t, f.calls, "snapshot 0.1.0->0.1.1", "local 0.1.0->0.1.1", "install onemind-vm-0.1.1.raucb", "reboot")
	st := f.status()
	if st.LocalSnapshot != "" || st.LocalSnapshotSkipped != "the data disk is ext4, not btrfs" {
		t.Fatalf("status %+v", st)
	}
	if len(st.Warnings) != 1 || !strings.Contains(st.Warnings[0], "no local data snapshot") || !strings.Contains(st.Warnings[0], "ext4") {
		t.Fatalf("warnings %q", st.Warnings)
	}
}

func TestLocalSnapshotFailureStopsTheInstallUnlessAllowed(t *testing.T) {
	f := newFixture(t, "security", "window = any\n")
	f.eng.Local = &fakeLocal{c: f.calls, err: errors.New("btrfs: no space left on device")}
	f.add("vm", "0.1.1", true)
	f.publish(0)
	if _, err := f.run(ModeScheduled); err == nil || !strings.Contains(err.Error(), "local data snapshot: btrfs: no space left") {
		t.Fatalf("err = %v", err)
	}
	wantCalls(t, f.calls, "snapshot 0.1.0->0.1.1", "local 0.1.0->0.1.1")
	if st := f.status(); st.State != heartbeat.UpdateError {
		t.Fatalf("state %s", st.State)
	}

	g := newFixture(t, "security", "window = any\nrequire_local_snapshot = false\n")
	g.eng.Local = &fakeLocal{c: g.calls, err: errors.New("btrfs: no space left on device")}
	g.add("vm", "0.1.1", true)
	g.publish(0)
	if _, err := g.run(ModeScheduled); err != nil {
		t.Fatal(err)
	}
	wantCalls(t, g.calls, "snapshot 0.1.0->0.1.1", "local 0.1.0->0.1.1", "install onemind-vm-0.1.1.raucb", "reboot")
	if st := g.status(); !strings.HasPrefix(st.LocalSnapshotSkipped, "failed: btrfs") || len(st.Warnings) != 1 {
		t.Fatalf("status %+v", st)
	}
}

func TestFailedRefreshKeepsTheFirstSnapshot(t *testing.T) {
	f := newFixture(t, "security", "window = any\n")
	l := &fakeLocal{c: f.calls}
	f.eng.Local = l
	f.add("vm", "0.1.1", true)
	f.publish(0)
	f.eng.Installer = installThen{f.eng.Installer, func() { l.err = errors.New("busy") }}
	if _, err := f.run(ModeScheduled); err != nil {
		t.Fatal(err)
	}
	if st := f.status(); st.LocalSnapshot != "snap1" || st.State != heartbeat.UpdatePendingReboot {
		t.Fatalf("status %+v", st)
	}
}

type installThen struct {
	Installer
	after func()
}

func (i installThen) Install(ctx context.Context, b string) error {
	err := i.Installer.Install(ctx, b)
	i.after()
	return err
}

// Gap 2: the rollback verdict says that the data came back, from the note the
// boot-time restore left (internal/datasnap).
func TestRollbackReportsTheDataRestore(t *testing.T) {
	f := newFixture(t, "security", "window = any\n")
	f.eng.Local = &fakeLocal{c: f.calls}
	f.add("vm", "0.1.1", true)
	f.publish(0)
	if _, err := f.run(ModeScheduled); err != nil {
		t.Fatal(err)
	}
	os.Remove(filepath.Join(f.dir, "gate", "pending"))
	f.write("os-release", "ONEMIND_VERSION=\"0.1.0\"\nONEMIND_BOARD=\"vm\"\n")
	f.write("gate/bad-releases", "2026-12-06T03:05:00Z version=0.1.1 verdict=image-bad\n")
	note := datasnap.Note{From: "0.1.0", To: "0.1.1", RestoredFrom: "T_pre-update_0.1.0_to_0.1.1", KeptAs: "T_post-update_0.1.0_to_0.1.1"}
	if err := writeNoteForTest(f.cfg.StateDir, note); err != nil {
		t.Fatal(err)
	}
	if _, err := f.run(ModeScheduled); err != nil {
		t.Fatal(err)
	}
	st := f.status()
	if st.State != heartbeat.UpdateRolledBack || !strings.Contains(st.LastResult, "put back from local snapshot T_pre-update_0.1.0_to_0.1.1") ||
		!strings.Contains(st.LastResult, "kept read-only as T_post-update_0.1.0_to_0.1.1") || !strings.Contains(st.History[0].Detail, "put back") {
		t.Fatalf("status %+v", st)
	}
	if _, ok := datasnap.ReadNote(f.cfg.StateDir); ok {
		t.Fatal("the note is reported once and removed")
	}
}

func writeNoteForTest(dir string, n datasnap.Note) error {
	if err := os.MkdirAll(dir, 0o755); err != nil {
		return err
	}
	return os.WriteFile(filepath.Join(dir, datasnap.NoteName),
		[]byte(`{"from":"`+n.From+`","to":"`+n.To+`","restored_from":"`+n.RestoredFrom+`","kept_as":"`+n.KeptAs+`"}`), 0o644)
}

func TestLocalSnapshotUnit(t *testing.T) {
	dir := t.TempDir()
	unit := filepath.Join(dir, "unit")
	u := localSnapshotUnit{StateDir: dir, Keep: 2, UnitFile: unit}
	ctx := context.Background()

	if ls, err := u.Take(ctx, "0.1", "0.2"); err != nil || !strings.Contains(ls.Skipped, "not a OneMind A/B image") {
		t.Fatalf("no unit: %+v %v", ls, err)
	}
	if err := os.WriteFile(unit, nil, 0o644); err != nil {
		t.Fatal(err)
	}
	answer := func(r datasnap.Result, startErr error) func(context.Context) error {
		return func(context.Context) error {
			req, err := datasnap.ReadRequest(dir)
			if err != nil || req.Keep != 2 {
				t.Fatalf("request %+v %v", req, err)
			}
			r.From, r.To = req.From, req.To
			if err := datasnap.WriteResult(dir, r); err != nil {
				t.Fatal(err)
			}
			return startErr
		}
	}
	u.Start = answer(datasnap.Result{Snapshot: "T_pre-update_0.1_to_0.2"}, nil)
	if ls, err := u.Take(ctx, "0.1", "0.2"); err != nil || ls.Name != "T_pre-update_0.1_to_0.2" {
		t.Fatalf("taken: %+v %v", ls, err)
	}
	u.Start = answer(datasnap.Result{Skipped: "the data disk is ext4, not btrfs"}, nil)
	if ls, err := u.Take(ctx, "0.1", "0.2"); err != nil || ls.Skipped == "" {
		t.Fatalf("skipped: %+v %v", ls, err)
	}
	u.Start = answer(datasnap.Result{Error: "snapshot the data subvolume: no space"}, errors.New("exit status 1"))
	if _, err := u.Take(ctx, "0.1", "0.2"); err == nil || !strings.Contains(err.Error(), "no space") {
		t.Fatalf("error: %v", err)
	}
	u.Start = func(context.Context) error { return errors.New("Unit onemind-data-snapshot.service failed") }
	if _, err := u.Take(ctx, "0.1", "0.2"); err == nil || !strings.Contains(err.Error(), "failed") {
		t.Fatalf("no result: %v", err)
	}
	// A stale result for another update is never taken as this one's.
	u.Start = func(context.Context) error {
		return datasnap.WriteResult(dir, datasnap.Result{From: "0.0", To: "0.1", Snapshot: "old"})
	}
	if _, err := u.Take(ctx, "0.1", "0.2"); err == nil {
		t.Fatal("accepted a result for another update")
	}
}

func TestLocalSnapshotConfig(t *testing.T) {
	c, err := ParseConfig([]byte("channel = stable\nurl = https://u.example\n"))
	if err != nil {
		t.Fatal(err)
	}
	if !c.LocalSnapshot || c.LocalSnapshotKeep != 2 || !c.RequireLocalSnapshot {
		t.Fatalf("defaults %+v", c)
	}
	if _, ok := New(c, nil).Local.(localSnapshotUnit); !ok {
		t.Fatal("New does not wire the snapshot unit")
	}
	c, err = ParseConfig([]byte("channel = stable\nurl = https://u.example\nlocal_snapshot = off\nlocal_snapshot_keep = 5\nrequire_local_snapshot = false\n"))
	if err != nil {
		t.Fatal(err)
	}
	if c.LocalSnapshot || c.LocalSnapshotKeep != 5 || c.RequireLocalSnapshot {
		t.Fatalf("parsed %+v", c)
	}
	if ls, _ := New(c, nil).Local.Take(context.Background(), "0.1", "0.2"); !strings.Contains(ls.Skipped, "local_snapshot = off") {
		t.Fatalf("off: %+v", ls)
	}
	for _, bad := range []string{"local_snapshot = maybe", "local_snapshot_keep = 0", "local_snapshot_keep = 11"} {
		if _, err := ParseConfig([]byte("channel = stable\nurl = https://u.example\n" + bad + "\n")); err == nil {
			t.Fatalf("accepted %q", bad)
		}
	}
}
