// SPDX-License-Identifier: Apache-2.0

package main

import (
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func goodRequest() recoveryRequest {
	return recoveryRequest{Mount: "/run/onemind/backup/1234-ABCD", Box: "0123456789ab", Run: "run-20261202.1", Staging: "/data/onemind/backup"}
}

func TestRequestRefusesValuesThatCouldAddLinesOrArguments(t *testing.T) {
	for name, edit := range map[string]func(*recoveryRequest){
		"newline in box":     func(r *recoveryRequest) { r.Box = "abc\nONEMIND_RECOVERY_STAGING=/" },
		"space in mount":     func(r *recoveryRequest) { r.Mount = "/run/onemind/backup/a b" },
		"relative staging":   func(r *recoveryRequest) { r.Staging = "data/onemind" },
		"dot-dot staging":    func(r *recoveryRequest) { r.Staging = "/data/onemind/../../etc" },
		"trailing slash":     func(r *recoveryRequest) { r.Mount = "/run/onemind/backup/" },
		"dollar in run":      func(r *recoveryRequest) { r.Run = "${HOME}" },
		"empty box":          func(r *recoveryRequest) { r.Box = "" },
		"quote in mount":     func(r *recoveryRequest) { r.Mount = `/run/"x` },
		"semicolon staging":  func(r *recoveryRequest) { r.Staging = "/data;rm" },
		"too long run":       func(r *recoveryRequest) { r.Run = strings.Repeat("a", 129) },
		"comma in box (tag)": func(r *recoveryRequest) { r.Box = "a,b" },
		"staging off /data":  func(r *recoveryRequest) { r.Staging = "/etc/onemind" },
		"staging lookalike":  func(r *recoveryRequest) { r.Staging = "/data/onemind/backup-evil" },
	} {
		r := goodRequest()
		edit(&r)
		dir := t.TempDir()
		if err := writeRequest(dir, r, strings.NewReader("kit-key")); err == nil {
			t.Errorf("%s: accepted %+v", name, r)
		}
		if _, err := os.Stat(filepath.Join(dir, "key")); err == nil {
			t.Errorf("%s: the key was written for a refused request", name)
		}
	}
}

func TestRequestWritesPrivateFilesTheUnitReads(t *testing.T) {
	dir := filepath.Join(t.TempDir(), "box-recovery")
	if err := os.MkdirAll(dir, 0o755); err != nil {
		t.Fatal(err)
	}
	// A stale result from an earlier run must not be shown as this run's answer.
	if err := os.WriteFile(filepath.Join(dir, "result"), []byte("/old/stage\n"), 0o600); err != nil {
		t.Fatal(err)
	}
	if err := writeRequest(dir, goodRequest(), strings.NewReader("kit-key-from-the-printed-kit\n")); err != nil {
		t.Fatal(err)
	}
	st, err := os.Stat(dir)
	if err != nil || st.Mode().Perm() != 0o700 {
		t.Fatalf("request folder mode: %v %v", st.Mode(), err)
	}
	for name, want := range map[string]string{
		"key": "kit-key-from-the-printed-kit\n",
		"request.env": "ONEMIND_RECOVERY_USB=/run/onemind/backup/1234-ABCD\nONEMIND_RECOVERY_BOX=0123456789ab\n" +
			"ONEMIND_RECOVERY_RUN=run-20261202.1\nONEMIND_RECOVERY_STAGING=/data/onemind/backup\n",
	} {
		path := filepath.Join(dir, name)
		got, err := os.ReadFile(path)
		if err != nil || string(got) != want {
			t.Fatalf("%s = %q, %v", name, got, err)
		}
		if st, _ := os.Stat(path); st.Mode().Perm() != 0o600 {
			t.Fatalf("%s mode %v", name, st.Mode())
		}
	}
	if _, err := os.Stat(filepath.Join(dir, "result")); err == nil {
		t.Fatal("the stale result was kept")
	}
}

func TestRequestNeverFollowsALinkedFolderOrKeyFile(t *testing.T) {
	base := t.TempDir()
	elsewhere := filepath.Join(base, "elsewhere")
	if err := os.Mkdir(elsewhere, 0o700); err != nil {
		t.Fatal(err)
	}
	linked := filepath.Join(base, "box-recovery")
	if err := os.Symlink(elsewhere, linked); err != nil {
		t.Fatal(err)
	}
	if err := writeRequest(linked, goodRequest(), strings.NewReader("kit-key")); err == nil {
		t.Fatal("a linked request folder was accepted")
	}
	// A planted link at the key's name is removed, not written through.
	dir := filepath.Join(base, "real")
	if err := os.Mkdir(dir, 0o700); err != nil {
		t.Fatal(err)
	}
	target := filepath.Join(elsewhere, "target")
	if err := os.Symlink(target, filepath.Join(dir, "key")); err != nil {
		t.Fatal(err)
	}
	if err := writeRequest(dir, goodRequest(), strings.NewReader("kit-key")); err != nil {
		t.Fatal(err)
	}
	if _, err := os.Lstat(target); err == nil {
		t.Fatal("the key was written through a planted link")
	}
}

func TestRequestNeedsAKey(t *testing.T) {
	if err := writeRequest(t.TempDir(), goodRequest(), strings.NewReader("")); err == nil {
		t.Fatal("an empty key was accepted")
	}
}
