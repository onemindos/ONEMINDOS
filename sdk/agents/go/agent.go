// SPDX-License-Identifier: Apache-2.0

// Package agents connects an agent to OneMind's NATS protocol and scoped MCP tools.
package agents

import (
	"bytes"
	"context"
	"crypto/rand"
	"encoding/json"
	"errors"
	"regexp"
	"sync"
	"sync/atomic"
	"time"
	"unicode/utf8"

	"github.com/nats-io/nats.go"
)

const (
	HeartbeatInterval = 30 * time.Second
	maxPayload        = 64 * 1024
	maxChunks         = 997 // leave room for ack, an error header, and EOF in the broker's 1000 replies
)

var subjectToken = regexp.MustCompile(`^[a-z0-9_-]{1,63}$`)

// Config holds the agent's local seed path and the three labels used on the bus.
type Config struct {
	NATSURL  string
	SeedFile string
	Agent    string
	Owner    string
	Session  string
}

type Agent struct {
	nc         *nats.Conn
	config     Config
	instanceID string
	approved   chan struct{}
	approve    sync.Once
	announced  atomic.Bool
	serving    atomic.Bool
}

// Connect signs in with the agent's own key. The owner registers its public half with OneMind.
func Connect(config Config, options ...nats.Option) (*Agent, error) {
	if config.NATSURL == "" || config.SeedFile == "" {
		return nil, errors.New("agent requires a NATS URL and NKey seed file")
	}
	for _, label := range []string{config.Agent, config.Owner, config.Session} {
		if !subjectToken.MatchString(label) {
			return nil, errors.New("agent, owner and session must be lowercase NATS subject tokens")
		}
	}
	key, err := nats.NkeyOptionFromSeed(config.SeedFile)
	if err != nil {
		return nil, err
	}
	opts := append([]nats.Option{nats.Timeout(5 * time.Second)}, options...)
	nc, err := nats.Connect(config.NATSURL, append(opts, key, nats.CustomInboxPrefix("_INBOX_"+config.Agent))...)
	if err != nil {
		return nil, err
	}
	return &Agent{nc: nc, config: config, instanceID: rand.Text(), approved: make(chan struct{})}, nil
}

func (a *Agent) Close() { a.nc.Close() }

func (a *Agent) subject(verb string) string {
	return "agents." + verb + "." + a.config.Agent + "." + a.config.Owner + "." + a.config.Session
}

func (a *Agent) status(capabilities []string, serving bool) ([]byte, error) {
	body := map[string]any{
		"agent": a.config.Agent, "owner": a.config.Owner, "session": a.config.Session,
		"instance_id": a.instanceID, "ts": time.Now().UTC(),
		"interval_s": HeartbeatInterval / time.Second, "protocol_version": "0.3",
		"capabilities": capabilities,
	}
	endpoints := map[string]any{"status": map[string]string{"subject": a.subject("status")}}
	if serving {
		endpoints["prompt"] = map[string]any{"subject": a.subject("prompt"), "metadata": map[string]string{
			"max_payload": "64KB", "attachments_ok": "false",
		}}
	}
	body["endpoints"] = endpoints
	return json.Marshal(body)
}

// Announce sends the heartbeat that asks the owner to admit a registered agent.
func (a *Agent) Announce(capabilities []string) error {
	if err := a.announce(capabilities, false); err != nil {
		return err
	}
	if err := a.nc.FlushTimeout(5 * time.Second); err != nil {
		return err
	}
	a.announced.Store(true)
	return nil
}

func (a *Agent) announce(capabilities []string, serving bool) error {
	data, err := a.status(capabilities, serving)
	if err != nil {
		return err
	}
	if len(data) > maxPayload {
		return errors.New("agent heartbeat exceeds the payload limit")
	}
	return a.nc.Publish(a.subject("hb"), data)
}

// Handler streams chunks by calling emit synchronously. It must honor the context and any emit error.
type Handler func(ctx context.Context, prompt string, emit func(string) error) error

