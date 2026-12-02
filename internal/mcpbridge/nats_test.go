// SPDX-License-Identifier: Apache-2.0

package mcpbridge

import (
	"bytes"
	"context"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"github.com/nats-io/nats-server/v2/server"
	"github.com/nats-io/nats.go"
	"github.com/nats-io/nkeys"
)

func writeSeed(t *testing.T) (pub, file string) {
	t.Helper()
	kp, err := nkeys.CreateUser()
	if err != nil {
		t.Fatal(err)
	}
	pub, _ = kp.PublicKey()
	seed, _ := kp.Seed()
	file = filepath.Join(t.TempDir(), "k.nk")
	if err := os.WriteFile(file, seed, 0o600); err != nil {
		t.Fatal(err)
	}
	return pub, file
}

// natsFixture starts a real nats-server that accepts only two NKEYs: the agent (may publish on
// its own mcp subject only) and a gateway stand-in answering on onemind.request.agent.cc-mac.mcp.
func natsFixture(t *testing.T) (url, seedFile string, seen *[]string) {
	t.Helper()
	pub, seedFile := writeSeed(t)
	gwPub, gwFile := writeSeed(t)
	srv, err := server.NewServer(&server.Options{Port: -1, NoLog: true, NoSigs: true, Nkeys: []*server.NkeyUser{
		{Nkey: pub, Permissions: &server.Permissions{
			Publish:   &server.SubjectPermission{Allow: []string{"onemind.request.agent.cc-mac.mcp"}},
			Subscribe: &server.SubjectPermission{Allow: []string{"_INBOX_cc-mac.>"}},
		}},
		{Nkey: gwPub},
	}})
	if err != nil {
		t.Fatal(err)
	}
	go srv.Start()
	if !srv.ReadyForConnections(5 * time.Second) {
		t.Fatal("nats-server not ready")
	}
	t.Cleanup(srv.Shutdown)
	opt, err := nats.NkeyOptionFromSeed(gwFile)
	if err != nil {
		t.Fatal(err)
	}
	gw, err := nats.Connect(srv.ClientURL(), opt)
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(gw.Close)
	seen = new([]string)
	done := make(chan struct{}, 8)
	if _, err := gw.Subscribe("onemind.request.agent.cc-mac.mcp", func(m *nats.Msg) {
		*seen = append(*seen, string(m.Data))
		if strings.Contains(string(m.Data), `"id"`) {
			_ = m.Respond([]byte(`{"jsonrpc":"2.0","id":7,"result":{"via":"nats"}}`))
		}
		done <- struct{}{}
	}); err != nil {
		t.Fatal(err)
	}
	_ = gw.Flush()
	return srv.ClientURL(), seedFile, seen
}

func TestNATSTransportCarriesRequestsAndNotifications(t *testing.T) {
	url, seed, seen := natsFixture(t)
	b, err := NewNATS(Config{NATS: &NATSConfig{URL: url, SeedFile: seed, Agent: "cc-mac"}, Timeout: 2 * time.Second})
	if err != nil {
		t.Fatal(err)
	}
	defer b.Close()
	var in, out bytes.Buffer
	in.WriteString(`{"jsonrpc":"2.0","method":"notifications/initialized"}` + "\n")
	in.WriteString(`{"jsonrpc":"2.0","id":7,"method":"tools/list"}` + "\n")
	if err := b.Run(context.Background(), &in, &out); err != nil {
		t.Fatal(err)
	}
	if got := strings.TrimSpace(out.String()); got != `{"jsonrpc":"2.0","id":7,"result":{"via":"nats"}}` {
		t.Fatalf("stdout = %q", got)
	}
	if len(*seen) != 2 {
		t.Fatalf("gateway saw %d messages: %v", len(*seen), *seen)
	}
}

func TestNATSTransportRefusesBadConfigAndOtherSubjects(t *testing.T) {
	url, seed, _ := natsFixture(t)
	if _, err := NewNATS(Config{NATS: &NATSConfig{URL: url, SeedFile: seed, Agent: "Bad Token"}}); err == nil {
		t.Fatal("a bad agent token was accepted")
	}
	if _, err := NewNATS(Config{NATS: &NATSConfig{URL: url, SeedFile: filepath.Join(t.TempDir(), "none"), Agent: "cc-mac"}}); err == nil {
		t.Fatal("a missing seed was accepted")
	}
	// A stranger's key cannot connect at all.
	_, other := writeSeed(t)
	if _, err := NewNATS(Config{NATS: &NATSConfig{URL: url, SeedFile: other, Agent: "cc-mac"}}); err == nil {
		t.Fatal("an unknown NKEY connected")
	}
	// The agent's key may not publish on another agent's subject: an honest error, no answer.
	b, err := NewNATS(Config{NATS: &NATSConfig{URL: url, SeedFile: seed, Agent: "cc-mac"}, Timeout: 500 * time.Millisecond})
	if err != nil {
		t.Fatal(err)
	}
	defer b.Close()
	b.subject = "onemind.request.agent.other.mcp"
	ans := b.Send(context.Background(), []byte(`{"jsonrpc":"2.0","id":1,"method":"ping"}`))
	if len(ans) != 1 || !strings.Contains(string(ans[0]), "hub unreachable") {
		t.Fatalf("answer = %q", ans)
	}
}
