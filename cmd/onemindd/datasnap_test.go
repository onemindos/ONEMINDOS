// SPDX-License-Identifier: Apache-2.0

package main

import (
	"os"
	"path/filepath"
	"strings"
	"testing"
)

// The rollback line goes to every terminal the kernel console runs on, not only to /dev/console, which the boot
// splash swallows during early boot (QEMU battery T4d never saw ONEMIND-DATA-ROLLBACK on the serial port).
func TestWriteTerminalsReachesEveryConsole(t *testing.T) {
	dir := t.TempDir()
	a, b := filepath.Join(dir, "ttyS0"), filepath.Join(dir, "tty0")
	for _, p := range []string{a, b} {
		if err := os.WriteFile(p, nil, 0o600); err != nil {
			t.Fatal(err)
		}
	}
	line := "ONEMIND-DATA-ROLLBACK: restored: data from before 3 put back"
	if n := writeTerminals([]string{a, filepath.Join(dir, "missing"), b}, line); n != 2 {
		t.Fatalf("wrote to %d terminals, want 2 (a missing one is skipped)", n)
	}
	for _, p := range []string{a, b} {
		got, _ := os.ReadFile(p)
		if string(got) != line+"\r\n" {
			t.Fatalf("%s got %q", p, got)
		}
	}
}

func TestToConsolesReadsActiveConsoles(t *testing.T) {
	dir := t.TempDir()
	active := filepath.Join(dir, "active")
	// Names only: "ttyS0 tty0"; a name with a slash or a dot is never opened.
	if err := os.WriteFile(active, []byte("ttyS0 ../etc/x tty0\n"), 0o600); err != nil {
		t.Fatal(err)
	}
	fallback := filepath.Join(dir, "console")
	if err := os.WriteFile(fallback, nil, 0o600); err != nil {
		t.Fatal(err)
	}
	oldActive, oldDir, oldFallback := activeConsoles, consoleDir, consoleFallback
	t.Cleanup(func() { activeConsoles, consoleDir, consoleFallback = oldActive, oldDir, oldFallback })
	activeConsoles, consoleDir, consoleFallback = active, filepath.Join(dir, "dev"), fallback
	// No terminal in the test's dev directory takes the line, so it goes to the fallback; stdout (the journal) gets
	// it either way.
	r, w, err := os.Pipe()
	if err != nil {
		t.Fatal(err)
	}
	stdout := os.Stdout
	os.Stdout = w
	took := toConsoles("ONEMIND-DATA-ROLLBACK: none")
	os.Stdout = stdout
	_ = w.Close()
	buf := make([]byte, 256)
	n, _ := r.Read(buf)
	if !strings.Contains(string(buf[:n]), "ONEMIND-DATA-ROLLBACK: none") {
		t.Fatalf("stdout got %q", buf[:n])
	}
	if got, _ := os.ReadFile(fallback); took != 1 || string(got) != "ONEMIND-DATA-ROLLBACK: none\r\n" {
		t.Fatalf("fallback took=%d got %q", took, got)
	}
	// With the terminals there, they take it and the fallback gets nothing more.
	if err := os.MkdirAll(consoleDir, 0o700); err != nil {
		t.Fatal(err)
	}
	for _, n := range []string{"ttyS0", "tty0"} {
		if err := os.WriteFile(filepath.Join(consoleDir, n), nil, 0o600); err != nil {
			t.Fatal(err)
		}
	}
	os.Stdout, _ = os.Open(os.DevNull)
	took = toConsoles("ONEMIND-DATA-ROLLBACK: restored")
	os.Stdout = stdout
	serial, _ := os.ReadFile(filepath.Join(consoleDir, "ttyS0"))
	if fb, _ := os.ReadFile(fallback); took != 2 || string(serial) != "ONEMIND-DATA-ROLLBACK: restored\r\n" ||
		strings.Contains(string(fb), "restored") {
		t.Fatalf("terminals took=%d serial=%q fallback=%q", took, serial, fb)
	}
}
