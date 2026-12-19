// SPDX-License-Identifier: Apache-2.0

package host

// Remote access (the owner's one setting, NETWORKING.md §4.4): the host's two parts. The gateway calls these only
// for a change the owner approved with a passkey (turning it on, changing the method) or for the owner's own "off".
//
//	GET    /v1/relay-link   the hub side of the relay link: none, connecting or on, the last handshake (relay.LinkView)
//	PUT    /v1/relay-link   {pairing}: set it up from the relay's pairing text (onemind-relay:v2)
//	DELETE /v1/relay-link   take it down and forget it, key included
//	GET    /v1/remote-port  whether the router-port method's two ports are open to the internet in the box firewall
//	PUT    /v1/remote-port  {open}: open or close exactly TCP 8444 and UDP 3478, nothing else

import (
	"context"
	"encoding/json"
	"net/http"
	"os"
	"path/filepath"
	"strings"

	"github.com/onemindos/onemindos/internal/relay"
)

// RelayLinkManager is relay.HostLink.
type RelayLinkManager interface {
	View() relay.LinkView
	Set(ctx context.Context, pairing string) (relay.LinkView, error)
	Remove(ctx context.Context) error
}

// RemotePortManager is *RemotePort.
type RemotePortManager interface {
	Open() bool
	Set(ctx context.Context, open bool) error
}

// RemotePortChain is the empty chain in host.nft that only this file fills.
const RemotePortChain = "remote_port"

// remotePortRules are the only rules the router-port method can open: the mesh coordinator (Headscale and its
// embedded relay) and STUN. The gateway, rescue console, SSH and everything else stay closed to the internet.
var remotePortRules = []string{"tcp dport 8444 accept", "udp dport 3478 accept"}

// RemotePort keeps the router-port method's firewall opening in one file (/data, so it survives a reboot) and has
// onemind-firewall-remote.service load it. The host service holds no network privileges; the unit holds
// CAP_NET_ADMIN and reads only that file.
type RemotePort struct {
	Path   string
	Reload func(ctx context.Context) error
}

// Render is the nft transaction for open or closed: always a flush first, so the chain equals the file.
func (p *RemotePort) Render(open bool) string {
	var b strings.Builder
	b.WriteString("# Written by onemindd host serve (Remote access, router port). Do not edit.\n")
	b.WriteString("flush chain inet onemind_host " + RemotePortChain + "\n")
	if open {
		for _, r := range remotePortRules {
			b.WriteString("add rule inet onemind_host " + RemotePortChain + " " + r + "\n")
		}
	}
	return b.String()
}

// Open reports whether the saved state opens the ports.
func (p *RemotePort) Open() bool {
	b, err := os.ReadFile(p.Path)
	return err == nil && string(b) == p.Render(true)
}

// Set writes the state and loads it. Closing always loads, even when the file already says closed.
func (p *RemotePort) Set(ctx context.Context, open bool) error {
	if err := os.MkdirAll(filepath.Dir(p.Path), 0o750); err != nil {
		return err
	}
	tmp := p.Path + ".tmp"
	if err := os.WriteFile(tmp, []byte(p.Render(open)), 0o640); err != nil {
		return err
	}
	if err := os.Rename(tmp, p.Path); err != nil {
		return err
	}
	return p.Reload(ctx)
}

func (s *Server) remoteAccessRoutes(mux *http.ServeMux) {
	if s.RelayLink != nil {
		mux.HandleFunc("GET /v1/relay-link", func(w http.ResponseWriter, r *http.Request) {
			writeJSON(w, http.StatusOK, s.RelayLink.View())
		})
		mux.HandleFunc("PUT /v1/relay-link", func(w http.ResponseWriter, r *http.Request) {
			var body struct {
				Pairing string `json:"pairing"`
			}
			dec := json.NewDecoder(http.MaxBytesReader(w, r.Body, 4096))
			dec.DisallowUnknownFields()
			if err := dec.Decode(&body); err != nil {
				apiError(w, http.StatusBadRequest, "bad_request", "malformed", "the request body is not valid")
				return
			}
			v, err := s.RelayLink.Set(r.Context(), body.Pairing)
			if err != nil {
				if _, perr := relay.ParsePairingV2(body.Pairing); perr != nil {
					apiError(w, http.StatusUnprocessableEntity, "validation_failed", "bad_pairing", perr.Error())
					return
				}
				apiError(w, http.StatusBadGateway, "host_failed", "relay_link_failed", err.Error())
				return
			}
			writeJSON(w, http.StatusOK, v)
		})
		mux.HandleFunc("DELETE /v1/relay-link", func(w http.ResponseWriter, r *http.Request) {
			if err := s.RelayLink.Remove(r.Context()); err != nil {
				apiError(w, http.StatusBadGateway, "host_failed", "relay_link_remove_failed", err.Error())
				return
			}
			writeJSON(w, http.StatusOK, s.RelayLink.View())
		})
	}
	if s.RemotePort != nil {
		mux.HandleFunc("GET /v1/remote-port", func(w http.ResponseWriter, r *http.Request) {
			writeJSON(w, http.StatusOK, map[string]any{"open": s.RemotePort.Open(), "rules": remotePortRules})
		})
		mux.HandleFunc("PUT /v1/remote-port", func(w http.ResponseWriter, r *http.Request) {
			var body struct {
				Open *bool `json:"open"`
			}
			dec := json.NewDecoder(http.MaxBytesReader(w, r.Body, 1024))
			dec.DisallowUnknownFields()
			if err := dec.Decode(&body); err != nil || body.Open == nil {
				apiError(w, http.StatusBadRequest, "bad_request", "malformed", "send {\"open\": true|false}")
				return
			}
			if err := s.RemotePort.Set(r.Context(), *body.Open); err != nil {
				apiError(w, http.StatusBadGateway, "host_failed", "remote_port_failed", "the box firewall did not load the change; see the Remote access firewall service")
				return
			}
			writeJSON(w, http.StatusOK, map[string]any{"open": s.RemotePort.Open(), "rules": remotePortRules})
		})
	}
}
