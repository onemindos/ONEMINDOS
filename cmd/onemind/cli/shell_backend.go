// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"bufio"
	"bytes"
	"context"
	"crypto/tls"
	"crypto/x509"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net"
	"net/http"
	"net/url"
	"os"
	"strings"
	"time"

	onemind "github.com/onemindos/onemindos/sdk/go"
)

// shellHeader is what the banner shows.
type shellHeader struct {
	Box, Hub, Who, Link string
	Needs               int
}

// legacyEvent is one line of the Legacy chat stream (POST /v1/legacy/turns, application/x-ndjson).
type legacyEvent struct {
	Type           string   `json:"type"` // sources, text, approval, done, error
	Text           string   `json:"text"`
	Sources        []string `json:"sources"`
	ActionID       string   `json:"action_id"`
	State          string   `json:"state"`
	ConversationID string   `json:"conversation_id"`
	Error          string   `json:"error"`
	Message        string   `json:"message"`
}

// shellBackend is everything the shell asks of the box; tests replace it.
type shellBackend interface {
	Header(ctx context.Context) (shellHeader, error)
	Needs(ctx context.Context) (int, error)
	// WatchNeeds calls poke on every action change until ctx ends (GET /v1/events).
	WatchNeeds(ctx context.Context, poke func()) error
	// Legacy streams one turn. Legacy may only propose writes: they arrive as approval events.
	Legacy(ctx context.Context, prompt, conversation string, emit func(legacyEvent)) error
	// Run executes one command of the tree and returns its output.
	Run(argv []string) (string, error)
}

// linkKind says how the hub is reached from its address alone (a heuristic, not a probe): a private,
// loopback or .local address is the LAN; anything else is reached over the mesh or the internet.
func linkKind(hub string) string {
	u, err := url.Parse(hub)
	if err != nil || u.Hostname() == "" {
		return "unknown"
	}
	h := u.Hostname()
	if h == "localhost" || strings.HasSuffix(h, ".local") {
		return "LAN"
	}
	if ip := net.ParseIP(h); ip != nil {
		if ip.IsLoopback() || ip.IsPrivate() || ip.IsLinkLocalUnicast() {
			return "LAN"
		}
		return "remote"
	}
	return "remote"
}

type liveShell struct{ a *App }

func (l liveShell) Header(ctx context.Context) (shellHeader, error) {
	c, t, err := l.a.client()
	if err != nil {
		return shellHeader{}, err
	}
	h := shellHeader{Hub: t.hub, Box: t.name, Who: t.principal, Link: linkKind(t.hub)}
	if inst, err := c.Instance.Get(ctx); err == nil && inst.Name != "" {
		h.Box = inst.Name
	} else if err != nil {
		return h, err
	}
	h.Needs, _ = l.Needs(ctx)
	return h, nil
}

func (l liveShell) Needs(ctx context.Context) (int, error) {
	c, _, err := l.a.client()
	if err != nil {
		return 0, err
	}
	acts, err := c.Actions.List(ctx)
	if err != nil {
		return 0, err
	}
	n := 0
	for _, x := range acts {
		if x.State == "awaiting_approval" {
			n++
		}
	}
	return n, nil
}

func (l liveShell) WatchNeeds(ctx context.Context, poke func()) error {
	c, _, err := l.a.client()
	if err != nil {
		return err
	}
	err = c.Events.Subscribe(ctx, onemind.SubscribeOptions{Types: []string{"action.*"}}, func(onemind.Event) error {
		poke()
		return nil
	})
	if errors.Is(err, onemind.ErrNotFound) { // an older hub has no stream: look every few seconds
		for {
			select {
			case <-ctx.Done():
				return nil
			case <-time.After(5 * time.Second):
				poke()
			}
		}
	}
	if errors.Is(err, context.Canceled) {
		return nil
	}
	return err
}

// Run builds a fresh command tree for the line (so flags never leak between lines), with the box
// selection of this shell and no terminal input: a command that needs a prompt says which flag to pass.
func (l liveShell) Run(argv []string) (string, error) {
	var buf bytes.Buffer
	env := l.a.Env
	env.Stdout, env.Stderr = &buf, &buf
	env.Stdin = strings.NewReader("")
	env.Interactive = func() bool { return false }
	root, _ := NewRoot(env)
	args := []string{"--no-color"}
	for _, f := range [][2]string{{"--context", l.a.G.Context}, {"--hub", l.a.G.Hub}, {"--config", l.a.G.ConfigFile}} {
		if f[1] != "" {
			args = append(args, f[0], f[1])
		}
	}
	root.SetArgs(append(args, argv...))
	err := root.Execute()
	var ue *usageError
	if errors.As(err, &ue) {
		return buf.String(), errors.New(ue.msg)
	}
	return buf.String(), err
}

// Legacy posts one turn and reads the NDJSON stream line by line. The request is a new
// conversation turn with an Idempotency-Key; allow_action_request lets Legacy PROPOSE a change,
// which the gateway files as an approval request: Legacy never changes anything itself.
func (l liveShell) Legacy(ctx context.Context, prompt, conversation string, emit func(legacyEvent)) error {
	t, err := l.a.resolve()
	if err != nil {
		return err
	}
	body := map[string]any{"prompt": prompt, "intent": "chat", "allow_action_request": true, "timezone": time.Local.String()}
	if conversation != "" {
		body["conversation_id"] = conversation
	}
	raw, _ := json.Marshal(body)
	req, err := http.NewRequestWithContext(ctx, http.MethodPost, strings.TrimRight(t.hub, "/")+"/v1/legacy/turns", bytes.NewReader(raw))
	if err != nil {
		return err
	}
	req.Header.Set("Content-Type", "application/json")
	req.Header.Set("Accept", "application/x-ndjson")
	req.Header.Set(onemind.ErrorsHeader, "2")
	req.Header.Set("Idempotency-Key", freshKey())
	req.Header.Set("User-Agent", "onemind-cli-shell")
	if t.token != "" {
		req.Header.Set("Authorization", "Bearer "+t.token)
	}
	hc := &http.Client{CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }}
	if ca := strings.TrimSpace(os.Getenv("ONEMIND_GATEWAY_CA")); ca != "" {
		pool := x509.NewCertPool()
		if !pool.AppendCertsFromPEM([]byte(ca)) {
			return errors.New("ONEMIND_GATEWAY_CA holds no certificate")
		}
		hc.Transport = &http.Transport{TLSClientConfig: &tls.Config{RootCAs: pool, MinVersion: tls.VersionTLS12}}
	}
	resp, err := hc.Do(req)
	if err != nil {
		return err
	}
	defer resp.Body.Close()
	if resp.StatusCode != http.StatusOK {
		b, _ := io.ReadAll(io.LimitReader(resp.Body, 4096))
		return fmt.Errorf("Legacy answered %d: %s", resp.StatusCode, sanitize(strings.TrimSpace(string(b))))
	}
	return readLegacyStream(resp.Body, emit)
}

// readLegacyStream parses NDJSON events; a line that is not JSON is skipped, not shown.
func readLegacyStream(r io.Reader, emit func(legacyEvent)) error {
	sc := bufio.NewScanner(r)
	sc.Buffer(make([]byte, 64*1024), 1<<20)
	for sc.Scan() {
		line := bytes.TrimSpace(sc.Bytes())
		if len(line) == 0 {
			continue
		}
		var ev legacyEvent
		if json.Unmarshal(line, &ev) == nil && ev.Type != "" {
			emit(ev)
		}
	}
	return sc.Err()
}
