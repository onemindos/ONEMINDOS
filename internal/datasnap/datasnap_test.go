// SPDX-License-Identifier: Apache-2.0

package datasnap

import (
	"context"
	"errors"
	"fmt"
	"io"
	"log/slog"
	"os"
	"path/filepath"
	"sort"
	"strings"
	"testing"
	"time"
)

// fakeBtrfs stands in for blkid, mount, umount and btrfs. The "top level" is a
// plain directory; a snapshot is a recursive copy, so the tests see real files.
type fakeBtrfs struct {
	t      *testing.T
	top    string
	fstype string
	calls  []string
	ro     map[string]bool
	def    string
	failOn string // a call prefix that fails once
	failed bool
}

func (f *fakeBtrfs) Run(_ context.Context, name string, args ...string) ([]byte, error) {
	call := strings.ReplaceAll(name+" "+strings.Join(args, " "), f.top, "TOP")
	f.calls = append(f.calls, call)
	if f.failOn != "" && !f.failed && strings.HasPrefix(call, f.failOn) {
		f.failed = true
		return nil, errors.New("simulated failure: " + call)
	}
	switch name {
	case "blkid":
		if f.fstype == "" {
			return nil, errors.New("exit status 2")
		}
		return []byte(f.fstype + "\n"), nil
	case "mount", "umount":
		return nil, nil
	case "btrfs":
		switch strings.Join(args[:2], " ") {
		case "subvolume snapshot":
			ro := args[2] == "-r"
			src, dst := args[len(args)-2], args[len(args)-1]
			if _, err := os.Stat(dst); err == nil {
				return nil, fmt.Errorf("%s exists", dst)
			}
			if err := copyDir(src, dst); err != nil {
				return nil, err
			}
			f.ro[dst] = ro
			return nil, nil
		case "subvolume delete":
			return nil, os.RemoveAll(args[2])
		case "subvolume set-default":
			f.def = args[2]
			return nil, nil
		case "property set":
			f.ro[args[3]] = args[5] == "true"
			return nil, nil
		}
	}
	f.t.Fatalf("unexpected command %q", call)
	return nil, nil
}

func copyDir(src, dst string) error {
	return filepath.Walk(src, func(p string, fi os.FileInfo, err error) error {
		if err != nil {
			return err
		}
		rel, _ := filepath.Rel(src, p)
		d := filepath.Join(dst, rel)
		if fi.IsDir() {
			return os.MkdirAll(d, fi.Mode().Perm())
		}
		b, err := os.ReadFile(p)
		if err != nil {
			return err
		}
		return os.WriteFile(d, b, fi.Mode().Perm())
	})
}

type box struct {
	t   *testing.T
	m   *Manager
	f   *fakeBtrfs
	now time.Time
}

func newBox(t *testing.T, fstype string) *box {
	t.Helper()
	dir := t.TempDir()
	top := filepath.Join(dir, "top")
	dev := filepath.Join(dir, "onemind-data")
	if err := os.WriteFile(dev, nil, 0o600); err != nil {
		t.Fatal(err)
	}
	f := &fakeBtrfs{t: t, top: top, fstype: fstype, ro: map[string]bool{}}
	b := &box{t: t, f: f, now: time.Date(2026, 12, 6, 2, 0, 0, 0, time.UTC)}
	b.m = &Manager{Device: dev, Top: top, Run: f, Log: slog.New(slog.NewTextHandler(io.Discard, nil)),
		Now: func() time.Time { return b.now }}
	b.write("@/onemind/db", "old database")
	b.write("@storage/photo", "owner file")
	return b
}

func (b *box) path(rel string) string { return filepath.Join(b.m.Top, rel) }

func (b *box) write(rel, s string) {
	b.t.Helper()
	p := b.path(rel)
	if err := os.MkdirAll(filepath.Dir(p), 0o755); err != nil {
		b.t.Fatal(err)
	}
	if err := os.WriteFile(p, []byte(s), 0o644); err != nil {
		b.t.Fatal(err)
	}
}

func (b *box) read(rel string) string {
	b.t.Helper()
	s, err := os.ReadFile(b.path(rel))
	if err != nil {
		return "<missing>"
	}
	return string(s)
}

