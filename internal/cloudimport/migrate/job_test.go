// SPDX-License-Identifier: Apache-2.0

package migrate

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"errors"
	"fmt"
	"io"
	"io/fs"
	"os"
	"path/filepath"
	"sort"
	"strings"
	"testing"
)

// dirShare is the local share stand-in: a folder read the way rclone reads a
// NAS share (relative paths, one copy call per batch).
type dirShare struct {
	root   string
	copies int
	failAt int // cancel the run when this copy call starts (0: never)
	cancel context.CancelFunc
}

func (d *dirShare) List(context.Context) ([]Entry, error) {
	var out []Entry
	err := filepath.WalkDir(d.root, func(p string, e fs.DirEntry, err error) error {
		if err != nil || e.IsDir() {
			return err
		}
		info, err := e.Info()
		if err != nil {
			return err
		}
		rel, _ := filepath.Rel(d.root, p)
		out = append(out, Entry{Path: filepath.ToSlash(rel), Size: info.Size()})
		return nil
	})
	return out, err
}

func (d *dirShare) Copy(ctx context.Context, paths []string, dest string) error {
	d.copies++
	for i, p := range paths {
		if d.failAt == d.copies && i == len(paths)/2 {
			d.cancel() // the box loses power half way through a batch
			return ctx.Err()
		}
		if err := copyFile(filepath.Join(d.root, p), filepath.Join(dest, p)); err != nil {
			return err
		}
	}
	return nil
}

func (d *dirShare) Hash(_ context.Context, path string) (string, error) {
	return fileSHA256(filepath.Join(d.root, path))
}

func copyFile(src, dst string) error {
	if err := os.MkdirAll(filepath.Dir(dst), 0o755); err != nil {
		return err
	}
	in, err := os.Open(src)
	if err != nil {
		return err
	}
	defer in.Close()
	out, err := os.Create(dst)
	if err != nil {
		return err
	}
	if _, err := io.Copy(out, in); err != nil {
		out.Close()
		return err
	}
	return out.Close()
}

func makeShare(t *testing.T, n int) string {
	t.Helper()
	root := t.TempDir()
	for i := 0; i < n; i++ {
		p := filepath.Join(root, fmt.Sprintf("d%02d", i%37), fmt.Sprintf("f%05d.bin", i))
		if err := os.MkdirAll(filepath.Dir(p), 0o755); err != nil {
			t.Fatal(err)
		}
		if err := os.WriteFile(p, []byte(strings.Repeat(fmt.Sprint(i), 1+i%13)), 0o644); err != nil {
			t.Fatal(err)
		}
	}
	// NAS system folders and a password store: listed, never copied.
	for _, p := range []string{"@eaDir/f00001.bin/SYNOPHOTO_THUMB_M.jpg", "#recycle/old.doc", "etc/shadow", "bad:name.txt"} {
		full := filepath.Join(root, p)
		_ = os.MkdirAll(filepath.Dir(full), 0o755)
		if err := os.WriteFile(full, []byte("x"), 0o644); err != nil {
			t.Fatal(err)
		}
	}
	return root
}

func hashTree(t *testing.T, root string, skip func(string) bool) map[string]string {
	t.Helper()
	out := map[string]string{}
	_ = filepath.WalkDir(root, func(p string, e fs.DirEntry, err error) error {
		if err != nil || e.IsDir() {
			return err
		}
		rel, _ := filepath.Rel(root, p)
		if skip != nil && skip(filepath.ToSlash(rel)) {
			return nil
		}
		b, _ := os.ReadFile(p)
		s := sha256.Sum256(b)
		out[filepath.ToSlash(rel)] = hex.EncodeToString(s[:])
		return nil
	})
	return out
}

