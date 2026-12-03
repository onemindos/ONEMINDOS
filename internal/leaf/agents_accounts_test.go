// SPDX-License-Identifier: Apache-2.0

package leaf

import (
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"testing"
	"time"

	"github.com/nats-io/nats-server/v2/server"
	"github.com/nats-io/nats.go"
	"github.com/nats-io/nats.go/micro"
)

// The hub's AGENTS account (#627, core/onemind_core/natsconf.py) proven
// against a real in-process nats-server: testdata/hub-accounts-agents.golden.conf
// is what the gateway renders for agents agent:aaa and agent:bbb
// (core/tests/test_agents_nats.py checks it byte for byte, and checks that
// dropping agent bbb removes exactly bbb's line). The two public keys in it
// are swapped for keys made here, whose seeds the two agents sign in with.

type agentsHub struct {
	srv      *server.Server
	url      string
	accounts string
}

func startAgentsHub(t *testing.T, pubA, pubB string) *agentsHub {
	t.Helper()
	return startAgentsHubFrom(t, "hub-accounts-agents.golden.conf", goldenPubA, pubA, goldenPubB, pubB)
}

// startAgentsHubFrom loads a golden accounts file, swapping each golden
// public key for one made by the test (pairs of old, new).
func startAgentsHubFrom(t *testing.T, name string, swaps ...string) *agentsHub {
	t.Helper()
	dir := t.TempDir()
	golden, err := os.ReadFile(filepath.Join("testdata", name))
	if err != nil {
		t.Fatal(err)
	}
	h := &agentsHub{accounts: filepath.Join(dir, "accounts.conf")}
	acc := strings.NewReplacer(swaps...).Replace(string(golden))
	if err := os.WriteFile(h.accounts, []byte(acc), 0o600); err != nil {
		t.Fatal(err)
	}
	port := freePort(t)
	h.url = fmt.Sprintf("nats://127.0.0.1:%d", port)
	conf := filepath.Join(dir, "hub.conf")
	body := fmt.Sprintf("server_name: hub\nlisten: \"127.0.0.1:%d\"\ninclude \"accounts.conf\"\n", port)
	if err := os.WriteFile(conf, []byte(body), 0o600); err != nil {
		t.Fatal(err)
	}
	h.srv = startServer(t, conf)
	return h
}

// agentConn signs in as one agent and records every permission error the
// server sends it (a refused publish or subscribe arrives asynchronously).
type agentConn struct {
	*nats.Conn
	mu     sync.Mutex
	denied []string
}

func (a *agentConn) refused(what string) bool {
	a.mu.Lock()
	defer a.mu.Unlock()
	for _, d := range a.denied {
		if strings.Contains(d, what) {
			return true
		}
	}
	return false
}

func connectAgent(t *testing.T, url, token string, seed []byte, pub string) (*agentConn, error) {
	t.Helper()
	a := &agentConn{}
	nc, err := nats.Connect(url, nats.Nkey(pub, signerFor(t, seed)), nats.CustomInboxPrefix("_INBOX_"+token),
		nats.ErrorHandler(func(_ *nats.Conn, _ *nats.Subscription, err error) {
			a.mu.Lock()
			a.denied = append(a.denied, err.Error())
			a.mu.Unlock()
		}))
	if err != nil {
		return nil, err
	}
	a.Conn = nc
	t.Cleanup(nc.Close)
	return a, nil
}

func waitRefused(t *testing.T, a *agentConn, what string) {
	t.Helper()
	deadline := time.Now().Add(3 * time.Second)
	for !a.refused(what) {
		if time.Now().After(deadline) {
			t.Fatalf("the server never refused %q; errors seen: %v", what, a.denied)
		}
		time.Sleep(20 * time.Millisecond)
	}
}

