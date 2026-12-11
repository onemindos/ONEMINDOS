// SPDX-License-Identifier: Apache-2.0

// Package leaf generates and supervises this machine's local NATS leaf node
// (docs/architecture/NETWORKING.md §7, FABRIC §5): a nats-server bound to
// loopback, with its own JetStream domain for the outbox, connected to the
// hub's leaf port over the mesh with TLS that pins the box CA and with the
// node's own credentials. This replaces the v0 shortcut where nodes published
// straight to the hub's NATS with no auth or TLS (hardening item H-06).
//
// The nats-server process itself is run by systemd
// (onemind-nats-leaf.service, §18); this package owns its config file, asks
// systemd to reload it when the file changes, and reports leaf health from the
// server's loopback monitoring endpoint.
package leaf

import (
	"bytes"
	"errors"
	"fmt"
	"net"
	"net/url"
	"path/filepath"
	"regexp"
	"strconv"
	"strings"
	"time"
)

// Defaults (§3 ports table, §7 leaf.conf).
const (
	DefaultListen       = "127.0.0.1:4222"
	DefaultMonitor      = "127.0.0.1:8222"
	DefaultMaxFileStore = "256MB"
)

// Leaf budget defaults (#749), set from the measured run in
// research-output/evidence/lab/leaf-budget/results.md (test/perf/leaf-budget): the shipped leaf
// with the outbox on, one summary every 5 s. config_defaults_test.go pins every value; re-run the
// kit before changing one.
const (
	// MeasuredSummaryBytesPerDay is what one summary every 5 s added to the outbox per day
	// (stream bytes, 17,280 messages), the basis for the outbox and store caps below.
	MeasuredSummaryBytesPerDay int64 = 5_320_000

	// DefaultPingInterval and DefaultPingMax: the leaf pings the hub every minute and drops the
	// link after 3 missed answers, so a dead hub is noticed within about 3 minutes (nats-server's
	// own default is 2m x 2 = 4 minutes). The mesh keeps NAT mappings open itself, so the ping
	// only has to find a dead peer; it costs a few bytes a minute.
	DefaultPingInterval = "1m"
	DefaultPingMax      = 3

	// DefaultMaxPending caps what the server buffers for one slow client (nats-server default
	// 64MB, which is most of a small board's spare memory). Local clients are onemindd and a few
	// services publishing small summaries, so 8MB is ample.
	DefaultMaxPending = "8MB"
	// DefaultMaxPayload is the largest single message (the nats-server default, written out so a
	// later change is a visible decision).
	DefaultMaxPayload = "1MB"
	// DefaultMaxConnections bounds local clients on the loopback listener (plus the hub link).
	DefaultMaxConnections = 64

	// DefaultLeafGoMemLimit and DefaultLeafMemoryMax are the process memory caps for
	// onemind-nats-leaf.service: GOMEMLIMIT makes the Go runtime collect harder near the soft
	// limit, and systemd MemoryMax is the hard ceiling (about 4x and 8x the measured peak RSS).
	// The kit runs nats-server with GOMEMLIMIT set to the soft value.
	DefaultLeafGoMemLimit = "48MiB"
	DefaultLeafMemoryMax  = "96M"
)

// Config is everything the node's leaf.conf is rendered from. Paths are
// absolute. Secrets are never in Config: the node's nkey seed lives in its own
// 0600 file (NkeyFile, written by WriteNkeyFile) that leaf.conf includes.
type Config struct {
	// ServerName and Domain are node-<node_id> (§7).
	ServerName string
	Domain     string
	Listen     string // loopback only (H-24); default 127.0.0.1:4222
	Monitor    string // loopback only; default 127.0.0.1:8222, used by Health
	StoreDir   string
	// MaxFileStore caps the outbox on disk (W8-R2); default 256MB. The memory
	// store is always capped at 0 (max_memory_store: 0, see CheckConf).
	MaxFileStore string
	// HubURLs are the hub leaf listeners over the mesh, e.g.
	// tls://100.64.0.1:7422 (example address). Only tls:// is accepted.
	HubURLs []string
	// CAFile pins the box CA: the hub's leaf certificate must chain to it.
	CAFile string
	// CertFile and KeyFile are the node certificate (FABRIC §3) presented to
	// the hub, which requires it (leafnodes tls verify: true). Both or neither.
	CertFile string
	KeyFile  string
	// Exactly one of NkeyFile (the node's nkey seed as a config fragment, R8:
	// hub users are nkey users) or CredsFile (a JWT .creds file, for a later
	// operator-mode hub) authenticates the leaf.
	NkeyFile  string
	CredsFile string

	// Budget (#749): rendered only when set. WithBudget fills them with the defaults above;
	// zero values leave the nats-server defaults in place.
	PingInterval   string // e.g. 1m; 5s to 1h
	PingMax        int    // missed pings before the link is dropped; 0 = server default
	MaxPending     string // per-client outbound buffer, e.g. 8MB
	MaxPayload     string // largest message, at most 8MB
	MaxConnections int    // 0 = server default
}

