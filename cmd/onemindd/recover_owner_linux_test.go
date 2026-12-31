// SPDX-License-Identifier: Apache-2.0

//go:build linux

package main

import (
	"context"
	"errors"
	"fmt"
	"os"
	"testing"
	"time"

	"golang.org/x/sys/unix"
)

// A password prompt that is asked to stop ends at once and gives the terminal its echo back.
func TestReadSecretStopsAndRestoresTheEcho(t *testing.T) {
	m, err := os.OpenFile("/dev/ptmx", os.O_RDWR|unix.O_NOCTTY, 0)
	if err != nil {
		t.Skipf("no pty here: %v", err)
	}
	defer m.Close()
	n, err := unix.IoctlGetInt(int(m.Fd()), unix.TIOCGPTN)
	if err != nil {
		t.Fatal(err)
	}
	if err := unix.IoctlSetPointerInt(int(m.Fd()), unix.TIOCSPTLCK, 0); err != nil {
		t.Fatal(err)
	}
	tty, err := os.OpenFile(fmt.Sprintf("/dev/pts/%d", n), os.O_RDWR|unix.O_NOCTTY, 0)
	if err != nil {
		t.Fatal(err)
	}
	fd := int(tty.Fd()) // the abandoned read keeps this terminal until the test program ends, so it is not closed
	echo := func() bool {
		s, err := unix.IoctlGetTermios(fd, unix.TCGETS)
		if err != nil {
			t.Fatal(err)
		}
		return s.Lflag&unix.ECHO != 0
	}
	ctx, stop := context.WithCancel(context.Background())
	defer stop()
	got := make(chan error, 1)
	go func() { _, err := readSecret(ctx, fd); got <- err }()
	for i := 0; echo(); i++ {
		if i == 200 {
			t.Fatal("the prompt never turned the echo off")
		}
		time.Sleep(10 * time.Millisecond)
	}
	stop()
	select {
	case err := <-got:
		if !errors.Is(err, context.Canceled) {
			t.Fatalf("err = %v", err)
		}
	case <-time.After(5 * time.Second):
		t.Fatal("the password prompt did not stop")
	}
	if !echo() {
		t.Fatal("the terminal was left without echo")
	}
}