func TestAgentServesPromptAndHeartbeatAndStaysInItsLane(t *testing.T) {
	seedA, pubA := userKey(t)
	seedB, pubB := userKey(t)
	hub := startAgentsHub(t, pubA, pubB)

	// The gateway: a loopback client with no credentials lands in ONEMIND as hub-local.
	gw, err := nats.Connect(hub.url)
	if err != nil {
		t.Fatal(err)
	}
	defer gw.Close()
	core, err := gw.SubscribeSync("onemind.>")
	if err != nil {
		t.Fatal(err)
	}
	if _, err := gw.Subscribe("onemind.request.agent.>", func(m *nats.Msg) {
		_ = m.Respond([]byte("card for " + m.Subject))
	}); err != nil {
		t.Fatal(err)
	}
	hb, err := gw.SubscribeSync("agents.hb.>")
	if err != nil {
		t.Fatal(err)
	}
	gw.Flush()

	a, err := connectAgent(t, hub.url, "aaa", seedA, pubA)
	if err != nil {
		t.Fatal(err)
	}
	b, err := connectAgent(t, hub.url, "bbb", seedB, pubB)
	if err != nil {
		t.Fatal(err)
	}

	// A serves its prompt subject; the gateway asks and gets the answer.
	if _, err := a.Subscribe("agents.prompt.aaa.*.*", func(m *nats.Msg) {
		_ = m.Respond([]byte("answer: " + string(m.Data)))
	}); err != nil {
		t.Fatal(err)
	}
	if err := a.Flush(); err != nil {
		t.Fatal(err)
	}
	reply, err := gw.Request("agents.prompt.aaa.owner.main", []byte("hello"), 3*time.Second)
	if err != nil || string(reply.Data) != "answer: hello" {
		t.Fatalf("prompt to agent aaa: %v %v", reply, err)
	}

	// A's heartbeat reaches the gateway.
	if err := a.Publish("agents.hb.aaa.owner.main", []byte("alive")); err != nil {
		t.Fatal(err)
	}
	m, err := hb.NextMsg(3 * time.Second)
	if err != nil || m.Subject != "agents.hb.aaa.owner.main" {
		t.Fatalf("heartbeat: %v %v", m, err)
	}

	// A asks for something under its own id; the subject names the sender.
	r, err := a.Request("onemind.request.agent.aaa.app_install", []byte("{}"), 3*time.Second)
	if err != nil || string(r.Data) != "card for onemind.request.agent.aaa.app_install" {
		t.Fatalf("request from agent aaa: %v %v", r, err)
	}
	if m, err := core.NextMsg(time.Second); err != nil || m.Subject != "onemind.request.agent.aaa.app_install" {
		t.Fatalf("the gateway should see exactly A's request: %v %v", m, err)
	}

	// No core subject, no other agent's request id, no other agent's heartbeat.
	for _, subj := range []string{"onemind.event.home.door.opened", "onemind.node.aaa111.status",
		"onemind.asset.device.lamp1.state", "onemind.audit", "onemind.request.agent.bbb.app_install",
		"agents.hb.bbb.owner.main"} {
		_ = a.Publish(subj, []byte("forged"))
		waitRefused(t, a, subj)
	}
	if m, err := core.NextMsg(300 * time.Millisecond); err == nil {
		t.Fatalf("a refused publish reached the gateway: %s", m.Subject)
	}
	if m, err := hb.NextMsg(100 * time.Millisecond); err == nil {
		t.Fatalf("A spoke as B: %s", m.Subject)
	}

	// No JetStream API.
	if _, err := a.Request("$JS.API.INFO", nil, time.Second); err == nil {
		t.Fatal("an agent must not reach the JetStream API")
	}
	waitRefused(t, a, "$JS.API.INFO")

	// A cannot listen on B's prompt subject: B still gets its prompts, A gets nothing.
	spy, err := a.SubscribeSync("agents.prompt.bbb.*.*")
	if err != nil {
		t.Fatal(err)
	}
	waitRefused(t, a, "agents.prompt.bbb")
	if _, err := b.Subscribe("agents.prompt.bbb.*.*", func(m *nats.Msg) { _ = m.Respond([]byte("b here")) }); err != nil {
		t.Fatal(err)
	}
	b.Flush()
	if reply, err := gw.Request("agents.prompt.bbb.owner.main", []byte("secret"), 3*time.Second); err != nil || string(reply.Data) != "b here" {
		t.Fatalf("prompt to agent bbb: %v %v", reply, err)
	}
	if m, err := spy.NextMsg(300 * time.Millisecond); err == nil {
		t.Fatalf("A read B's prompt: %s", m.Data)
	}
}

