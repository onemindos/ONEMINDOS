// SPDX-License-Identifier: Apache-2.0

package leaf

import (
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"github.com/nats-io/nats-server/v2/server"
)

// The leaf budget defaults (#749) come from the measured run in
// research-output/evidence/lab/leaf-budget/results.md. Changing one is a decision: re-run the kit
// in test/perf/leaf-budget, update results.md, then change the number here.

func TestLeafBudgetDefaultsArePinned(t *testing.T) {
	pins := []struct {
		name      string
		got, want any
	}{
		{"DefaultMaxFileStore", DefaultMaxFileStore, "256MB"},
		{"DefaultPingInterval", DefaultPingInterval, "1m"},
		{"DefaultPingMax", DefaultPingMax, 3},
		{"DefaultMaxPending", DefaultMaxPending, "8MB"},
		{"DefaultMaxPayload", DefaultMaxPayload, "1MB"},
		{"DefaultMaxConnections", DefaultMaxConnections, 64},
		{"DefaultLeafGoMemLimit", DefaultLeafGoMemLimit, "48MiB"},
		{"DefaultLeafMemoryMax", DefaultLeafMemoryMax, "96M"},
		{"MeasuredSummaryBytesPerDay", MeasuredSummaryBytesPerDay, int64(5_320_000)},
	}
	for _, p := range pins {
		if p.got != p.want {
			t.Errorf("%s = %v, want %v (re-run test/perf/leaf-budget before changing it)", p.name, p.got, p.want)
		}
	}
}

// TestOutboxHoldsAWeekOfSummaries: the outbox keeps undelivered messages for DefaultOutboxMaxAge
// (a week). At the measured rate a week offline must fit in the outbox with room for bursts, and
// the outbox must fit inside the JetStream file store cap.
func TestOutboxHoldsAWeekOfSummaries(t *testing.T) {
	days := int64(DefaultOutboxMaxAge / (24 * time.Hour))
	week := MeasuredSummaryBytesPerDay * days
	if int64(DefaultOutboxMaxBytes) < 3*week {
		t.Fatalf("outbox %d B holds less than 3x a week of summaries (%d B)", DefaultOutboxMaxBytes, week)
	}
	if fs := sizeBytes(t, DefaultMaxFileStore); int64(DefaultOutboxMaxBytes) > fs {
		t.Fatalf("outbox %d B is larger than max_file_store %d B", DefaultOutboxMaxBytes, fs)
	}
	if ps := sizeBytes(t, DefaultMaxPayload); ps > sizeBytes(t, DefaultMaxPending) {
		t.Fatalf("max_payload %d B is above max_pending: one message could stall a client", ps)
	}
}

func sizeBytes(t *testing.T, s string) int64 {
	t.Helper()
	n, err := parseSize(s)
	if err != nil {
		t.Fatal(err)
	}
	return n
}

func TestWithBudgetFillsOnlyEmptyFields(t *testing.T) {
	c := validConfig().WithBudget()
	if c.PingInterval != DefaultPingInterval || c.PingMax != DefaultPingMax || c.MaxPending != DefaultMaxPending ||
		c.MaxPayload != DefaultMaxPayload || c.MaxConnections != DefaultMaxConnections {
		t.Fatalf("WithBudget left a default unset: %+v", c)
	}
	own := validConfig()
	own.PingInterval, own.PingMax, own.MaxPending = "30s", 5, "4MB"
	got := own.WithBudget()
	if got.PingInterval != "30s" || got.PingMax != 5 || got.MaxPending != "4MB" {
		t.Fatalf("WithBudget overwrote explicit values: %+v", got)
	}
}