func (b *box) record() *Record {
	b.t.Helper()
	r, err := b.m.load()
	if err != nil || r == nil {
		b.t.Fatalf("record: %v %v", r, err)
	}
	return r
}

func (b *box) snapshots(kind string) []string {
	entries, _ := os.ReadDir(b.path(Dir))
	var out []string
	for _, e := range entries {
		if kindOf(e.Name()) == kind {
			out = append(out, e.Name())
		}
	}
	sort.Strings(out)
	return out
}

func (b *box) take(from, to string) TakeResult {
	b.t.Helper()
	res, err := b.m.Take(context.Background(), from, to, 2)
	if err != nil {
		b.t.Fatal(err)
	}
	b.now = b.now.Add(time.Minute)
	return res
}

func (b *box) boot(version string) BootResult {
	b.t.Helper()
	res, err := b.m.Boot(context.Background(), version)
	if err != nil {
		b.t.Fatalf("boot %s: %v (%+v)", version, err, res)
	}
	b.now = b.now.Add(time.Minute)
	return res
}

// --- taking ---------------------------------------------------------------------

func TestTakeSnapshotsDataReadOnlyAndRecordsIt(t *testing.T) {
	b := newBox(t, "btrfs")
	b.write("@/onemind/bad-releases", "2026-12-01T00:00:00Z version=0.2 verdict=environment-bad\n")
	res := b.take("0.1", "0.2")
	if res.Skipped != "" || res.Snapshot != "20261206T020000Z_pre-update_0.1_to_0.2" {
		t.Fatalf("result %+v", res)
	}
	if got := b.read(Dir + "/" + res.Snapshot + "/onemind/db"); got != "old database" {
		t.Fatalf("snapshot holds %q", got)
	}
	if !b.f.ro[b.m.snap(res.Snapshot)] {
		t.Fatal("snapshot is not read-only")
	}
	if b.read(Dir+"/"+res.Snapshot+"/photo") != "<missing>" {
		t.Fatal("the owner's @storage files belong to snapper, not to the update snapshot")
	}
	r := b.record()
	if r.Phase != PhaseArmed || r.Snapshot != res.Snapshot || r.From != "0.1" || r.To != "0.2" || r.GateVerdicts != 1 {
		t.Fatalf("record %+v", r)
	}
	want := []string{
		"blkid -o value -s TYPE " + b.m.Device,
		"mount -t btrfs -o subvolid=5 " + b.m.Device + " TOP",
		"btrfs subvolume snapshot -r TOP/@ TOP/" + Dir + "/" + res.Snapshot,
		"umount TOP",
	}
	if strings.Join(b.f.calls, "|") != strings.Join(want, "|") {
		t.Fatalf("calls\n%q\nwant\n%q", b.f.calls, want)
	}
}

func TestTakeKeepsTheNewestAndPrunesOlder(t *testing.T) {
	b := newBox(t, "btrfs")
	b.take("0.1", "0.2")
	b.take("0.2", "0.3")
	b.write(Dir+"/20261201T000000Z_post-update_0.0_to_0.1/x", "old post")
	b.write(Dir+"/20261202T000000Z_post-update_0.0_to_0.1/x", "newer post")
	b.write(Dir+"/20261203T000000Z_post-update_0.0_to_0.1/x", "newest post")
	res := b.take("0.3", "0.4")
	pre := b.snapshots(KindPre)
	if len(pre) != 2 || !strings.HasSuffix(pre[0], "_0.2_to_0.3") || !strings.HasSuffix(pre[1], "_0.3_to_0.4") {
		t.Fatalf("pre-update snapshots %v", pre)
	}
	post := b.snapshots(KindPost)
	if len(post) != 2 || !strings.HasPrefix(post[0], "20261202") {
		t.Fatalf("post-update snapshots %v", post)
	}
	if len(res.Pruned) != 2 {
		t.Fatalf("pruned %v", res.Pruned)
	}
	if b.record().Snapshot != res.Snapshot {
		t.Fatal("record does not name the newest snapshot")
	}
}