func TestRevokedAgentIsRefusedOnNextConnect(t *testing.T) {
	seedA, pubA := userKey(t)
	seedB, pubB := userKey(t)
	hub := startAgentsHub(t, pubA, pubB)
	if _, err := connectAgent(t, hub.url, "bbb", seedB, pubB); err != nil {
		t.Fatalf("agent bbb before revocation: %v", err)
	}

	// What the gateway writes once the owner removes B's key: the same file without B's line.
	body, err := os.ReadFile(hub.accounts)
	if err != nil {
		t.Fatal(err)
	}
	var kept []string
	for _, line := range strings.SplitAfter(string(body), "\n") {
		if !strings.Contains(line, pubB) {
			kept = append(kept, line)
		}
	}
	if err := os.WriteFile(hub.accounts, []byte(strings.Join(kept, "")), 0o600); err != nil {
		t.Fatal(err)
	}
	if err := hub.srv.Reload(); err != nil {
		t.Fatal(err)
	}

	_, err = connectAgent(t, hub.url, "bbb", seedB, pubB)
	if !errors.Is(err, nats.ErrAuthorization) && (err == nil || !strings.Contains(strings.ToLower(err.Error()), "authorization")) {
		t.Fatalf("revoked agent bbb must be refused, got %v", err)
	}
	if _, err := connectAgent(t, hub.url, "aaa", seedA, pubA); err != nil {
		t.Fatalf("agent aaa must still sign in: %v", err)
	}
}

// A user with no key and no agent key never lands in AGENTS: the
// passwordless loopback user is ONEMIND's, and an unknown nkey is refused.
func TestUnknownAgentKeyIsRefused(t *testing.T) {
	_, pubA := userKey(t)
	_, pubB := userKey(t)
	seedC, pubC := userKey(t)
	hub := startAgentsHub(t, pubA, pubB)
	if _, err := connectAgent(t, hub.url, "ccc", seedC, pubC); err == nil {
		t.Fatal("an agent key the owner never registered must be refused")
	}
}

// MH-3: agents are bound by NKEY, not by the third subject token.
// testdata/hub-accounts-agents-bound.golden.conf is what the gateway renders
// for two Claude Code agents that share the harness token "cc"
// (agent:cc-mac bound to cc.zeus.mac, agent:cc-laptop bound to
// cc.zeus.laptop) next to agent:aaa, a key registered before MH-3 that keeps
// agents.*.aaa.*.* (core/tests/test_agents_nats.py pins the file).
const goldenPubC = "UCH4Q6WXSDRREIN4FT4ZBC52YUC4MEINENCDUWFRI7AQDEBIVE7OP6JX"

// waitDenied waits for the server to refuse one publish or subscription to
// exactly this subject ("publish" or "subscription").
func waitDenied(t *testing.T, a *agentConn, kind, subject string) {
	t.Helper()
	want := strings.ToLower(kind + " to \"" + subject + "\"")
	deadline := time.Now().Add(3 * time.Second)
	for {
		a.mu.Lock()
		found := false
		for _, d := range a.denied {
			found = found || strings.Contains(strings.ToLower(d), want)
		}
		a.mu.Unlock()
		if found {
			return
		}
		if time.Now().After(deadline) {
			t.Fatalf("the server never refused %s; errors seen: %v", want, a.denied)
		}
		time.Sleep(20 * time.Millisecond)
	}
}