// TestBudgetedLeafConfParsesWithTheCaps renders a budgeted leaf.conf and loads it with the
// nats-server config parser the shipped binary uses, so a typo in a key or a value is caught here.
func TestBudgetedLeafConfParsesWithTheCaps(t *testing.T) {
	dir := t.TempDir()
	p := newPKI(t, dir, "box")
	cert, key := p.issue(t, "node-budget", false)
	seed, _ := userKey(t)
	nkey := filepath.Join(dir, "node.nkey.conf")
	if _, err := WriteNkeyFile(nkey, seed); err != nil {
		t.Fatal(err)
	}
	c := Config{ServerName: "node-budget", StoreDir: filepath.Join(dir, "js"), HubURLs: []string{"tls://127.0.0.1:7422"},
		CAFile: p.caFile, CertFile: cert, KeyFile: key, NkeyFile: nkey}
	c = c.WithBudget()
	conf := filepath.Join(dir, "leaf.conf")
	body, err := c.Render(conf)
	if err != nil {
		t.Fatal(err)
	}
	for _, line := range []string{`ping_interval: "1m"`, "ping_max: 3", "max_pending: 8MB", "max_payload: 1MB", "max_connections: 64"} {
		if !strings.Contains(string(body), line+"\n") {
			t.Errorf("rendered leaf.conf lacks %q:\n%s", line, body)
		}
	}
	if err := os.WriteFile(conf, body, 0o600); err != nil {
		t.Fatal(err)
	}
	opts, err := server.ProcessConfigFile(conf)
	if err != nil {
		t.Fatalf("nats-server refused the budgeted leaf.conf: %v\n%s", err, body)
	}
	if opts.PingInterval != time.Minute || opts.MaxPingsOut != 3 {
		t.Errorf("ping: got %v x %d, want 1m x 3", opts.PingInterval, opts.MaxPingsOut)
	}
	if opts.MaxPending != 8<<20 || opts.MaxPayload != 1<<20 || opts.MaxConn != 64 {
		t.Errorf("caps: pending %d payload %d conns %d", opts.MaxPending, opts.MaxPayload, opts.MaxConn)
	}
	if opts.JetStreamMaxMemory != 0 || opts.JetStreamMaxStore != 256<<20 {
		t.Errorf("jetstream caps: memory %d store %d", opts.JetStreamMaxMemory, opts.JetStreamMaxStore)
	}
}

// TestUnbudgetedRenderIsUnchanged: until every caller asks for WithBudget, a Config without the
// budget fields renders exactly as before (the golden in leaf_test.go stays valid).
func TestUnbudgetedRenderIsUnchanged(t *testing.T) {
	got, err := validConfig().Render("/etc/onemind/nats/leaf.conf")
	if err != nil {
		t.Fatal(err)
	}
	for _, k := range []string{"ping_interval", "ping_max", "max_pending", "max_payload", "max_connections"} {
		if strings.Contains(string(got), k) {
			t.Errorf("an unbudgeted config rendered %s", k)
		}
	}
}

func TestValidateRejectsBadBudget(t *testing.T) {
	cases := map[string]func(c *Config){
		"ping not a duration": func(c *Config) { c.PingInterval = "often" },
		"ping too short":      func(c *Config) { c.PingInterval = "1s" },
		"ping too long":       func(c *Config) { c.PingInterval = "2h" },
		"ping injection":      func(c *Config) { c.PingInterval = "1m\"\nlisten: \"0.0.0.0:4222" },
		"ping max negative":   func(c *Config) { c.PingMax = -1 },
		"ping max huge":       func(c *Config) { c.PingMax = 1000 },
		"pending bad size":    func(c *Config) { c.MaxPending = "lots" },
		"payload above 8MB":   func(c *Config) { c.MaxPayload = "64MB" },
		"payload over pend":   func(c *Config) { c.MaxPayload, c.MaxPending = "4MB", "2MB" },
		"conns negative":      func(c *Config) { c.MaxConnections = -5 },
	}
	for name, mut := range cases {
		c := validConfig().WithBudget()
		mut(&c)
		if err := c.Validate(); err == nil {
			t.Errorf("%s: accepted", name)
		}
	}
	c := validConfig().WithBudget()
	if err := c.Validate(); err != nil {
		t.Fatalf("budgeted config refused: %v", err)
	}
}
