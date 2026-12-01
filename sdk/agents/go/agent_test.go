// SPDX-License-Identifier: Apache-2.0

package agents

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"github.com/nats-io/nats-server/v2/server"
	"github.com/nats-io/nats.go"
	"github.com/nats-io/nkeys"
)

func startBroker(t *testing.T) (string, string) {
	t.Helper()
	key, err := nkeys.CreateUser()
	if err != nil {
		t.Fatal(err)
	}
	defer key.Wipe()
	seed, _ := key.Seed()
	public, _ := key.PublicKey()
	dir := t.TempDir()
	seedFile := filepath.Join(dir, "seed.nk")
	if err := os.WriteFile(seedFile, seed, 0o600); err != nil {
		t.Fatal(err)
	}
	golden, err := os.ReadFile("../../../internal/leaf/testdata/hub-accounts-agents.golden.conf")
	if err != nil {
		t.Fatal(err)
	}
	// The gateway generator and internal/leaf already test this accounts fixture byte for byte.
	config := strings.Replace(string(golden), "UBBUEVU3RVFLTSYWTDDLUC2TLY3YDZKKYWVTUOW4UFVUY6BICGH55O2Y", public, 1)
	configFile := filepath.Join(dir, "nats.conf")
	if err := os.WriteFile(configFile, []byte(config), 0o600); err != nil {
		t.Fatal(err)
	}
	opts, err := server.ProcessConfigFile(configFile)
	if err != nil {
		t.Fatal(err)
	}
	opts.Host, opts.Port, opts.NoSigs = "127.0.0.1", -1, true
	srv, err := server.NewServer(opts)
	if err != nil {
		t.Fatal(err)
	}
	go srv.Start()
	t.Cleanup(func() { srv.Shutdown(); srv.WaitForShutdown() })
	if !srv.ReadyForConnections(3 * time.Second) {
		t.Fatal("broker did not start")
	}
	return srv.ClientURL(), seedFile
}

func TestScopedAgentFlow(t *testing.T) {
	t.Run("http", func(t *testing.T) { testScopedAgentFlow(t, false) })
	t.Run("nats", func(t *testing.T) { testScopedAgentFlow(t, true) })
}