func TestBoundAgentsShareAHarnessButNotASubject(t *testing.T) {
	seedMac, pubMac := userKey(t)
	seedLaptop, pubLaptop := userKey(t)
	seedOld, pubOld := userKey(t)
	hub := startAgentsHubFrom(t, "hub-accounts-agents-bound.golden.conf",
		goldenPubA, pubMac, goldenPubB, pubLaptop, goldenPubC, pubOld)

	gw, err := nats.Connect(hub.url)
	if err != nil {
		t.Fatal(err)
	}
	defer gw.Close()
	hb, err := gw.SubscribeSync("agents.hb.>")
	if err != nil {
		t.Fatal(err)
	}
	requests, err := gw.SubscribeSync("onemind.request.agent.>")
	if err != nil {
		t.Fatal(err)
	}
	gw.Flush()

	mac, err := connectAgent(t, hub.url, "cc-mac", seedMac, pubMac)
	if err != nil {
		t.Fatal(err)
	}
	laptop, err := connectAgent(t, hub.url, "cc-laptop", seedLaptop, pubLaptop)
	if err != nil {
		t.Fatal(err)
	}
	old, err := connectAgent(t, hub.url, "aaa", seedOld, pubOld)
	if err != nil {
		t.Fatal(err)
	}

	// Each agent serves exactly its own prompt subject, the old grant included.
	for _, c := range []struct {
		conn    *agentConn
		serve   string
		subject string
	}{
		{mac, "agents.prompt.cc.zeus.mac", "agents.prompt.cc.zeus.mac"},
		{laptop, "agents.prompt.cc.zeus.laptop", "agents.prompt.cc.zeus.laptop"},
		{old, "agents.prompt.aaa.*.*", "agents.prompt.aaa.owner.main"},
	} {
		name := c.serve
		if _, err := c.conn.Subscribe(c.serve, func(m *nats.Msg) { _ = m.Respond([]byte("served by " + name)) }); err != nil {
			t.Fatal(err)
		}
		if err := c.conn.Flush(); err != nil {
			t.Fatal(err)
		}
		reply, err := gw.Request(c.subject, []byte("hello"), 3*time.Second)
		if err != nil || string(reply.Data) != "served by "+c.serve {
			t.Fatalf("prompt %s: %v %v", c.subject, reply, err)
		}
	}

	// Heartbeats on their own subjects reach the gateway.
	for _, c := range []struct {
		conn    *agentConn
		subject string
	}{{mac, "agents.hb.cc.zeus.mac"}, {laptop, "agents.hb.cc.zeus.laptop"}, {old, "agents.hb.aaa.owner.main"}} {
		if err := c.conn.Publish(c.subject, []byte("alive")); err != nil {
			t.Fatal(err)
		}
		if m, err := hb.NextMsg(3 * time.Second); err != nil || m.Subject != c.subject {
			t.Fatalf("heartbeat %s: %v %v", c.subject, m, err)
		}
	}

	// The laptop cannot speak as the mac, under its own principal token, under
	// another owner or instance, as the old agent, or ask as the mac.
	for _, subj := range []string{"agents.hb.cc.zeus.mac", "agents.status.cc.zeus.mac", "agents.prompt.cc.zeus.mac",
		"agents.hb.cc-laptop.zeus.laptop", "agents.hb.cc.ann.laptop", "agents.hb.cc.zeus.studio",
		"agents.hb.aaa.owner.main", "onemind.request.agent.cc-mac.mcp"} {
		_ = laptop.Publish(subj, []byte("forged"))
		waitDenied(t, laptop, "publish", subj)
	}
	// The old token-bound grant cannot reach into the harness subjects either.
	for _, subj := range []string{"agents.hb.cc.zeus.mac", "agents.hb.cc.zeus.laptop"} {
		_ = old.Publish(subj, []byte("forged"))
		waitDenied(t, old, "publish", subj)
	}
	if m, err := hb.NextMsg(300 * time.Millisecond); err == nil {
		t.Fatalf("a refused heartbeat reached the gateway: %s", m.Subject)
	}
	if m, err := requests.NextMsg(100 * time.Millisecond); err == nil {
		t.Fatalf("a refused request reached the gateway: %s", m.Subject)
	}

	// Nobody can listen on the mac's prompts: not the laptop (same harness),
	// not with a wildcard over the harness, not the old grant.
	var spies []*nats.Subscription
	for _, c := range []struct {
		conn    *agentConn
		subject string
	}{{laptop, "agents.prompt.cc.zeus.mac"}, {laptop, "agents.prompt.cc.*.*"}, {laptop, "agents.prompt.>"},
		{old, "agents.prompt.cc.zeus.mac"}} {
		spy, err := c.conn.SubscribeSync(c.subject)
		if err != nil {
			t.Fatal(err)
		}
		waitDenied(t, c.conn, "subscription", c.subject)
		spies = append(spies, spy)
	}
	if reply, err := gw.Request("agents.prompt.cc.zeus.mac", []byte("secret"), 3*time.Second); err != nil ||
		string(reply.Data) != "served by agents.prompt.cc.zeus.mac" {
		t.Fatalf("prompt to the mac after the spies: %v %v", reply, err)
	}
	for _, spy := range spies {
		if m, err := spy.NextMsg(200 * time.Millisecond); err == nil {
			t.Fatalf("an agent read the mac's prompt on %s: %s", spy.Subject, m.Data)
		}
	}
}

