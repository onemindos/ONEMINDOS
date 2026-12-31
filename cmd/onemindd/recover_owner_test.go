// SPDX-License-Identifier: Apache-2.0

package main

import (
	"bufio"
	"io"
	"net/http"
	"net/http/httptest"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"syscall"
	"testing"
	"time"
)

const recoverOwnerChild = "ONEMIND_TEST_RECOVER_OWNER"

// Not a test of its own: the program the tests below start, so that a real signal reaches a real process.
func TestRecoverOwnerChild(t *testing.T) {
	if os.Getenv(recoverOwnerChild) == "" {
		t.Skip("only as a child of the tests below")
	}
	os.Exit(runRecoverOwner(strings.Fields(os.Getenv(recoverOwnerChild))))
}

type menu struct {
	cmd *exec.Cmd
	in  io.WriteCloser
	out *bufio.Reader
}

func startMenu(t *testing.T, args string) *menu {
	t.Helper()
	cmd := exec.Command(os.Args[0], "-test.run=^TestRecoverOwnerChild$")
	cmd.Env = append(os.Environ(), recoverOwnerChild+"="+args)
	cmd.Stderr = os.Stderr
	in, err := cmd.StdinPipe()
	if err != nil {
		t.Fatal(err)
	}
	out, err := cmd.StdoutPipe()
	if err != nil {
		t.Fatal(err)
	}
	if err := cmd.Start(); err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { _ = cmd.Process.Kill() })
	return &menu{cmd, in, bufio.NewReader(out)}
}

func (m *menu) waitFor(t *testing.T, want string) {
	t.Helper()
	got := make(chan string, 1)
	go func() {
		var all []byte
		for !strings.Contains(string(all), want) {
			b, err := m.out.ReadByte()
			if err != nil {
				break
			}
			all = append(all, b)
		}
		got <- string(all)
	}()
	select {
	case all := <-got:
		if !strings.Contains(all, want) {
			t.Fatalf("the menu ended without %q: %q", want, all)
		}
	case <-time.After(10 * time.Second):
		t.Fatalf("the menu never showed %q", want)
	}
}

// stops sends the unit's stop signal while nobody types: the menu must end by itself, as a success.
func (m *menu) stops(t *testing.T) {
	t.Helper()
	time.Sleep(100 * time.Millisecond) // the prompt is out; let it reach its read
	if err := m.cmd.Process.Signal(syscall.SIGTERM); err != nil {
		t.Fatal(err)
	}
	done := make(chan error, 1)
	go func() { done <- m.cmd.Wait() }()
	select {
	case err := <-done:
		if err != nil {
			t.Fatalf("the menu did not end cleanly: %v", err)
		}
	case <-time.After(5 * time.Second):
		t.Fatal("the menu ignored SIGTERM while it waited for a key")
	}
}

// The tty3 unit is asked to stop at every shutdown and restart, nearly always while it waits for Enter.
func TestRecoverOwnerStopsWhileItWaitsForEnter(t *testing.T) {
	m := startMenu(t, "--loop")
	m.waitFor(t, "Press Enter to start.")
	m.stops(t)
}

func TestRecoverOwnerStopsInTheMiddleOfASession(t *testing.T) {
	gw := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		_, _ = io.WriteString(w, `{"session":"s","owners":[{"user_id":"u","username":"owner","display_name":"Owner"}]}`)
	}))
	defer gw.Close()
	key := filepath.Join(t.TempDir(), "key")
	if err := os.WriteFile(key, []byte("k"), 0o600); err != nil {
		t.Fatal(err)
	}
	args := "--loop --gateway " + gw.URL + " --key-file " + key

	m := startMenu(t, args)
	m.waitFor(t, "Press Enter to start.")
	_, _ = io.WriteString(m.in, "\n")
	m.waitFor(t, "13 groups")
	m.stops(t)

	// Typing still works, line by line, up to the menu; and the menu stops too.
	m = startMenu(t, args)
	m.waitFor(t, "Press Enter to start.")
	_, _ = io.WriteString(m.in, "\n")
	m.waitFor(t, "13 groups")
	_, _ = io.WriteString(m.in, strings.Repeat("ABCD ", 13)+"\n")
	m.waitFor(t, "Check group")
	_, _ = io.WriteString(m.in, "ABCD\n")
	m.waitFor(t, "5) Done")
	m.stops(t)
}