func TestTakeAgainForTheSameUpdateReplacesIt(t *testing.T) {
	b := newBox(t, "btrfs")
	b.take("0.0", "0.1") // an earlier update's snapshot: kept
	first := b.take("0.1", "0.2")
	b.write("@/onemind/db", "written after the install, before the reboot")
	second := b.take("0.1", "0.2") // the engine refreshes it right before the reboot
	if first.Snapshot == second.Snapshot || len(second.Pruned) != 1 || second.Pruned[0] != first.Snapshot {
		t.Fatalf("first %+v second %+v", first, second)
	}
	pre := b.snapshots(KindPre)
	if len(pre) != 2 || pre[1] != second.Snapshot {
		t.Fatalf("pre-update snapshots %v", pre)
	}
	if got := b.read(Dir + "/" + second.Snapshot + "/onemind/db"); got != "written after the install, before the reboot" {
		t.Fatalf("refreshed snapshot holds %q", got)
	}
}

func TestTakeSkipsWithAReasonAndRunsNothing(t *testing.T) {
	for _, tc := range []struct{ name, fstype, want string }{
		{"ext4", "ext4", "ext4, not btrfs"},
		{"locked LUKS", "crypto_LUKS", "encrypted and still locked"},
		{"blank", "", "no filesystem"},
	} {
		t.Run(tc.name, func(t *testing.T) {
			b := newBox(t, tc.fstype)
			res, err := b.m.Take(context.Background(), "0.1", "0.2", 2)
			if err != nil || !strings.Contains(res.Skipped, tc.want) || res.Snapshot != "" {
				t.Fatalf("result %+v err %v", res, err)
			}
			if len(b.f.calls) != 1 || !strings.HasPrefix(b.f.calls[0], "blkid") {
				t.Fatalf("calls %q", b.f.calls)
			}
		})
	}
	t.Run("no data partition (compose or developer install)", func(t *testing.T) {
		b := newBox(t, "btrfs")
		b.m.Device = filepath.Join(t.TempDir(), "missing")
		res, err := b.m.Take(context.Background(), "0.1", "0.2", 2)
		if err != nil || !strings.Contains(res.Skipped, "no OneMind data partition") || len(b.f.calls) != 0 {
			t.Fatalf("result %+v err %v calls %q", res, err, b.f.calls)
		}
	})
	t.Run("btrfs without @", func(t *testing.T) {
		b := newBox(t, "btrfs")
		os.RemoveAll(b.path("@"))
		res, err := b.m.Take(context.Background(), "0.1", "0.2", 2)
		if err != nil || !strings.Contains(res.Skipped, "no @ subvolume") {
			t.Fatalf("result %+v err %v", res, err)
		}
	})
}

func TestTakeRefusesUnsafeVersions(t *testing.T) {
	b := newBox(t, "btrfs")
	if _, err := b.m.Take(context.Background(), "0.1", "../../etc", 2); err == nil {
		t.Fatal("accepted a version that is a path")
	}
	if len(b.f.calls) != 0 {
		t.Fatalf("ran %q", b.f.calls)
	}
}

// --- booting --------------------------------------------------------------------

// gateRejects simulates the trial boot of `to` and the gate's mark-bad: the new
// version writes data, the gate records its verdict and clears the marker.
func (b *box) newVersionRunsAndGateRejects(to string) {
	b.write("@/onemind/db", "new database (a migrated schema)")
	b.write("@/onemind/new-table", "only the new version knows this")
	b.write("@/onemind/bad-releases", "2026-12-06T02:10:00Z version="+to+" verdict=image-bad\n")
	b.write("@/onemind/update/status.json", `{"state":"trial","target_version":"`+to+`"}`)
	b.write("@/onemind/gate.log", "RESULT mark-bad")
	b.write("@/rauc/central.raucs", "slot B: "+to)
	os.Remove(b.path("@/onemind/pending"))
}

