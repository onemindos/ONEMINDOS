// SPDX-License-Identifier: Apache-2.0

package detect

import (
	"context"
	"path/filepath"
	"strings"
	"sync"
	"time"

	"github.com/onemindos/onemindos/internal/heartbeat"
)

// MH-11: the machine probe. It finds AI agent programs that are installed on this machine but not
// yet on the hub's bus, so Legacy can offer "Connect". The pattern is the one Multica uses (patterns
// only, no code): a LookPath sweep on a short interval, plus a login-shell lookup cached for 30
// minutes, because nvm, pipx and ~/.local/bin are on a person's login PATH and not on a service's.
//
// The result goes into the heartbeat as agents_found: the harness name and how it was found, never a
// path (a path can carry a user name, and the heartbeat contract forbids those).

const (
	// SweepEvery is how long a LookPath result is reused. A program installed after startup is found
	// within this time, without a restart.
	SweepEvery = time.Minute
	// ShellEvery is how long a login-shell result is reused (a shell start is slow and runs user rc files).
	ShellEvery = 30 * time.Minute
)

// ShellLookup runs the user's login shell once and returns what it resolved for each name, as
// command paths (one per line, as `command -v` prints them).
type ShellLookup func(ctx context.Context, shell string, names []string) ([]byte, error)

// AgentProbe is safe for concurrent use.
type AgentProbe struct {
	LookPath LookPather
	Shell    string      // login shell to ask; empty skips the login-shell lookup
	RunShell ShellLookup // nil skips the login-shell lookup
	Now      func() time.Time

	mu       sync.Mutex
	sweptAt  time.Time
	swept    map[string]bool
	shellAt  time.Time
	shellHit map[string]bool
}

func (p *AgentProbe) now() time.Time {
	if p.Now != nil {
		return p.Now()
	}
	return time.Now()
}

// Found returns the harnesses present, sorted as heartbeat.AgentHarnesses lists them. A harness on
// PATH reads "path"; one only the login shell resolves reads "login_shell". Never nil-panics.
func (p *AgentProbe) Found(ctx context.Context) []heartbeat.AgentFound {
	if p == nil || p.LookPath == nil {
		return nil
	}
	p.mu.Lock()
	defer p.mu.Unlock()
	now := p.now()
	if p.swept == nil || now.Sub(p.sweptAt) >= SweepEvery || now.Before(p.sweptAt) {
		p.swept = map[string]bool{}
		for _, h := range heartbeat.AgentHarnesses {
			if _, err := p.LookPath(h); err == nil {
				p.swept[h] = true
			}
		}
		p.sweptAt = now
	}
	if p.Shell != "" && p.RunShell != nil && (p.shellHit == nil || now.Sub(p.shellAt) >= ShellEvery || now.Before(p.shellAt)) {
		p.shellHit = map[string]bool{}
		if out, err := p.RunShell(ctx, p.Shell, heartbeat.AgentHarnesses); err == nil {
			for _, line := range strings.Split(string(out), "\n") {
				line = strings.TrimSpace(line)
				if !filepath.IsAbs(line) {
					continue // an alias or a builtin name, not a program
				}
				base := filepath.Base(line)
				for _, h := range heartbeat.AgentHarnesses {
					if base == h {
						p.shellHit[h] = true
					}
				}
			}
		}
		p.shellAt = now
	}
	var out []heartbeat.AgentFound
	for _, h := range heartbeat.AgentHarnesses {
		switch {
		case p.swept[h]:
			out = append(out, heartbeat.AgentFound{Harness: h, Via: heartbeat.FoundViaPath})
		case p.shellHit[h]:
			out = append(out, heartbeat.AgentFound{Harness: h, Via: heartbeat.FoundViaLoginShell})
		}
	}
	return out
}

// personShell is the login shell the probe may ask: $SHELL for a person's own agent, none for root. A login shell is
// where a person's PATH lives; root on a box is no person, and its login shell (bash -l) reads root's start files and
// touched /dev/tty, which the onemindd AppArmor profile refuses: the alpha lab box logged that denial at every
// 30-minute lookup (alpha live review E3, CRITERIA-FIRSTBOOT.md section 40, F43). Programs on root's PATH are still
// found by the LookPath sweep.
func personShell(euid int, shell string) string {
	if euid == 0 {
		return ""
	}
	return shell
}

// loginShellLookup is the real ShellLookup: `<shell> -l -c 'command -v -- a; command -v -- b ...'`. The
// names are our own fixed list, never input, so nothing is injected into the script.
func loginShellLookup(ctx context.Context, shell string, names []string) ([]byte, error) {
	var b strings.Builder
	for _, n := range names {
		b.WriteString("command -v -- " + n + " 2>/dev/null; ")
	}
	return execRunner(ctx, shell, "-l", "-c", b.String())
}
