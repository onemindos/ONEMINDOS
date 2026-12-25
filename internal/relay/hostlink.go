// SPDX-License-Identifier: Apache-2.0

package relay

// The hub's side of the relay link as the host service (`onemindd host serve`) runs it for the gateway's Remote
// access setting. The host service holds no network privileges and cannot write /run: it saves the link on /data
// and has systemd run the unit that renders and applies it (onemind-relay-link-nm.service on NetworkManager boards,
// onemind-relay-link.service on systemd-networkd ones), or onemind-relay-link-remove.service to take it away. The
// private key is made by those units and never leaves its file; the host only reads the public half.

import (
	"context"
	"errors"
	"os"
	"strings"
	"time"
)

// Unit names the host starts (os/rootfs/layers/onemind/usr/lib/systemd/system).
const (
	UnitApplyNetworkd = "onemind-relay-link.service"
	UnitApplyNM       = "onemind-relay-link-nm.service"
	UnitRemove        = "onemind-relay-link-remove.service"
)

// HostLink is the hub side, set up from a relay's pairing text.
type HostLink struct {
	LinkPath, KeyPath string
	// StatePath is the link check's state (DefaultCheckState): the last handshake it saw. The host service has no
	// CAP_NET_ADMIN, so `wg show` fails there and this is what it reads.
	StatePath string
	// Restart has systemd (re)start a unit and waits for it (systemctl restart; tests replace it).
	Restart func(ctx context.Context, unit string) error
	Now     func() time.Time
}

// LinkView is what the gateway shows: never a private key.
type LinkView struct {
	State         string `json:"state"` // none, connecting, on
	Endpoint      string `json:"endpoint,omitempty"`
	URL           string `json:"url,omitempty"`
	LastHandshake string `json:"last_handshake,omitempty"`
	HubKey        string `json:"hub_key,omitempty"` // the hub's public key, for the relay's `relay link set`
	HubAddress    string `json:"hub_address"`       // the hub's end of the link
	RelayAddress  string `json:"relay_address"`     // the relay's end of the link
	Detail        string `json:"detail"`
}

func (h *HostLink) now() time.Time {
	if h.Now != nil {
		return h.Now()
	}
	return time.Now()
}

// View reads the saved link and the kernel's last handshake.
func (h *HostLink) View() LinkView {
	v := LinkView{State: "none", HubAddress: HubLinkAddr, RelayAddress: RelaySideAddr,
		Detail: "No relay link is set up on this box."}
	l, err := LoadLink(h.LinkPath)
	if err != nil {
		if !os.IsNotExist(err) {
			v.Detail = "The saved relay link could not be read; set it up again."
		}
		return v
	}
	v.Endpoint, v.URL = l.Endpoint, l.URL
	if raw, err := os.ReadFile(h.KeyPath); err == nil {
		v.HubKey, _ = PublicKey(strings.TrimSpace(string(raw)))
	}
	v.State, v.Detail = "connecting", "The box is dialing your relay; no handshake yet. Check that the relay runs `onemindd relay link set` with this box's key and that its UDP port is open."
	var last time.Time
	if hs, err := runCmd("wg", "show", LinkInterface, "latest-handshakes"); err == nil {
		for _, p := range ParseWG(hs, "", "") {
			if p.PublicKey == l.PeerKey {
				last = p.Handshake
			}
		}
	} else if h.StatePath != "" {
		last = loadCheckState(h.StatePath).LastHandshake
	}
	if last.IsZero() {
		return v
	}
	v.LastHandshake = last.UTC().Format(time.RFC3339)
	// The check runs every minute, so a handshake it saw is at most a minute older than the kernel's.
	if h.now().Sub(last) <= FreshHandshake+time.Minute {
		v.State, v.Detail = "on", "The link to your relay is up."
	} else {
		v.Detail = "The link to your relay has gone quiet; the box keeps trying (every 1 to 30 minutes)."
	}
	return v
}

func (h *HostLink) applyUnit() string {
	if isNetworkManager() {
		return UnitApplyNM
	}
	return UnitApplyNetworkd
}

// Set saves the hub side of the link for this pairing and has systemd apply it. The key is made by the unit
// (0640 root:systemd-network) on the first set and kept after.
func (h *HostLink) Set(ctx context.Context, pairing string) (LinkView, error) {
	p, err := ParsePairingV2(pairing)
	if err != nil {
		return LinkView{}, err
	}
	relay32 := strings.Replace(RelaySideAddr, "/30", "/32", 1)
	l := Link{Address: HubLinkAddr, PeerKey: p.Key, Endpoint: p.Endpoint(), AllowedIPs: []string{relay32},
		Keepalive: 25, KeyFile: h.KeyPath, URL: p.URL}
	if err := l.Save(h.LinkPath); err != nil {
		return LinkView{}, err
	}
	if err := h.Restart(ctx, h.applyUnit()); err != nil {
		return h.View(), errors.New("the relay link was saved, but applying it failed; see `onemindd relay status` and the Relay link service")
	}
	return h.View(), nil
}

// Remove takes the link down and forgets it, key included (onemind-relay-link-remove.service).
func (h *HostLink) Remove(ctx context.Context) error {
	if _, err := os.Stat(h.LinkPath); os.IsNotExist(err) {
		return nil
	}
	if err := h.Restart(ctx, UnitRemove); err != nil {
		return errors.New("taking the relay link away failed; see the Relay link removal service")
	}
	if _, err := os.Stat(h.LinkPath); err == nil {
		return errors.New("the relay link is still saved after removal")
	}
	return nil
}