// WithBudget returns a copy of c with every empty budget field set to its default (#749).
func (c *Config) WithBudget() Config {
	d := *c
	if d.PingInterval == "" {
		d.PingInterval = DefaultPingInterval
	}
	if d.PingMax == 0 {
		d.PingMax = DefaultPingMax
	}
	if d.MaxPending == "" {
		d.MaxPending = DefaultMaxPending
	}
	if d.MaxPayload == "" {
		d.MaxPayload = DefaultMaxPayload
	}
	if d.MaxConnections == 0 {
		d.MaxConnections = DefaultMaxConnections
	}
	return d
}

// parseSize reads a NATS size such as 256MB (units are powers of 1024, as nats-server reads them).
func parseSize(s string) (int64, error) {
	m := sizeRe.FindStringSubmatch(s)
	if m == nil {
		return 0, fmt.Errorf("size must look like 8MB, got %q", s)
	}
	n, _ := strconv.ParseInt(strings.TrimSuffix(s, m[1]), 10, 64)
	switch m[1] {
	case "KB", "K":
		n <<= 10
	case "MB", "M":
		n <<= 20
	case "GB", "G":
		n <<= 30
	}
	return n, nil
}

func (c *Config) validateBudget() error {
	if c.PingInterval != "" {
		d, err := time.ParseDuration(c.PingInterval)
		if err != nil || d < 5*time.Second || d > time.Hour || d.String() == "" || strings.ContainsAny(c.PingInterval, "\"\\\n ") {
			return fmt.Errorf("ping interval must be a duration from 5s to 1h, got %q", c.PingInterval)
		}
	}
	if c.PingMax < 0 || c.PingMax > 100 {
		return fmt.Errorf("ping max must be 0-100, got %d", c.PingMax)
	}
	if c.MaxConnections < 0 || c.MaxConnections > 65536 {
		return fmt.Errorf("max connections must be 0-65536, got %d", c.MaxConnections)
	}
	var pending int64
	if c.MaxPending != "" {
		n, err := parseSize(c.MaxPending)
		if err != nil || n <= 0 {
			return fmt.Errorf("max pending: size must look like 8MB, got %q", c.MaxPending)
		}
		pending = n
	}
	if c.MaxPayload != "" {
		n, err := parseSize(c.MaxPayload)
		if err != nil || n <= 0 || n > 8<<20 {
			return fmt.Errorf("max payload must be a size up to 8MB, got %q", c.MaxPayload)
		}
		if pending > 0 && n > pending {
			return fmt.Errorf("max payload %s is above max pending %s", c.MaxPayload, c.MaxPending)
		}
	}
	return nil
}

var nameRe = regexp.MustCompile(`^[A-Za-z0-9_-]{1,64}$`)

// sizeRe matches NATS size values such as 256MB or 1GB.
var sizeRe = regexp.MustCompile(`^[0-9]{1,6}(B|KB|MB|GB|K|M|G)$`)

func (c *Config) withDefaults() Config {
	d := *c
	if d.Listen == "" {
		d.Listen = DefaultListen
	}
	if d.Monitor == "" {
		d.Monitor = DefaultMonitor
	}
	if d.MaxFileStore == "" {
		d.MaxFileStore = DefaultMaxFileStore
	}
	if d.Domain == "" {
		d.Domain = d.ServerName
	}
	return d
}

func loopback(field, hp string) error {
	h, p, err := net.SplitHostPort(hp)
	if err != nil {
		return fmt.Errorf("%s: %w", field, err)
	}
	ip := net.ParseIP(h)
	if ip == nil || !ip.IsLoopback() {
		return fmt.Errorf("%s must be a loopback address (H-24), got %q", field, hp)
	}
	if n, err := strconv.Atoi(p); err != nil || n < 0 || n > 65535 {
		return fmt.Errorf("%s: bad port %q", field, p)
	}
	return nil
}

