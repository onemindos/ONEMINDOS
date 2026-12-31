// SPDX-License-Identifier: Apache-2.0

package main

import (
	"bufio"
	"context"
	"flag"
	"fmt"
	"io"
	"os"
	"os/signal"
	"syscall"

	"golang.org/x/term"

	"github.com/onemindos/onemindos/internal/kitrecovery"
)

// runRecoverOwner is `onemindd recover-owner`: the box's console menu for recovering owner access with the
// printed emergency kit (gateway permissions design 25c). onemind-recovery-console.service runs it on tty3 with
// --loop, so a screen and keyboard at the box can always reach it; root on the box can run it once by hand.
func runRecoverOwner(args []string) int {
	fs := flag.NewFlagSet("onemindd recover-owner", flag.ContinueOnError)
	gateway := fs.String("gateway", env("ONEMIND_RECOVERY_GATEWAY", kitrecovery.DefaultGateway), "the gateway on this box (loopback)")
	keyFile := fs.String("key-file", env("ONEMIND_CONSOLE_KEY_FILE", kitrecovery.DefaultKeyFile), "the console key the gateway made")
	loop := fs.Bool("loop", false, "offer the menu again after each session (the tty3 unit)")
	if err := fs.Parse(args); err != nil {
		return 2
	}
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()
	in := bufio.NewReader(&stoppable{ctx: ctx, in: os.Stdin})
	for {
		if *loop {
			fmt.Println("\nOneMind owner recovery. Lost every passkey? Have your printed emergency kit ready.")
			fmt.Print("Press Enter to start. ")
			if _, err := in.ReadString('\n'); err != nil {
				return 0
			}
		}
		c := &kitrecovery.Console{Gateway: *gateway, KeyFile: *keyFile, In: in, Out: os.Stdout}
		if term.IsTerminal(int(os.Stdin.Fd())) {
			c.ReadSecret = func() (string, error) { return readSecret(ctx, int(os.Stdin.Fd())) }
		}
		err := c.Run(ctx)
		if *loop && ctx.Err() != nil {
			return 0 // asked to stop: not a failure of the unit
		}
		if err != nil {
			fmt.Fprintln(os.Stderr, "onemindd recover-owner:", err)
		}
		if !*loop || ctx.Err() != nil {
			if err != nil {
				return 1
			}
			return 0
		}
	}
}

// stoppable reads from in and gives up when ctx ends. A blocking read of a terminal does not end when the program
// catches SIGTERM: Go restarts the read, so without this the menu ignored a stop until someone pressed Enter, and
// systemd ended it at its time limit (90 s at every shutdown). A read that was given up stays behind in its goroutine;
// the program ends right after, so nothing reads beside it.
type stoppable struct {
	ctx context.Context
	in  io.Reader
}

type readResult struct {
	b   []byte
	err error
}

func (s *stoppable) Read(p []byte) (int, error) {
	if err := s.ctx.Err(); err != nil {
		return 0, err
	}
	done := make(chan readResult, 1)
	b := make([]byte, len(p)) // its own buffer: a read that was given up must not write into the caller's
	go func() {
		n, err := s.in.Read(b)
		done <- readResult{b[:n], err}
	}()
	select {
	case r := <-done:
		return copy(p, r.b), r.err
	case <-s.ctx.Done():
		return 0, s.ctx.Err()
	}
}

// readSecret reads a password without echo. When ctx ends first it puts the terminal's echo back, which
// term.ReadPassword does only after its own read.
func readSecret(ctx context.Context, fd int) (string, error) {
	before, err := term.GetState(fd)
	if err != nil {
		return "", err
	}
	done := make(chan readResult, 1)
	go func() {
		b, err := term.ReadPassword(fd)
		done <- readResult{b, err}
	}()
	select {
	case r := <-done:
		return string(r.b), r.err
	case <-ctx.Done():
		_ = term.Restore(fd, before)
		return "", ctx.Err()
	}
}
