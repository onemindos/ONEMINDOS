// SPDX-License-Identifier: Apache-2.0

package agents

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net"
	"net/http"
	"net/url"
	"strings"
	"time"
)

// CredentialProvider returns the owner-provisioned scoped credential, or an empty string if pending.
// It must honor ctx. The agent never needs the owner's credential.
type CredentialProvider func(ctx context.Context) (string, error)

type Tool struct {
	Name        string          `json:"name"`
	Description string          `json:"description"`
	InputSchema json.RawMessage `json:"inputSchema"`
}

type ToolResult struct {
	Content           []json.RawMessage `json:"content"`
	StructuredContent json.RawMessage   `json:"structuredContent"`
	IsError           bool              `json:"isError"`
}

// Tools only accesses the capabilities made visible by the gateway to this credential.
type Tools struct {
	send func(context.Context, []byte) ([]byte, error)
}

type gatewayRPCError struct {
	Code int `json:"code"`
}

func (e *gatewayRPCError) Error() string { return fmt.Sprintf("OneMind MCP error %d", e.Code) }

const approvalPending = -32003

func (*Tools) String() string   { return "OneMind agent tools" }
func (*Tools) GoString() string { return "OneMind agent tools" }

// WaitForApproval verifies the delivered credential on MCP before enabling the prompt handler.
// Use Serve alongside it to keep announcing while awaiting the owner. An optional HTTP client can
// provide the box CA and transport settings. A context without a deadline gets a ten-minute limit.
func (a *Agent) WaitForApproval(ctx context.Context, gateway string, provide CredentialProvider, client *http.Client) (*Tools, error) {
	if provide == nil {
		return nil, errors.New("agent requires a credential provider")
	}
	base, err := url.Parse(gateway)
	if err != nil || base.Hostname() == "" || base.User != nil || base.RawQuery != "" || base.Fragment != "" {
		return nil, errors.New("invalid OneMind gateway URL")
	}
	if base.Scheme != "https" && (base.Scheme != "http" || (base.Hostname() != "localhost" && !net.ParseIP(base.Hostname()).IsLoopback())) {
		return nil, errors.New("OneMind gateway requires HTTPS outside loopback")
	}
	httpClient := http.Client{Timeout: 10 * time.Second}
	if client != nil {
		httpClient = *client
	}
	httpClient.CheckRedirect = func(_ *http.Request, _ []*http.Request) error { return http.ErrUseLastResponse }
	if _, bounded := ctx.Deadline(); !bounded {
		var cancel context.CancelFunc
		ctx, cancel = context.WithTimeout(ctx, 10*time.Minute)
		defer cancel()
	}
	poll := time.NewTicker(2 * time.Second)
	defer poll.Stop()
	for ctx.Err() == nil {
		token, err := provide(ctx)
		if err != nil {
			return nil, err
		}
		if token = strings.TrimSpace(token); token != "" {
			tools := &Tools{send: httpTransport(base.JoinPath("mcp").String(), token, &httpClient)}
			if _, err := tools.List(ctx); err != nil {
				return nil, err
			}
			a.approve.Do(func() { close(a.approved) })
			return tools, nil
		}
		select {
		case <-ctx.Done():
			return nil, ctx.Err()
		case <-poll.C:
		}
	}
	return nil, ctx.Err()
}

// WaitForNATSApproval asks for scoped MCP access on the agent's authenticated connection.
func (a *Agent) WaitForNATSApproval(ctx context.Context) (*Tools, error) {
	if !a.announced.Load() {
		if err := a.Announce(nil); err != nil {
			return nil, err
		}
	}
	tools := &Tools{send: func(ctx context.Context, body []byte) ([]byte, error) {
		call, cancel := context.WithTimeout(ctx, 3*time.Second)
		defer cancel()
		msg, err := a.nc.RequestWithContext(call, "onemind.request.agent."+a.config.Agent+".mcp", body)
		if err != nil {
			return nil, err
		}
		return msg.Data, nil
	}}
	if _, bounded := ctx.Deadline(); !bounded {
		var cancel context.CancelFunc
		ctx, cancel = context.WithTimeout(ctx, 10*time.Minute)
		defer cancel()
	}
	poll := time.NewTicker(2 * time.Second)
	defer poll.Stop()
	for {
		_, err := tools.List(ctx)
		if err == nil {
			a.approve.Do(func() { close(a.approved) })
			return tools, nil
		}
		var rpcErr *gatewayRPCError
		if !errors.As(err, &rpcErr) || rpcErr.Code != approvalPending {
			return nil, err
		}
		select {
		case <-ctx.Done():
			return nil, ctx.Err()
		case <-poll.C:
		}
	}
}

func (t *Tools) List(ctx context.Context) ([]Tool, error) {
	var result struct {
		Tools []Tool `json:"tools"`
	}
	if err := t.rpc(ctx, "tools/list", map[string]any{}, &result); err != nil {
		return nil, err
	}
	if result.Tools == nil {
		return nil, errors.New("OneMind MCP response is missing its tool list")
	}
	return result.Tools, nil
}

func (t *Tools) Call(ctx context.Context, name string, arguments map[string]any) (ToolResult, error) {
	var result ToolResult
	err := t.rpc(ctx, "tools/call", map[string]any{"name": name, "arguments": arguments}, &result)
	return result, err
}

// RequestAction files a request through the approval gateway and returns its tool result.
func (t *Tools) RequestAction(ctx context.Context, actionType, appID, reason string) (ToolResult, error) {
	return t.Call(ctx, "request_action", map[string]any{"type": actionType, "app_id": appID, "reason": reason})
}

func (t *Tools) rpc(ctx context.Context, method string, params map[string]any, out any) error {
	body, err := json.Marshal(map[string]any{"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
	if err != nil {
		return err
	}
	data, err := t.send(ctx, body)
	if err != nil {
		return err
	}
	var reply struct {
		JSONRPC string           `json:"jsonrpc"`
		ID      int              `json:"id"`
		Result  json.RawMessage  `json:"result"`
		Error   *gatewayRPCError `json:"error"`
	}
	if err := json.Unmarshal(data, &reply); err != nil {
		return fmt.Errorf("invalid OneMind MCP response: %w", err)
	}
	if reply.JSONRPC != "2.0" || reply.ID != 1 {
		return errors.New("unexpected OneMind MCP response")
	}
	if reply.Error != nil {
		return reply.Error
	}
	return json.Unmarshal(reply.Result, out)
}

func httpTransport(endpoint, token string, client *http.Client) func(context.Context, []byte) ([]byte, error) {
	return func(ctx context.Context, body []byte) ([]byte, error) {
		req, err := http.NewRequestWithContext(ctx, http.MethodPost, endpoint, bytes.NewReader(body))
		if err != nil {
			return nil, err
		}
		req.Header.Set("Authorization", "Bearer "+token)
		req.Header.Set("Content-Type", "application/json")
		req.Header.Set("Accept", "application/json, text/event-stream")
		req.Header.Set("Mcp-Protocol-Version", "2025-06-18")
		res, err := client.Do(req)
		if err != nil {
			return nil, err
		}
		defer res.Body.Close()
		if res.StatusCode != http.StatusOK {
			return nil, fmt.Errorf("OneMind MCP HTTP %d", res.StatusCode)
		}
		return io.ReadAll(io.LimitReader(res.Body, 2<<20))
	}
}