// Acceptance (#784): copy a share, lose power half way, resume from the saved
// job, and every file matches the source by checksum; finished batches are
// not copied again and the 1 percent sample passed.
func TestResumeAfterInterruptChecksumsMatch(t *testing.T) {
	const n = 3000
	src := makeShare(t, n)
	dest := t.TempDir()
	state := t.TempDir()
	ctx, cancel := context.WithCancel(context.Background())
	share := &dirShare{root: src, failAt: 4, cancel: cancel}
	src0 := Source{Protocol: SMB, Host: "nas.home.arpa", Share: "photos"}

	job, rep, err := Plan(context.Background(), share, PlanOptions{
		Source: src0, ApprovedHosts: []string{"nas.home.arpa"}, Into: "shared", DestDir: dest,
		StateDir: state, BatchSize: 250,
	})
	if err != nil {
		t.Fatal(err)
	}
	if rep.Files != n || rep.Conflicts != 0 || len(rep.Ignored) != 2 || len(rep.Secrets) != 1 || len(rep.BadNames) != 1 {
		t.Fatalf("dry run report: files=%d conflicts=%d ignored=%v secrets=%v bad=%v", rep.Files, rep.Conflicts, rep.Ignored, rep.Secrets, rep.BadNames)
	}

	if _, err := Run(ctx, share, state, job.ID); !errors.Is(err, context.Canceled) {
		t.Fatalf("first run should stop at the power cut, got %v", err)
	}
	st, err := Load(state, job.ID)
	if err != nil {
		t.Fatal(err)
	}
	if st.DoneBatches != 3 || st.Phase != PhaseCopy {
		t.Fatalf("after the cut: done=%d phase=%s, want 3 copy", st.DoneBatches, st.Phase)
	}

	// "Reboot": a new process with a new share connection reads the job back.
	share2 := &dirShare{root: src}
	st, err = Run(context.Background(), share2, state, job.ID)
	if err != nil {
		t.Fatal(err)
	}
	if want := (n+249)/250 - 3; share2.copies != want {
		t.Fatalf("resume copied %d batches, want %d (finished batches are not redone)", share2.copies, want)
	}
	if st.Phase != PhaseDone || st.Sampled != n/100 || len(st.Mismatches) != 0 {
		t.Fatalf("phase=%s sampled=%d mismatches=%v", st.Phase, st.Sampled, st.Mismatches)
	}
	want := hashTree(t, src, func(p string) bool { return Classify(p) != "" })
	got := hashTree(t, dest, nil)
	if len(got) != n || len(want) != n {
		t.Fatalf("copied %d files, source has %d importable, want %d", len(got), len(want), n)
	}
	for p, h := range want {
		if got[p] != h {
			t.Fatalf("%s: checksum differs after resume", p)
		}
	}
}

func TestSampleMismatchFailsTheJob(t *testing.T) {
	src := makeShare(t, 200)
	dest, state := t.TempDir(), t.TempDir()
	share := &dirShare{root: src}
	job, _, err := Plan(context.Background(), share, PlanOptions{
		Source: Source{Protocol: SMB, Host: "nas", Share: "s"}, ApprovedHosts: []string{"nas"},
		Into: "shared", DestDir: dest, StateDir: state,
	})
	if err != nil {
		t.Fatal(err)
	}
	m, _ := LoadManifest(state, job.ID)
	sample := samplePaths(job.ID, m)
	// Corrupt the copy of a sampled file between copy and verify.
	bad := &corrupting{dirShare: share, path: sample[0], dest: dest}
	st, err := Run(context.Background(), bad, state, job.ID)
	if err == nil || st.Phase != PhaseFailed || len(st.Mismatches) != 1 || st.Mismatches[0] != sample[0] {
		t.Fatalf("want failed with one mismatch, got phase=%s mismatches=%v err=%v", st.Phase, st.Mismatches, err)
	}
}

type corrupting struct {
	*dirShare
	path, dest string
}

func (c *corrupting) Copy(ctx context.Context, paths []string, dest string) error {
	if err := c.dirShare.Copy(ctx, paths, dest); err != nil {
		return err
	}
	if i := sort.SearchStrings(paths, c.path); i < len(paths) && paths[i] == c.path {
		return os.WriteFile(filepath.Join(c.dest, c.path), []byte("flipped"), 0o644)
	}
	return nil
}
