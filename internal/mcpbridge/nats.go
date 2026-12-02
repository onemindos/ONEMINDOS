// SPDX-License-Identifier: Apache-2.0

package mcpbridge

import (
	"context"
	"errors"
	"net/http"
	"regexp"

	"github.com/nats-io/nats.go"
)

var agentToken = regexp.MustCompile(`^[a-z0-9_-]{1,63}$`)

// NATSConfig selects the NATS transport: the agent connects with its NKEY seed and asks the
// gateway on onemind.request.agent.<Agent>.mcp. The broker maps the key to the agent principal.
type NATSConfig struct {
	URL      string
	SeedFile string // path to the agent's NKEY seed (never logged)
	Agent    string // the agent's subject token (principal agent:<token>)
}

// NewNATS returns a bridge that talks over NATS. The caller closes it.
func NewNATS(cfg Config, opts ...nats.Option) (*Bridge, error) {
	n := cfg.NATS
	if n == nil || n.URL == "" || n.SeedFile == "" {
		return nil, errors.New("NATS transport needs a URL and an NKEY seed file")
	}
	if !agentToken.MatchString(n.Agent) {
		return nil, errors.New("agent token must be 1-63 characters of a-z 0-9 _ -")
	}
	key, err := nats.NkeyOptionFromSeed(n.SeedFile)
	if err != nil {
		return nil, errors.New("cannot read the NKEY seed file")
	}
	nc, err := nats.Connect(n.URL, append(opts, key, nats.CustomInboxPrefix("_INBOX_"+n.Agent), nats.Name("onemind-mcp"))...)
	if err != nil {
		return nil, err
	}
	b := New(cfg)
	b.nc, b.subject = nc, "onemind.request.agent."+n.Agent+".mcp"
	return b, nil
}

// natsPost maps the NATS exchange onto the HTTP statuses Send already understands: a request is
// answered 200 with the reply body, a notification is published and answered 202, a missing or
// refused responder is an error (Send reports "hub unreachable").
func (b *Bridge) natsPost(ctx context.Context, msg []byte, isRequest bool) (int, string, []byte, string, error) {
	if !isRequest {
		if err := b.nc.Publish(b.subject, msg); err != nil {
			return 0, "", nil, "", err
		}
		return http.StatusAccepted, "", nil, "", b.nc.Flush()
	}
	pctx, cancel := context.WithTimeout(ctx, b.cfg.Timeout)
	defer cancel()
	reply, err := b.nc.RequestWithContext(pctx, b.subject, msg)
	if err != nil {
		return 0, "", nil, "", err
	}
	return http.StatusOK, "application/json", reply.Data, "", nil
}
