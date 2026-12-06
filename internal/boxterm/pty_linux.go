// SPDX-License-Identifier: Apache-2.0

//go:build linux

package boxterm

import (
	"fmt"
	"os"
	"os/exec"
	"sync"
	"syscall"

	"golang.org/x/sys/unix"
)

// Login returns the real Spawner: `argv` (for the box, /bin/login -f admin) on a fresh pty, as the
// session leader with the pty as its controlling terminal. No new dependency: /dev/ptmx and two ioctls,
// as internal/rescue does.
func Login(argv []string, env []string) Spawner {
	return func(cols, rows uint16) (Session, error) {
		m, err := os.OpenFile("/dev/ptmx", os.O_RDWR|unix.O_NOCTTY|unix.O_CLOEXEC, 0)
		if err != nil {
			return nil, fmt.Errorf("open /dev/ptmx: %w", err)
		}
		fail := func(e error) (Session, error) { _ = m.Close(); return nil, e }
		n, err := unix.IoctlGetInt(int(m.Fd()), unix.TIOCGPTN)
		if err != nil {
			return fail(err)
		}
		if err := unix.IoctlSetPointerInt(int(m.Fd()), unix.TIOCSPTLCK, 0); err != nil {
			return fail(err)
		}
		if err := unix.IoctlSetWinsize(int(m.Fd()), unix.TIOCSWINSZ, &unix.Winsize{Col: cols, Row: rows}); err != nil {
			return fail(err)
		}
		slave, err := os.OpenFile(fmt.Sprintf("/dev/pts/%d", n), os.O_RDWR|unix.O_NOCTTY, 0)
		if err != nil {
			return fail(err)
		}
		defer slave.Close()
		cmd := exec.Command(argv[0], argv[1:]...)
		cmd.Env = env
		cmd.Stdin, cmd.Stdout, cmd.Stderr = slave, slave, slave
		cmd.SysProcAttr = &syscall.SysProcAttr{Setsid: true, Setctty: true, Ctty: 0}
		if err := cmd.Start(); err != nil {
			return fail(err)
		}
		s := &ptySession{master: m, cmd: cmd, done: make(chan struct{})}
		go func() { _ = cmd.Wait(); close(s.done) }()
		return s, nil
	}
}

type ptySession struct {
	master *os.File
	cmd    *exec.Cmd
	done   chan struct{}
	once   sync.Once
}

func (s *ptySession) Read(b []byte) (int, error)  { return s.master.Read(b) }
func (s *ptySession) Write(b []byte) (int, error) { return s.master.Write(b) }
func (s *ptySession) Done() <-chan struct{}       { return s.done }

// Resize sets the window size; the kernel sends SIGWINCH to the shell's foreground job.
func (s *ptySession) Resize(cols, rows uint16) error {
	return unix.IoctlSetWinsize(int(s.master.Fd()), unix.TIOCSWINSZ, &unix.Winsize{Col: cols, Row: rows})
}

// Close hangs the session up: its process group gets SIGHUP (what a closed terminal sends), the pty
// closes, and anything still left in the group gets SIGKILL.
func (s *ptySession) Close() error {
	s.once.Do(func() {
		if p := s.cmd.Process; p != nil {
			_ = syscall.Kill(-p.Pid, syscall.SIGHUP)
		}
		_ = s.master.Close()
		if p := s.cmd.Process; p != nil {
			_ = syscall.Kill(-p.Pid, syscall.SIGKILL)
		}
	})
	return nil
}