func TestRollbackByTheGateRestoresDataAndKeepsTheNewState(t *testing.T) {
	b := newBox(t, "btrfs")
	b.write("@/onemind/update/status.json", `{"state":"installing"}`)
	pre := b.take("0.1", "0.2").Snapshot
	b.write("@/onemind/pending", "B 0.2\n") // RAUC's pre-install handler

	if res := b.boot("0.2"); res.Action != ActionTrial {
		t.Fatalf("trial boot: %+v", res)
	}
	if b.record().Phase != PhaseTrial {
		t.Fatal("trial not recorded")
	}
	b.newVersionRunsAndGateRejects("0.2")
	b.f.calls = nil

	res := b.boot("0.1")
	if res.Action != ActionRestored || !strings.Contains(res.Detail, "image-bad") {
		t.Fatalf("rollback boot: %+v", res)
	}
	// The old data is back...
	if got := b.read("@/onemind/db"); got != "old database" {
		t.Fatalf("/data has %q", got)
	}
	if b.read("@/onemind/new-table") != "<missing>" {
		t.Fatal("the new version's table is still in /data")
	}
	// ...with the gate's verdict, the engine's state and RAUC's status carried over...
	if !strings.Contains(b.read("@/onemind/bad-releases"), "version=0.2 verdict=image-bad") ||
		!strings.Contains(b.read("@/onemind/update/status.json"), `"trial"`) ||
		b.read("@/onemind/gate.log") != "RESULT mark-bad" || b.read("@/rauc/central.raucs") != "slot B: 0.2" {
		t.Fatal("gate or update state not carried over")
	}
	// ...and what the new version wrote is kept, read-only.
	r := b.record()
	if r.Phase != PhaseRestored || r.Post == "" || !strings.HasSuffix(r.Post, "_post-update_0.1_to_0.2") {
		t.Fatalf("record %+v", r)
	}
	if got := b.read(Dir + "/" + r.Post + "/onemind/new-table"); got != "only the new version knows this" {
		t.Fatalf("post-update snapshot holds %q", got)
	}
	if !b.f.ro[b.m.snap(r.Post)] {
		t.Fatal("post-update snapshot is writable")
	}
	if b.f.def != b.path("@") {
		t.Fatalf("default subvolume %q", b.f.def)
	}
	if b.read(Dir+"/"+pre+"/onemind/db") != "old database" {
		t.Fatal("the pre-update snapshot changed")
	}
	// The engine finds a note saying what happened.
	n, ok := ReadNote(b.path("@/onemind/update"))
	if !ok || n.From != "0.1" || n.To != "0.2" || n.RestoredFrom != pre || n.KeptAs != r.Post {
		t.Fatalf("note %+v %v", n, ok)
	}
	// The next boot of the old version does nothing more.
	if res := b.boot("0.1"); res.Action != ActionNone {
		t.Fatalf("second boot: %+v", res)
	}
}

func TestFellBackTrialRestoresFromTheMarker(t *testing.T) {
	b := newBox(t, "btrfs")
	b.take("0.1", "0.2")
	b.write("@/onemind/pending", "B 0.2\n")
	b.boot("0.2")
	b.write("@/onemind/db", "half-migrated database") // then the trial hangs; GRUB falls back
	res := b.boot("0.1")
	if res.Action != ActionRestored || !strings.Contains(res.Detail, "without a verdict") {
		t.Fatalf("%+v", res)
	}
	if b.read("@/onemind/db") != "old database" {
		t.Fatal("data not restored")
	}
	// The marker comes along, so the gate's fell-back mode marks 0.2 bad on this boot.
	if b.read("@/onemind/pending") != "B 0.2\n" {
		t.Fatalf("marker %q", b.read("@/onemind/pending"))
	}
}

func TestNoRestoreWhenTheNewVersionNeverRan(t *testing.T) {
	b := newBox(t, "btrfs")
	b.take("0.1", "0.2")
	b.write("@/onemind/pending", "B 0.2\n") // kernel panic on every trial boot: userspace never started
	b.write("@/onemind/db", "written by 0.1 after the snapshot")
	if res := b.boot("0.1"); res.Action != ActionNone {
		t.Fatalf("%+v", res)
	}
	if b.read("@/onemind/db") != "written by 0.1 after the snapshot" || b.record().Phase != PhaseArmed {
		t.Fatal("data or record changed")
	}
}