// MH-4: the gateway reads every agent's Synadia registration across the
// account boundary. Each bound agent registers the stock "agents" micro
// service (nats.go/micro, the same $SRV subjects every Synadia SDK uses) on
// its own prompt subject; the gateway's one $SRV.INFO.agents request gets
// one record from each, and no agent hits a permission error doing so.
func TestGatewayReadsEachAgentsRegistration(t *testing.T) {
	seedMac, pubMac := userKey(t)
	seedLaptop, pubLaptop := userKey(t)
	_, pubOld := userKey(t)
	hub := startAgentsHubFrom(t, "hub-accounts-agents-bound.golden.conf",
		goldenPubA, pubMac, goldenPubB, pubLaptop, goldenPubC, pubOld)
	gw, err := nats.Connect(hub.url)
	if err != nil {
		t.Fatal(err)
	}
	defer gw.Close()

	agents := map[string]*agentConn{}
	for _, a := range []struct {
		token, instance, pub string
		seed                 []byte
	}{
		{"cc-mac", "mac", pubMac, seedMac}, {"cc-laptop", "laptop", pubLaptop, seedLaptop}} {
		conn, err := connectAgent(t, hub.url, a.token, a.seed, a.pub)
		if err != nil {
			t.Fatal(err)
		}
		svc, err := micro.AddService(conn.Conn, micro.Config{Name: "agents", Version: "0.1.0",
			Metadata: map[string]string{"agent": "claude-code", "owner": "zeus", "user_nkey": a.pub}})
		if err != nil {
			t.Fatal(err)
		}
		t.Cleanup(func() { _ = svc.Stop() })
		if err := svc.AddEndpoint("prompt", micro.HandlerFunc(func(r micro.Request) { _ = r.Respond([]byte("hi")) }),
			micro.WithEndpointSubject("agents.prompt.cc.zeus."+a.instance), micro.WithEndpointQueueGroup("agents")); err != nil {
			t.Fatal(err)
		}
		if err := conn.Flush(); err != nil {
			t.Fatal(err)
		}
		agents[a.pub] = conn
	}

	inbox := nats.NewInbox()
	replies, err := gw.SubscribeSync(inbox)
	if err != nil {
		t.Fatal(err)
	}
	if err := gw.PublishRequest("$SRV.INFO.agents", inbox, nil); err != nil {
		t.Fatal(err)
	}
	seen := map[string]string{}
	for len(seen) < 3 {
		m, err := replies.NextMsg(2 * time.Second)
		if err != nil {
			break
		}
		var info micro.Info
		if err := json.Unmarshal(m.Data, &info); err != nil || len(info.Endpoints) != 1 {
			t.Fatalf("not a registration: %s (%v)", m.Data, err)
		}
		seen[info.Metadata["user_nkey"]] = info.Endpoints[0].Subject
	}
	want := map[string]string{pubMac: "agents.prompt.cc.zeus.mac", pubLaptop: "agents.prompt.cc.zeus.laptop"}
	if fmt.Sprint(seen) != fmt.Sprint(want) {
		t.Fatalf("registrations: got %v, want %v", seen, want)
	}
	for pub, conn := range agents {
		conn.mu.Lock()
		denied := conn.denied
		conn.mu.Unlock()
		if len(denied) != 0 {
			t.Fatalf("agent %s was refused a stock registration subject: %v", pub, denied)
		}
	}
}