// safePath refuses anything that is not a plain absolute path, so a value can
// never break out of its quoted string in the rendered config.
func safePath(field, p string, required bool) error {
	if p == "" {
		if required {
			return fmt.Errorf("%s is required", field)
		}
		return nil
	}
	if !filepath.IsAbs(p) || filepath.Clean(p) != p {
		return fmt.Errorf("%s must be a clean absolute path, got %q", field, p)
	}
	if strings.ContainsAny(p, "\"\\'$\n\r\t{}[]#;") {
		return fmt.Errorf("%s contains a character not allowed in a config path: %q", field, p)
	}
	return nil
}

// Validate checks c (with defaults applied).
func (c *Config) Validate() error {
	d := c.withDefaults()
	if !nameRe.MatchString(d.ServerName) {
		return fmt.Errorf("server name must be 1-64 of A-Z a-z 0-9 _ -, got %q", d.ServerName)
	}
	if !nameRe.MatchString(d.Domain) || d.Domain == "hub" {
		return fmt.Errorf("JetStream domain must be a node name other than the hub's, got %q", d.Domain)
	}
	if err := loopback("listen", d.Listen); err != nil {
		return err
	}
	if err := loopback("monitor", d.Monitor); err != nil {
		return err
	}
	if !sizeRe.MatchString(d.MaxFileStore) {
		return fmt.Errorf("max file store must look like 256MB, got %q", d.MaxFileStore)
	}
	if err := d.validateBudget(); err != nil {
		return err
	}
	if len(d.HubURLs) == 0 {
		return errors.New("at least one hub leaf URL is required")
	}
	for _, s := range d.HubURLs {
		u, err := url.Parse(s)
		if err != nil || u.Scheme != "tls" || u.Host == "" || u.Port() == "" {
			return fmt.Errorf("hub URL must be tls://host:port (no plaintext leaf, H-06), got %q", s)
		}
		if u.User != nil || (u.Path != "" && u.Path != "/") || u.RawQuery != "" {
			return fmt.Errorf("hub URL must not carry credentials, a path or a query, got %q", s)
		}
		if strings.ContainsAny(s, "\"\\'$\n\r\t ") {
			return fmt.Errorf("hub URL contains a forbidden character: %q", s)
		}
	}
	for _, f := range []struct {
		name, v string
		req     bool
	}{{"store dir", d.StoreDir, true}, {"CA file", d.CAFile, true}, {"cert file", d.CertFile, false},
		{"key file", d.KeyFile, false}, {"nkey file", d.NkeyFile, false}, {"creds file", d.CredsFile, false}} {
		if err := safePath(f.name, f.v, f.req); err != nil {
			return err
		}
	}
	if (d.CertFile == "") != (d.KeyFile == "") {
		return errors.New("cert file and key file go together")
	}
	if (d.NkeyFile == "") == (d.CredsFile == "") {
		return errors.New("exactly one of nkey file or creds file is required (per-node leaf credentials, H-06)")
	}
	return nil
}