func TestCommittedUpdateKeepsDataEvenAfterAGoBack(t *testing.T) {
	b := newBox(t, "btrfs")
	b.take("0.1", "0.2")
	b.write("@/onemind/pending", "B 0.2\n")
	b.boot("0.2")
	os.Remove(b.path("@/onemind/pending")) // the gate committed 0.2
	b.write("@/onemind/db", "a month of new data")
	if res := b.boot("0.2"); res.Action != ActionCommitted {
		t.Fatalf("%+v", res)
	}
	if res := b.boot("0.1"); res.Action != ActionNone { // the owner went back (P-16)
		t.Fatalf("%+v", res)
	}
	if b.read("@/onemind/db") != "a month of new data" {
		t.Fatal("a committed update's data was rolled back")
	}
}

func TestOwnerGoBackBeforeTheCommitWasRecordedKeepsData(t *testing.T) {
	b := newBox(t, "btrfs")
	b.take("0.1", "0.2")
	b.write("@/onemind/pending", "B 0.2\n")
	b.boot("0.2")
	os.Remove(b.path("@/onemind/pending"))
	b.write("@/onemind/db", "new data")
	b.write("@/onemind/bad-releases", "2026-12-06T03:00:00Z version=0.2 verdict=owner-rollback\n")
	res := b.boot("0.1") // no boot of 0.2 in between to record the commit
	if res.Action != ActionKept || !strings.Contains(res.Detail, "owner went back") {
		t.Fatalf("%+v", res)
	}
	if b.read("@/onemind/db") != "new data" || b.record().Phase != PhaseKept {
		t.Fatal("data restored after an owner's go-back")
	}
}

// Worklist 59: the owner goes back after the commit and asks for the data from before the update too. The data
// comes back and what the newer version wrote is kept read-only; a request naming another update does nothing.
func TestOwnerGoBackWithDataRestoresAndKeepsTheNewerData(t *testing.T) {
	for _, recorded := range []bool{true, false} { // the commit was recorded by a boot of 0.2, or not yet
		b := newBox(t, "btrfs")
		pre := b.take("0.1", "0.2").Snapshot
		b.write("@/onemind/pending", "B 0.2\n")
		b.boot("0.2")
		os.Remove(b.path("@/onemind/pending"))
		b.write("@/onemind/db", "a month of new data")
		if recorded {
			if res := b.boot("0.2"); res.Action != ActionCommitted {
				t.Fatalf("%+v", res)
			}
		}
		b.write("@/onemind/bad-releases", "2026-12-06T03:00:00Z version=0.2 verdict=owner-rollback\n")
		b.write("@/onemind/"+RestoreRequestName, "2026-12-06T03:00:00Z from=0.2 to=0.1 snapshot="+pre+"\n")
		res := b.boot("0.1")
		if res.Action != ActionRestored || !strings.Contains(res.Detail, "asked for the data") {
			t.Fatalf("recorded=%v: %+v", recorded, res)
		}
		r := b.record()
		if b.read("@/onemind/db") != "old database" || r.Phase != PhaseRestored {
			t.Fatalf("recorded=%v: data %q, record %+v", recorded, b.read("@/onemind/db"), r)
		}
		if got := b.read(Dir + "/" + r.Post + "/onemind/db"); got != "a month of new data" || !b.f.ro[b.m.snap(r.Post)] {
			t.Fatalf("recorded=%v: newer data kept as %q", recorded, got)
		}
		if b.read("@/onemind/"+RestoreRequestName) != "<missing>" {
			t.Fatal("the request came along into the restored data")
		}
		if !strings.Contains(b.read("@/onemind/bad-releases"), "verdict=owner-rollback") {
			t.Fatal("the owner's verdict was not carried over")
		}
	}
}

