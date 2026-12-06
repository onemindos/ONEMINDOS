// SPDX-License-Identifier: Apache-2.0

//go:build linux

package boxterm

import (
	"bytes"
	"strings"
	"testing"
	"time"
)

// The real pty: the program sees a terminal of the requested size, and a resize reaches it.
func TestLoginPTYSize(t *testing.T) {
	s, err := Login([]string{"/bin/sh", "-c", "stty size; read x; stty size"}, []string{"PATH=/usr/bin:/bin"})(100, 30)
	if err != nil {
		t.Skipf("no pty here: %v", err)
	}
	defer s.Close()
	var all bytes.Buffer
	read := func(want string) {
		t.Helper()
		deadline := time.Now().Add(5 * time.Second)
		buf := make([]byte, 256)
		for !strings.Contains(all.String(), want) {
			if time.Now().After(deadline) {
				t.Fatalf("no %q in %q", want, all.String())
			}
			n, err := s.Read(buf)
			all.Write(buf[:n])
			if err != nil {
				break
			}
		}
	}
	read("30 100")
	if err := s.Resize(132, 50); err != nil {
		t.Fatal(err)
	}
	if _, err := s.Write([]byte("\n")); err != nil {
		t.Fatal(err)
	}
	read("50 132")
	select {
	case <-s.Done():
	case <-time.After(5 * time.Second):
		t.Fatal("the program did not exit")
	}
}