// Render returns leaf.conf for a file at confPath. The nkey file is included
// by a path relative to confPath's directory, because nats-server resolves
// include paths that way; it must therefore sit in or below that directory.
func (c *Config) Render(confPath string) ([]byte, error) {
	if err := c.Validate(); err != nil {
		return nil, err
	}
	d := c.withDefaults()
	var b bytes.Buffer
	b.WriteString("# Generated by onemindd (internal/leaf). Do not edit: changes are overwritten.\n")
	fmt.Fprintf(&b, "server_name: %q\n", d.ServerName)
	fmt.Fprintf(&b, "listen: %q\n", d.Listen)
	fmt.Fprintf(&b, "http: %q\n", d.Monitor)
	if d.PingInterval != "" {
		fmt.Fprintf(&b, "ping_interval: %q\n", d.PingInterval)
	}
	if d.PingMax > 0 {
		fmt.Fprintf(&b, "ping_max: %d\n", d.PingMax)
	}
	if d.MaxPending != "" {
		fmt.Fprintf(&b, "max_pending: %s\n", d.MaxPending)
	}
	if d.MaxPayload != "" {
		fmt.Fprintf(&b, "max_payload: %s\n", d.MaxPayload)
	}
	if d.MaxConnections > 0 {
		fmt.Fprintf(&b, "max_connections: %d\n", d.MaxConnections)
	}
	fmt.Fprintf(&b, "jetstream {\n  store_dir: %q\n  domain: %q\n  max_file_store: %s\n  max_memory_store: 0\n}\n", d.StoreDir, d.Domain, d.MaxFileStore)
	b.WriteString("leafnodes {\n  remotes: [\n    {\n")
	quoted := make([]string, len(d.HubURLs))
	for i, u := range d.HubURLs {
		quoted[i] = strconv.Quote(u)
	}
	fmt.Fprintf(&b, "      urls: [%s]\n", strings.Join(quoted, ", "))
	if d.NkeyFile != "" {
		rel, err := filepath.Rel(filepath.Dir(confPath), d.NkeyFile)
		if err != nil || rel == ".." || strings.HasPrefix(rel, "../") {
			return nil, fmt.Errorf("nkey file %q must be in the directory of %q (nats-server include rule)", d.NkeyFile, confPath)
		}
		fmt.Fprintf(&b, "      include %q\n", rel)
	} else {
		fmt.Fprintf(&b, "      credentials: %q\n", d.CredsFile)
	}
	b.WriteString("      tls {\n")
	fmt.Fprintf(&b, "        ca_file: %q\n", d.CAFile)
	if d.CertFile != "" {
		fmt.Fprintf(&b, "        cert_file: %q\n        key_file: %q\n", d.CertFile, d.KeyFile)
	}
	b.WriteString("        timeout: 5\n      }\n    }\n  ]\n}\n")
	if err := CheckConf(b.Bytes()); err != nil {
		return nil, err
	}
	return b.Bytes(), nil
}

// jsBlockRe finds a `jetstream { ... }` block (newline- or comma-separated
// items, as nats-server accepts both).
var jsBlockRe = regexp.MustCompile(`(?m)^\s*jetstream\s*[:=]?\s*\{([^}]*)\}`)

// fileStoreRe is a JetStream size above zero: bytes, or a number with a unit.
var fileStoreRe = regexp.MustCompile(`(?i)^0*[1-9][0-9]{0,12}(B|KB|MB|GB|TB|K|M|G|T)?$`)

// jsItemRe is one `key: value` (or `key = value`, or `key value`) item.
var jsItemRe = regexp.MustCompile(`^([A-Za-z_]+)\s*[:=]?\s*"?([^"]*?)"?$`)

// CheckConf refuses a leaf.conf whose JetStream is not capped: it must have
// exactly one jetstream block with a max_file_store size and
// max_memory_store: 0. Without the memory cap nats-server lets memory streams
// take up to 75% of the machine's RAM, and a restart loses whatever they held
// (NATS sizing docs; #601). Render runs it on every config it produces; tests
// run it on hand-written lab configs.
func CheckConf(conf []byte) error {
	blocks := jsBlockRe.FindAllSubmatch(conf, -1)
	if len(blocks) != 1 {
		return fmt.Errorf("leaf.conf must have exactly one jetstream { } block with max_file_store and max_memory_store: 0, found %d", len(blocks))
	}
	items := map[string]string{}
	for _, line := range strings.FieldsFunc(string(blocks[0][1]), func(r rune) bool { return r == '\n' || r == ',' }) {
		line = strings.TrimSpace(line)
		if line == "" || strings.HasPrefix(line, "#") || strings.HasPrefix(line, "//") {
			continue
		}
		if m := jsItemRe.FindStringSubmatch(line); m != nil {
			items[strings.ToLower(m[1])] = strings.TrimSpace(m[2])
		}
	}
	for _, alias := range []string{"max_mem_store", "max_mem", "max_file"} {
		if _, ok := items[alias]; ok {
			return fmt.Errorf("leaf.conf jetstream uses %s: write max_memory_store and max_file_store, so one value cannot hide another", alias)
		}
	}
	switch v, ok := items["max_memory_store"]; {
	case !ok:
		return errors.New("leaf.conf jetstream block has no max_memory_store: it must be 0 (file store only)")
	case v != "0" && !strings.EqualFold(v, "0B"):
		return fmt.Errorf("leaf.conf jetstream max_memory_store must be 0 (file store only), got %q", v)
	}
	v, ok := items["max_file_store"]
	if !ok {
		return errors.New("leaf.conf jetstream block has no max_file_store: the outbox must be capped on disk")
	}
	if !fileStoreRe.MatchString(v) {
		return fmt.Errorf("leaf.conf jetstream max_file_store must be a size above 0 such as 256MB, got %q", v)
	}
	return nil
}