func TestDataRestoreRequestForAnotherUpdateKeepsData(t *testing.T) {
	b := newBox(t, "btrfs")
	b.take("0.1", "0.2")
	b.write("@/onemind/pending", "B 0.2\n")
	b.boot("0.2")
	os.Remove(b.path("@/onemind/pending"))
	b.boot("0.2")
	b.write("@/onemind/db", "new data")
	b.write("@/onemind/bad-releases", "2026-12-06T03:00:00Z version=0.2 verdict=owner-rollback\n")
	b.write("@/onemind/"+RestoreRequestName, "2026-12-06T03:00:00Z from=0.2 to=0.1 snapshot=some-other-snapshot\n")
	if res := b.boot("0.1"); res.Action != ActionNone {
		t.Fatalf("%+v", res)
	}
	if b.read("@/onemind/db") != "new data" {
		t.Fatal("data restored for a request that names another snapshot")
	}
}

func TestOldVerdictBeforeTheSnapshotDoesNotTriggerARestore(t *testing.T) {
	b := newBox(t, "btrfs")
	b.write("@/onemind/bad-releases", "2026-12-01T00:00:00Z version=0.2 verdict=environment-bad\n") // an earlier try
	b.take("0.1", "0.2")
	b.write("@/onemind/pending", "B 0.2\n")
	b.boot("0.2")
	os.Remove(b.path("@/onemind/pending"))
	b.write("@/onemind/db", "new data")
	if res := b.boot("0.1"); res.Action != ActionKept {
		t.Fatalf("%+v", res)
	}
	if b.read("@/onemind/db") != "new data" {
		t.Fatal("restored on a verdict that predates the snapshot")
	}
}

func TestInterruptedRestoreFinishesOnTheNextBoot(t *testing.T) {
	for _, step := range []string{"btrfs subvolume snapshot TOP/" + Dir, "btrfs subvolume set-default", "btrfs property set"} {
		t.Run(step, func(t *testing.T) {
			b := newBox(t, "btrfs")
			b.take("0.1", "0.2")
			b.write("@/onemind/pending", "B 0.2\n")
			b.boot("0.2")
			b.newVersionRunsAndGateRejects("0.2")
			b.f.failOn = step
			if res, err := b.m.Boot(context.Background(), "0.1"); err == nil || res.Action == ActionRestored {
				t.Fatalf("the failure did not stop the restore: %+v", res)
			}
			if b.record().Phase != PhaseRestoring {
				t.Fatalf("phase %q", b.record().Phase)
			}
			if !isDir(b.path("@")) && !isDir(b.path(restoreTmp)) {
				t.Fatal("no data subvolume left to mount")
			}
			res := b.boot("0.1")
			if res.Action != ActionRestored || b.read("@/onemind/db") != "old database" {
				t.Fatalf("%+v, /data has %q", res, b.read("@/onemind/db"))
			}
			r := b.record()
			if b.read(Dir+"/"+r.Post+"/onemind/new-table") != "only the new version knows this" || !b.f.ro[b.m.snap(r.Post)] {
				t.Fatal("the new version's data is not kept read-only")
			}
			if len(b.snapshots(KindPost)) != 1 || isDir(b.path(restoreTmp)) {
				t.Fatalf("left behind: %v, restore dir %v", b.snapshots(KindPost), isDir(b.path(restoreTmp)))
			}
		})
	}
}

func TestNoNewSnapshotWhileARestoreIsUnfinished(t *testing.T) {
	b := newBox(t, "btrfs")
	b.take("0.1", "0.2")
	b.write("@/onemind/pending", "B 0.2\n")
	b.boot("0.2")
	b.newVersionRunsAndGateRejects("0.2")
	b.f.failOn = "btrfs subvolume set-default"
	if _, err := b.m.Boot(context.Background(), "0.1"); err == nil {
		t.Fatal("the simulated failure did not stop the restore")
	}
	if _, err := b.m.Take(context.Background(), "0.1", "0.3", 2); err == nil || !strings.Contains(err.Error(), "has not finished") {
		t.Fatalf("took a new snapshot over an unfinished restore: %v", err)
	}
	if b.record().Phase != PhaseRestoring {
		t.Fatal("record overwritten")
	}
}

