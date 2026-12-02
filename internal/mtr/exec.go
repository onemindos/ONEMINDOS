// SPDX-License-Identifier: Apache-2.0

package mtr

import (
	"bytes"
	"context"
	"os/exec"
)

// SystemdRunner runs the command through `systemd-run` with SandboxArgs. Runner is what tests replace.
type SystemdRunner struct{}

// Run implements Runner.
func (SystemdRunner) Run(ctx context.Context, name string, args ...string) ([]byte, []byte, error) {
	cmd := exec.CommandContext(ctx, "systemd-run", SandboxArgs(name, args...)...)
	var out, errOut bytes.Buffer
	cmd.Stdout, cmd.Stderr = &limit{w: &out}, &limit{w: &errOut}
	err := cmd.Run()
	return out.Bytes(), errOut.Bytes(), err
}

// limit stops buffering after maxOutput bytes so a runaway probe cannot fill memory.
type limit struct {
	w *bytes.Buffer
}

func (l *limit) Write(p []byte) (int, error) {
	if room := maxOutput - l.w.Len(); room > 0 {
		if len(p) > room {
			l.w.Write(p[:room])
		} else {
			l.w.Write(p)
		}
	}
	return len(p), nil
}