func testScopedAgentFlow(t *testing.T, useNATS bool) {
	url, seed := startBroker(t)
	hub, err := nats.Connect(url)
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(hub.Close)
	heartbeats, err := hub.SubscribeSync("agents.hb.>")
	if err != nil {
		t.Fatal(err)
	}
	if err := hub.Flush(); err != nil {
		t.Fatal(err)
	}
	agent, err := Connect(Config{NATSURL: url, SeedFile: seed, Agent: "aaa", Owner: "owner", Session: "default"})
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(agent.Close)
	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	served := make(chan error, 1)
	go func() {
		served <- agent.Serve(ctx, []string{"echo"}, func(ctx context.Context, prompt string, emit func(string) error) error {
			if err := emit("first "); err != nil {
				return err
			}
			return emit(prompt)
		})
	}()
	defer func() {
		cancel()
		if err := <-served; !errors.Is(err, context.Canceled) {
			t.Errorf("Serve returned %v", err)
		}
	}()
	beat, err := heartbeats.NextMsgWithContext(ctx)
	if err != nil || !strings.Contains(string(beat.Data), `"interval_s":30`) || !strings.Contains(string(beat.Data), `"capabilities":["echo"]`) {
		t.Fatalf("heartbeat %v: %v", beat, err)
	}
	if strings.Contains(string(beat.Data), `"prompt"`) {
		t.Fatalf("pending heartbeat advertises a prompt: %s", beat.Data)
	}
	// The production account permits status requests to the agent's own subject and restricts replies
	// to its custom inbox. Prompt requests from the hub cross the exported streaming service.
	status, err := agent.nc.RequestWithContext(ctx, agent.subject("status"), nil)
	if err != nil || !strings.Contains(string(status.Data), `"protocol_version":"0.3"`) {
		t.Fatalf("status %v: %v", status, err)
	}
	inbox := hub.NewInbox()
	replies, err := hub.SubscribeSync(inbox)
	if err != nil {
		t.Fatal(err)
	}
	request, next := func(body string) {
		t.Helper()
		if err := hub.PublishRequest(agent.subject("prompt"), inbox, []byte(body)); err != nil {
			t.Fatal(err)
		}
	}, func() *nats.Msg {
		t.Helper()
		msg, err := replies.NextMsgWithContext(ctx)
		if err != nil {
			t.Fatal(err)
		}
		return msg
	}
	if message, err := hub.Request(agent.subject("prompt"), []byte("before approval"), 100*time.Millisecond); !errors.Is(err, nats.ErrNoResponders) && !errors.Is(err, nats.ErrTimeout) {
		t.Fatalf("pre-approval prompt: %v, %v", message, err)
	}
	var tools *Tools
	if useNATS {
		attempts := 0
		_, err := hub.Subscribe("onemind.request.agent.aaa.mcp", func(msg *nats.Msg) {
			var req struct {
				Method string `json:"method"`
			}
			if err := json.Unmarshal(msg.Data, &req); err != nil {
				t.Error(err)
				return
			}
			attempts++
			switch {
			case attempts == 1:
				_ = msg.Respond([]byte(`{"jsonrpc":"2.0","id":1,"error":{"code":-32003,"message":"Agent is awaiting approval"}}`))
			case req.Method == "tools/list":
				_ = msg.Respond([]byte(`{"jsonrpc":"2.0","id":1,"result":{"tools":[{"name":"request_action"}]}}`))
			case req.Method == "tools/call":
				_ = msg.Respond([]byte(`{"jsonrpc":"2.0","id":1,"result":{"structuredContent":{"state":"awaiting_approval"}}}`))
			default:
				t.Errorf("unexpected method %s", req.Method)
			}
		})
		if err != nil {
			t.Fatal(err)
		}
		if err := hub.Flush(); err != nil {
			t.Fatal(err)
		}
		tools, err = agent.WaitForNATSApproval(ctx)
		if err != nil {
			t.Fatal(err)
		}
	} else {
		mcp := httptest.NewServer(http.HandlerFunc(mcpFixture(t)))
		defer mcp.Close()
		tools, err = agent.WaitForApproval(ctx, mcp.URL, func(context.Context) (string, error) { return "test-scope", nil }, mcp.Client())
		if err != nil {
			t.Fatal(err)
		}
	}
	ready, err := heartbeats.NextMsgWithContext(ctx)
	if err != nil || !strings.Contains(string(ready.Data), agent.subject("prompt")) {
		t.Fatalf("ready heartbeat %v: %v", ready, err)
	}
	result, err := tools.RequestAction(ctx, "app.start", "fixture", "test")
	if err != nil || string(result.StructuredContent) != `{"state":"awaiting_approval"}` {
		t.Fatalf("request result %+v: %v", result, err)
	}
	request(`{"prompt":"hello"}`)
	for _, want := range []string{`{"type":"status","data":"ack"}`, `{"data":{"text":"first "},"type":"response"}`,
		`{"data":{"text":"hello"},"type":"response"}`, ""} {
		msg := next()
		if string(msg.Data) != want || len(msg.Header) != 0 {
			t.Fatalf("frame %q (%v), want %q without headers", msg.Data, msg.Header, want)
		}
	}
}

func mcpFixture(t *testing.T) http.HandlerFunc {
	t.Helper()
	return func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/mcp" || r.Method != http.MethodPost || r.Header.Get("Authorization") != "Bearer test-scope" {
			t.Error("expected authenticated MCP POST")
			w.WriteHeader(http.StatusUnauthorized)
			return
		}
		var request struct {
			Method string
			Params struct {
				Name      string
				Arguments map[string]string
			}
		}
		if err := json.NewDecoder(r.Body).Decode(&request); err != nil {
			t.Error(err)
			w.WriteHeader(http.StatusBadRequest)
			return
		}
		body := `{"tools":[{"name":"request_action"}]}`
		if request.Method != "tools/list" {
			if request.Method != "tools/call" || request.Params.Name != "request_action" ||
				request.Params.Arguments["type"] != "app.start" || request.Params.Arguments["app_id"] != "fixture" {
				t.Errorf("unexpected MCP request: %+v", request)
			}
			body = `{"structuredContent":{"state":"awaiting_approval"},"isError":false}`
		}
		fmt.Fprintf(w, `{"jsonrpc":"2.0","id":1,"result":%s}`, body)
	}
}