func TestPowerCutBetweenTheRenamesIsFinished(t *testing.T) {
	b := newBox(t, "btrfs")
	b.take("0.1", "0.2")
	b.write("@/onemind/pending", "B 0.2\n")
	b.boot("0.2")
	b.newVersionRunsAndGateRejects("0.2")
	// Do steps 1-4 by hand, as if the power went out right after "@" was renamed.
	r := b.record()
	r.Phase, r.Post, r.Reason = PhaseRestoring, "20261206T030000Z_post-update_0.1_to_0.2", "the health gate turned 0.2 away"
	if err := b.m.save(r); err != nil {
		t.Fatal(err)
	}
	if err := copyDir(b.path(Dir+"/"+r.Snapshot), b.path(restoreTmp)); err != nil {
		t.Fatal(err)
	}
	if err := os.Rename(b.path("@"), b.path(Dir+"/"+r.Post)); err != nil {
		t.Fatal(err)
	}
	res := b.boot("0.1")
	if res.Action != ActionRestored || b.read("@/onemind/db") != "old database" || b.f.def != b.path("@") {
		t.Fatalf("%+v", res)
	}
	if b.read(Dir+"/"+r.Post+"/onemind/new-table") != "only the new version knows this" {
		t.Fatal("post-update data lost")
	}
}

func TestRestoreRefusedWhenThePreUpdateSnapshotIsGone(t *testing.T) {
	b := newBox(t, "btrfs")
	pre := b.take("0.1", "0.2").Snapshot
	b.write("@/onemind/pending", "B 0.2\n")
	b.boot("0.2")
	b.newVersionRunsAndGateRejects("0.2")
	os.RemoveAll(b.path(Dir + "/" + pre))
	res, err := b.m.Boot(context.Background(), "0.1")
	if err == nil || res.Action == ActionRestored || b.record().Phase != PhaseRestoreFailed {
		t.Fatalf("%+v %v", res, err)
	}
	if b.read("@/onemind/db") != "new database (a migrated schema)" {
		t.Fatal("data touched without a snapshot to restore")
	}
}

func TestBootSkipsANonBtrfsDisk(t *testing.T) {
	b := newBox(t, "ext4")
	res, err := b.m.Boot(context.Background(), "0.1")
	if err != nil || res.Action != ActionSkipped || !strings.Contains(res.Detail, "ext4") {
		t.Fatalf("%+v %v", res, err)
	}
}

func TestCarryOverNeverFollowsSymlinks(t *testing.T) {
	b := newBox(t, "btrfs")
	secret := filepath.Join(t.TempDir(), "shadow")
	if err := os.WriteFile(secret, []byte("secret"), 0o600); err != nil {
		t.Fatal(err)
	}
	b.write("dst/onemind/x", "")
	if err := os.MkdirAll(b.path("src/onemind"), 0o755); err != nil {
		t.Fatal(err)
	}
	if err := os.Symlink(secret, b.path("src/onemind/bad-releases")); err != nil {
		t.Fatal(err)
	}
	if err := carryOver(b.path("src"), b.path("dst"), b.m.Log); err != nil {
		t.Fatal(err)
	}
	if b.read("dst/onemind/bad-releases") != "<missing>" {
		t.Fatal("followed a symbolic link")
	}
}

func TestRequestAndResultRoundTrip(t *testing.T) {
	dir := t.TempDir()
	if err := WriteResult(dir, Result{From: "0", To: "1"}); err != nil {
		t.Fatal(err)
	}
	if err := WriteRequest(dir, Request{From: "0.1", To: "0.2", Keep: 2}); err != nil {
		t.Fatal(err)
	}
	if _, err := ReadResult(dir); !errors.Is(err, os.ErrNotExist) {
		t.Fatal("an old result survived a new request")
	}
	r, err := ReadRequest(dir)
	if err != nil || r != (Request{From: "0.1", To: "0.2", Keep: 2}) {
		t.Fatalf("%+v %v", r, err)
	}
}

func TestBootedVersion(t *testing.T) {
	p := filepath.Join(t.TempDir(), "os-release")
	os.WriteFile(p, []byte("ID=debian\nONEMIND_VERSION=\"0.1.20261206\"\n"), 0o644)
	if v, err := BootedVersion(p); err != nil || v != "0.1.20261206" {
		t.Fatalf("%q %v", v, err)
	}
}
