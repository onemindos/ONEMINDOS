// SPDX-License-Identifier: Apache-2.0

package backup

import (
	"context"
	"encoding/json"
	"errors"
	"io/fs"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

// fakeCoW stands in for btrfs and `cp --reflink` on any OS: every folder counts as copy-on-write unless
// it is under a path named in notCoW, and the clone is a plain recursive copy.
func fakeCoW(t *testing.T, notCoW ...string) *int {
	t.Helper()
	copies := 0
	oldCheck, oldCopy := cowCheck, reflinkCopy
	cowCheck = func(p string) (bool, string, error) {
		for _, n := range notCoW {
			if strings.Contains(p, n) {
				return false, "the data disk is not btrfs", nil
			}
		}
		return true, "", nil
	}
	reflinkCopy = func(_ context.Context, src, dst string) error {
		copies++
		if strings.Contains(src, "fail-copy") {
			return errors.New("copy-on-write clone failed: no space left on device")
		}
		return filepath.WalkDir(src, func(p string, d fs.DirEntry, err error) error {
			if err != nil {
				return err
			}
			rel, _ := filepath.Rel(src, p)
			out := filepath.Join(dst, rel)
			if d.IsDir() {
				return os.MkdirAll(out, 0o700)
			}
			b, err := os.ReadFile(p)
			if err != nil {
				return err
			}
			return os.WriteFile(out, b, 0o600)
		})
	}
	t.Cleanup(func() { cowCheck, reflinkCopy = oldCheck, oldCopy })
	return &copies
}

func snapResult(t *testing.T, r JobResult) VolumeSnapResult {
	t.Helper()
	b, _ := json.Marshal(r.Result)
	var out VolumeSnapResult
	if err := json.Unmarshal(b, &out); err != nil {
		t.Fatal(err)
	}
	return out
}

func readFile(t *testing.T, p string) string {
	t.Helper()
	b, err := os.ReadFile(p)
	if err != nil {
		t.Fatal(err)
	}
	return string(b)
}

func notesParams(extra map[string]any) map[string]any {
	p := map[string]any{"app_id": "notes", "volumes": []VolumeRef{notesVol}}
	for k, v := range extra {
		p[k] = v
	}
	return p
}

func TestVolumesSnapshotThenRestoreKeepsTheReplacedData(t *testing.T) {
	m := newManagedFixture(t)
	fakeCoW(t)
	live := m.path("storage/pvc-1111_app-notes_data")

	probe := snapResult(t, m.ok(t, KindVolumesProbe, notesParams(nil)))
	if !probe.Available || len(probe.Volumes) != 1 || !probe.Volumes[0].Available {
		t.Fatalf("probe: %+v", probe)
	}
	m.ok(t, KindVolumesSnapshot, notesParams(map[string]any{"tag": "r1-pre"}))
	snap := m.path("storage/.onemind-rollback/notes/r1-pre/pvc-1111_app-notes_data")
	if readFile(t, filepath.Join(snap, "notes.txt")) != "v1" || readFile(t, filepath.Join(snap, "sub/deep.txt")) != "deep-v1" {
		t.Fatal("the snapshot does not hold the data as it was")
	}

	m.write("storage/pvc-1111_app-notes_data/notes.txt", "v2-migrated") // the update changed the data
	m.ok(t, KindVolumesRestore, notesParams(map[string]any{"tag": "r1-pre", "keep_tag": "r2-failed"}))
	if readFile(t, filepath.Join(live, "notes.txt")) != "v1" {
		t.Fatal("the live volume was not brought back to the pre-update data")
	}
	kept := m.path("storage/.onemind-rollback/notes/r2-failed/pvc-1111_app-notes_data/notes.txt")
	if readFile(t, kept) != "v2-migrated" {
		t.Fatal("the data of the failed version was not kept")
	}
	if readFile(t, filepath.Join(snap, "notes.txt")) != "v1" {
		t.Fatal("restoring must leave the pre-update snapshot in place")
	}

	gone := snapResult(t, m.ok(t, KindVolumesForget, map[string]any{"app_id": "notes", "tags": []string{"r2-failed"}}))
	if gone.Forgotten != 1 {
		t.Fatalf("forget: %+v", gone)
	}
	if _, err := os.Lstat(filepath.Dir(kept)); !os.IsNotExist(err) {
		t.Fatal("the forgotten snapshot is still there")
	}
	m.ok(t, KindVolumesForget, map[string]any{"app_id": "notes", "all": true})
	if _, err := os.Lstat(m.path("storage/.onemind-rollback/notes")); !os.IsNotExist(err) {
		t.Fatal("forget all left snapshots behind")
	}
	if readFile(t, filepath.Join(live, "notes.txt")) != "v1" {
		t.Fatal("forgetting snapshots touched the live volume")
	}
}

func TestVolumesNotOnBtrfsAreUnavailableNotCopied(t *testing.T) {
	m := newManagedFixture(t)
	copies := fakeCoW(t, "pvc-1111")
	r := snapResult(t, m.ok(t, KindVolumesSnapshot, notesParams(map[string]any{"tag": "r1-pre"})))
	if r.Available || !strings.Contains(r.Reason, "not btrfs") {
		t.Fatalf("want unavailable with the reason, got %+v", r)
	}
	if *copies != 0 {
		t.Fatal("a volume that cannot be cloned must not be copied the slow way")
	}
	if _, err := os.Lstat(m.path("storage/.onemind-rollback")); !os.IsNotExist(err) {
		t.Fatal("an unavailable snapshot left folders behind")
	}
	missing := snapResult(t, m.ok(t, KindVolumesProbe, map[string]any{"app_id": "notes",
		"volumes": []VolumeRef{{Namespace: "app-notes", Claim: "other", Volume: "pvc-9999"}}}))
	if missing.Available || !strings.Contains(missing.Reason, "not on this machine") {
		t.Fatalf("a volume on another machine: %+v", missing)
	}
	none := snapResult(t, m.ok(t, KindVolumesProbe, map[string]any{"app_id": "notes"}))
	if none.Available || none.Reason != "the app has no data volumes" {
		t.Fatalf("no volumes: %+v", none)
	}
}

func TestVolumesRestoreFailurePutsTheLiveDataBack(t *testing.T) {
	m := newManagedFixture(t)
	fakeCoW(t)
	failing := VolumeRef{Namespace: "app-notes", Claim: "fail-copy", Volume: "pvc-3333"}
	m.write("storage/pvc-3333_app-notes_fail-copy/db.sqlite", "live-b")
	m.write("storage/.onemind-rollback/notes/r1-pre/pvc-1111_app-notes_data/notes.txt", "old-a")
	m.write("storage/.onemind-rollback/notes/r1-pre/pvc-3333_app-notes_fail-copy/db.sqlite", "old-b")
	m.write("storage/pvc-1111_app-notes_data/notes.txt", "live-a")
	_, r, _ := m.do(t, KindVolumesRestore, map[string]any{"app_id": "notes", "tag": "r1-pre", "keep_tag": "r2-failed",
		"volumes": []VolumeRef{notesVol, failing}})
	if r.State != StateFailed || !strings.Contains(r.Error, "no space left") {
		t.Fatalf("want the clone failure, got %+v", r)
	}
	if readFile(t, m.path("storage/pvc-1111_app-notes_data/notes.txt")) != "live-a" ||
		readFile(t, m.path("storage/pvc-3333_app-notes_fail-copy/db.sqlite")) != "live-b" {
		t.Fatal("a failed restore must leave every volume as it was")
	}
}

func TestVolumesJobsRefuseBadParams(t *testing.T) {
	m := newManagedFixture(t)
	fakeCoW(t)
	for name, p := range map[string]map[string]any{
		"path in tag":    notesParams(map[string]any{"tag": "../../etc"}),
		"same tags":      notesParams(map[string]any{"tag": "r1", "keep_tag": "r1"}),
		"bad app":        {"app_id": "../x", "volumes": []VolumeRef{notesVol}, "tag": "r1"},
		"unknown field":  notesParams(map[string]any{"tag": "r1", "path": "/"}),
		"forget nothing": {"app_id": "notes"},
	} {
		kind := KindVolumesSnapshot
		if name == "same tags" {
			kind = KindVolumesRestore
		}
		if name == "forget nothing" {
			kind = KindVolumesForget
		}
		if code, _, body := m.do(t, kind, p); code != 400 {
			t.Errorf("%s: want 400, got %d %s", name, code, body)
		}
	}
}