// Serve advertises and answers status until ctx is canceled. Prompt handling begins after approval.
func (a *Agent) Serve(ctx context.Context, capabilities []string, handler Handler) error {
	if handler == nil {
		return errors.New("agent requires a prompt handler")
	}
	if !a.serving.CompareAndSwap(false, true) {
		return errors.New("this agent is already serving")
	}
	defer a.serving.Store(false)
	capabilities = append([]string{}, capabilities...)
	ctx, cancel := context.WithCancel(ctx)
	defer cancel()

	var active atomic.Bool
	status, err := a.nc.QueueSubscribe(a.subject("status"), "agents", func(msg *nats.Msg) {
		if msg.Reply != "" && len(msg.Data) == 0 {
			data, err := a.status(capabilities, active.Load())
			if err == nil && len(data) <= maxPayload {
				_ = msg.Respond(data)
			}
		}
	})
	if err != nil {
		return err
	}
	defer status.Unsubscribe()
	if err := a.Announce(capabilities); err != nil {
		return err
	}

	approval := a.approved
	ticker := time.NewTicker(HeartbeatInterval)
	defer ticker.Stop()
	for {
		select {
		case <-ctx.Done():
			return ctx.Err()
		case <-approval:
			prompt, err := a.nc.QueueSubscribe(a.subject("prompt"), "agents", func(msg *nats.Msg) {
				handlePrompt(ctx, msg, handler)
			})
			if err != nil {
				return err
			}
			defer prompt.Unsubscribe()
			if err := a.nc.FlushTimeout(5 * time.Second); err != nil {
				return err
			}
			active.Store(true)
			approval = nil
			if err := a.announce(capabilities, true); err != nil {
				return err
			}
		case <-ticker.C:
			if err := a.announce(capabilities, active.Load()); err != nil {
				return err
			}
		}
	}
}

func handlePrompt(ctx context.Context, msg *nats.Msg, handler Handler) {
	if msg.Reply == "" {
		return
	}
	defer msg.Respond(nil)
	prompt := bytes.TrimSpace(msg.Data)
	if len(msg.Data) > maxPayload || len(prompt) == 0 || !utf8.Valid(prompt) {
		respondError(msg, "400", "Invalid prompt")
		return
	}
	if prompt[0] == '{' {
		var envelope struct {
			Prompt      string            `json:"prompt"`
			Attachments []json.RawMessage `json:"attachments"`
		}
		if err := json.Unmarshal(prompt, &envelope); err != nil || len(envelope.Attachments) != 0 ||
			len(bytes.TrimSpace([]byte(envelope.Prompt))) == 0 {
			respondError(msg, "400", "Invalid prompt or unsupported attachment")
			return
		}
		prompt = []byte(envelope.Prompt)
	}
	if err := msg.Respond([]byte(`{"type":"status","data":"ack"}`)); err != nil {
		return
	}
	ctx, cancel := context.WithTimeout(ctx, 9*time.Minute)
	defer cancel()
	var sendErr error
	left := maxChunks
	emit := func(text string) error {
		if sendErr != nil {
			return sendErr
		}
		body, _ := json.Marshal(map[string]any{"type": "response", "data": map[string]string{"text": text}})
		if left == 0 || len(body) > maxPayload {
			sendErr = errors.New("agent reply exceeds the stream limit")
			return sendErr
		}
		left--
		sendErr = msg.Respond(body)
		return sendErr
	}
	if err := handler(ctx, string(prompt), emit); err != nil || sendErr != nil {
		respondError(msg, "500", "Agent could not finish the prompt")
	}
}

func respondError(msg *nats.Msg, code, description string) {
	response := nats.NewMsg(msg.Reply)
	response.Header.Set("Nats-Service-Error-Code", code)
	response.Header.Set("Nats-Service-Error", description)
	_ = msg.RespondMsg(response)
}
