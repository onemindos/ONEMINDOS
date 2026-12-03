// SPDX-License-Identifier: Apache-2.0

package detect

import (
	"context"
	"encoding/json"
	"errors"
	"strings"
	"testing"
	"time"

	"github.com/onemindos/onemindos/internal/heartbeat"
)

func lookIn(present ...string) LookPather {
	return func(name string) (string, error) {
		for _, p := range present {
			if p == name {
				return "/usr/bin/" + name, nil
			}
		}
		return "", errors.New("not found")
	}
}

func TestAgentProbeFindsPathAndLoginShellOnly(t *testing.T) {
	p := &AgentProbe{
		LookPath: lookIn("claude"),
		Shell:    "/bin/sh",
		RunShell: func(_ context.Context, _ string, names []string) ([]byte, error) {
			if len(names) != len(heartbeat.AgentHarnesses) {
				t.Errorf("shell asked about %v", names)
			}
			// codex is under nvm, claude is also there; "pi" is an alias and not an absolute path.
			return []byte("/home/x/.nvm/bin/codex\n/home/x/.local/bin/claude\nalias pi\nhermes\n/opt/notes/ghost\n"), nil
		},
	}
	got := p.Found(context.Background())
	want := []heartbeat.AgentFound{{Harness: "claude", Via: "path"}, {Harness: "codex", Via: "login_shell"}}
	if len(got) != len(want) || got[0] != want[0] || got[1] != want[1] {
		t.Fatalf("got %v, want %v", got, want)
	}
	raw, _ := json.Marshal(got)
	if strings.Contains(string(raw), "/") || strings.Contains(string(raw), "home") {
		t.Fatalf("a path leaked into the heartbeat field: %s", raw)
	}
}

func TestAgentProbeCachesAndRescans(t *testing.T) {
	now := time.Date(2026, 12, 1, 0, 0, 0, 0, time.UTC)
	installed := []string{}
	sweeps, shells := 0, 0
	p := &AgentProbe{
		LookPath: func(n string) (string, error) {
			if n == "claude" {
				sweeps++
			}
			return lookIn(installed...)(n)
		},
		Shell:    "/bin/sh",
		RunShell: func(context.Context, string, []string) ([]byte, error) { shells++; return nil, nil },
		Now:      func() time.Time { return now },
	}
	ctx := context.Background()
	if got := p.Found(ctx); len(got) != 0 {
		t.Fatalf("nothing installed, got %v", got)
	}
	installed = []string{"opencode"}
	now = now.Add(SweepEvery - time.Second)
	if got := p.Found(ctx); len(got) != 0 || sweeps != 1 {
		t.Fatalf("sweep must be cached: got %v after %d sweeps", got, sweeps)
	}
	now = now.Add(2 * time.Second)
	if got := p.Found(ctx); len(got) != 1 || got[0].Harness != "opencode" || sweeps != 2 {
		t.Fatalf("a program added after startup must be found without a restart: %v", got)
	}
	if shells != 1 {
		t.Fatalf("the login shell must run once inside 30 minutes, ran %d", shells)
	}
	now = now.Add(ShellEvery)
	p.Found(ctx)
	if shells != 2 {
		t.Fatalf("the login shell must run again after %v, ran %d", ShellEvery, shells)
	}
}

func TestAgentProbeSurvivesShellFailureAndNil(t *testing.T) {
	p := &AgentProbe{LookPath: lookIn("gemini"), Shell: "/bin/sh",
		RunShell: func(context.Context, string, []string) ([]byte, error) { return nil, errors.New("rc file exploded") }}
	if got := p.Found(context.Background()); len(got) != 1 || got[0].Harness != "gemini" {
		t.Fatalf("got %v", got)
	}
	var none *AgentProbe
	if got := none.Found(context.Background()); got != nil {
		t.Fatalf("nil probe found %v", got)
	}
}

func TestAgentsFoundRidesTheHeartbeatOnlyWhenFound(t *testing.T) {
	c := NewFixture(t.TempDir(), "amd64")
	if raw, _ := json.Marshal(c.Collect(context.Background())); strings.Contains(string(raw), "agents_found") {
		t.Fatalf("no probe, yet agents_found is present: %s", raw)
	}
	c.Agents = &AgentProbe{LookPath: lookIn("hermes")}
	raw, _ := json.Marshal(c.Collect(context.Background()))
	if !strings.Contains(string(raw), `"agents_found":[{"harness":"hermes","via":"path"}]`) {
		t.Fatalf("agents_found missing: %s", raw)
	}
}

func TestLoginShellLookupRealShell(t *testing.T) {
	out, err := loginShellLookup(context.Background(), "/bin/sh", []string{"sh"})
	if err != nil {
		t.Skipf("no /bin/sh here: %v", err)
	}
	if !strings.HasSuffix(strings.TrimSpace(string(out)), "/sh") {
		t.Fatalf("command -v sh printed %q", out)
	}
}
