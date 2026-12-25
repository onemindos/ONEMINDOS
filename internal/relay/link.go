// SPDX-License-Identifier: Apache-2.0

package relay

// The fixed WireGuard link between the hub and the owner's relay (NETWORKING.md §4.4, CORE-NET-7): plain
// kernel WireGuard set up by systemd-networkd, not the mesh and not wg-quick. The hub dials out to the relay
// (an endpoint and PersistentKeepalive, so no home port opens); the relay listens on a UDP port. The same
// code serves a site-to-site link between two boxes that never move. Phones never use this: it has no NAT
// traversal, no relay and no per-person rules (that is the mesh's job).
//
// The private key never leaves its file: systemd-networkd reads it through PrivateKeyFile=, so the rendered
// .netdev holds no secret. The file is 0640 root:systemd-network, the owner and group networkd needs.

import (
	"bufio"
	"crypto/ecdh"
	"crypto/rand"
	"encoding/base64"
	"encoding/json"
	"errors"
	"fmt"
	"net"
	"net/netip"
	"os"
	"os/user"
	"path/filepath"
	"strconv"
	"strings"
	"time"
)

const (
	LinkInterface   = "om-relay"
	DefaultKeyPath  = "/data/onemind/relay/wg.key"
	DefaultLinkPath = "/data/onemind/relay/link.json"
	// systemd-networkd also reads /run/systemd/network; the read-only image has no writable /etc for it, so
	// `onemindd relay link apply` (onemind-relay-link.service) renders the files there at every boot.
	DefaultNetworkDir = "/run/systemd/network"
	FreshHandshake    = 3 * time.Minute // WireGuard rekeys every 2 min while traffic or keepalives flow
	linkFileBase      = "90-onemind-relay"

	// RelayLinkNet is the link's own network: the hub is HubLinkAddr, the relay RelaySideAddr. A range from RFC 2544
	// (198.18.0.0/15): never routed on the internet, not a home range, not the mesh. The gateway reads a peer in it as
	// the internet (core/onemind_core/netpath.py RELAY_LINK_NETS), because the relay passes the internet on from there.
	RelayLinkNet  = "198.18.255.252/30"
	HubLinkAddr   = "198.18.255.254/30"
	RelaySideAddr = "198.18.255.253/30"
)

// notLinkNets are ranges a link address may never use. The relay passes internet connections on from its link
// address, so a link address in a home range would be read as the home network (password-only sign-in, the
// box's code) and one in the mesh or pod ranges as a joined machine or an app.
var notLinkNets = []netip.Prefix{
	netip.MustParsePrefix("10.0.0.0/8"), netip.MustParsePrefix("172.16.0.0/12"), netip.MustParsePrefix("192.168.0.0/16"),
	netip.MustParsePrefix("169.254.0.0/16"), netip.MustParsePrefix("100.64.0.0/10"), netip.MustParsePrefix("127.0.0.0/8"),
	netip.MustParsePrefix("fc00::/7"), netip.MustParsePrefix("fe80::/10"), netip.MustParsePrefix("fd7a:115c:a1e0::/48"),
	netip.MustParsePrefix("::1/128"),
}

func homeOrMesh(p netip.Prefix) bool {
	for _, n := range notLinkNets {
		if n.Overlaps(p) {
			return true
		}
	}
	return false
}

// Link is one side of the fixed link. Exactly one side dials (Endpoint set, with keepalive); a side
// that only listens sets ListenPort and leaves Endpoint empty.
type Link struct {
	Address    string   `json:"address"`               // this side's address on the link, CIDR, e.g. x.y.z.2/30
	PeerKey    string   `json:"peer_key"`              // the other side's WireGuard public key (base64)
	Endpoint   string   `json:"endpoint,omitempty"`    // host:port this side dials (the relay's public address)
	ListenPort int      `json:"listen_port,omitempty"` // UDP port this side listens on (the relay)
	AllowedIPs []string `json:"allowed_ips"`           // what may come from the peer, CIDR
	Keepalive  int      `json:"keepalive,omitempty"`   // seconds; 25 on the dialing side
	KeyFile    string   `json:"key_file"`
	URL        string   `json:"url,omitempty"` // hub side: where the apps dial the relay (from its pairing text); not rendered
}

var keyB64Len = base64.StdEncoding.EncodedLen(32)

func validKey(k string) bool {
	b, err := base64.StdEncoding.DecodeString(k)
	return err == nil && len(k) == keyB64Len && len(b) == 32
}

// Validate refuses a link that networkd would reject or that could carry more than the peer's addresses.
func (l *Link) Validate() error {
	addr, err := netip.ParsePrefix(l.Address)
	if err != nil {
		return fmt.Errorf("address must be CIDR (x.y.z.w/n), got %q", l.Address)
	}
	if homeOrMesh(netip.PrefixFrom(addr.Addr(), addr.Addr().BitLen())) {
		return fmt.Errorf("address %s is in a home, mesh or loopback range: the box would take the internet that comes through the relay for your home network; use %s (hub) or %s (relay)", l.Address, HubLinkAddr, RelaySideAddr)
	}
	if !validKey(l.PeerKey) {
		return errors.New("peer key must be a WireGuard public key (44 base64 characters)")
	}
	if l.Endpoint == "" && l.ListenPort == 0 {
		return errors.New("a link side needs an endpoint to dial (the hub) or a listen port (the relay)")
	}
	if l.Endpoint != "" {
		if h, p, err := net.SplitHostPort(l.Endpoint); err != nil || h == "" || !validPort(p) {
			return fmt.Errorf("endpoint must be host:port, got %q", l.Endpoint)
		}
	}
	if l.ListenPort < 0 || l.ListenPort > 65535 || l.Keepalive < 0 || l.Keepalive > 3600 {
		return errors.New("listen port must be 1-65535 and keepalive 0-3600 s")
	}
	if len(l.AllowedIPs) == 0 || len(l.AllowedIPs) > 8 {
		return errors.New("allowed IPs: list the peer's link address (1 to 8 CIDRs)")
	}
	for _, a := range l.AllowedIPs {
		p, err := netip.ParsePrefix(a)
		if err != nil {
			return fmt.Errorf("allowed IP must be CIDR, got %q", a)
		}
		if p.Bits() == 0 {
			return fmt.Errorf("allowed IP %q would route everything through the relay", a)
		}
		if homeOrMesh(p) {
			return fmt.Errorf("allowed IP %q is in a home, mesh or loopback range: the peer could pass itself off as a home device", a)
		}
	}
	if strings.ContainsAny(l.URL, "\n\r\x00 ") {
		return errors.New("url must be one https address with no spaces or line breaks")
	}
	if !filepath.IsAbs(l.KeyFile) || strings.ContainsAny(l.KeyFile, "\n\r\x00 ") {
		return fmt.Errorf("key file must be an absolute path with no spaces or line breaks, got %q", l.KeyFile)
	}
	return nil
}

// NetDev is the systemd-networkd .netdev for this side.
func (l Link) NetDev() string {
	var b strings.Builder
	fmt.Fprintf(&b, "# Written by onemindd relay link (NETWORKING.md §4.4). Do not edit: rendered from %s.\n", DefaultLinkPath)
	fmt.Fprintf(&b, "[NetDev]\nName=%s\nKind=wireguard\n\n[WireGuard]\nPrivateKeyFile=%s\n", LinkInterface, l.KeyFile)
	if l.ListenPort > 0 {
		fmt.Fprintf(&b, "ListenPort=%d\n", l.ListenPort)
	}
	fmt.Fprintf(&b, "\n[WireGuardPeer]\nPublicKey=%s\n", l.PeerKey)
	if l.Endpoint != "" {
		fmt.Fprintf(&b, "Endpoint=%s\n", l.Endpoint)
	}
	fmt.Fprintf(&b, "AllowedIPs=%s\n", strings.Join(l.AllowedIPs, ","))
	if l.Keepalive > 0 {
		fmt.Fprintf(&b, "PersistentKeepalive=%d\n", l.Keepalive)
	}
	return b.String()
}

// Network is the systemd-networkd .network: the link address only (no default route, no DNS).
func (l Link) Network() string {
	return fmt.Sprintf("# Written by onemindd relay link (NETWORKING.md §4.4). Do not edit.\n[Match]\nName=%s\n\n[Network]\nAddress=%s\n",
		LinkInterface, l.Address)
}

// Render writes the .netdev and .network into dir. Returns true when either file changed.
func (l *Link) Render(dir string) (bool, error) {
	if err := l.Validate(); err != nil {
		return false, err
	}
	if err := os.MkdirAll(dir, 0o755); err != nil {
		return false, err
	}
	changed := false
	for ext, body := range map[string]string{".netdev": l.NetDev(), ".network": l.Network()} {
		path := filepath.Join(dir, linkFileBase+ext)
		if old, err := os.ReadFile(path); err == nil && string(old) == body {
			continue
		}
		if err := writeAtomic(path, []byte(body), 0o644); err != nil {
			return changed, err
		}
		changed = true
	}
	return changed, nil
}

// RemoveRendered deletes the rendered files; true when one existed.
func RemoveRendered(dir string) bool {
	gone := false
	for _, ext := range []string{".netdev", ".network"} {
		gone = os.Remove(filepath.Join(dir, linkFileBase+ext)) == nil || gone
	}
	return gone
}

// EnsureKey creates the private key file once and returns the public key. systemd-networkd runs as the
// systemd-network user and reads the file itself, so the file is 0640 and its folder 0750, both group
// systemd-network (owner root): readable by networkd, by nobody else. A wider mode found on disk is narrowed.
func EnsureKey(path string) (string, error) {
	dir := filepath.Dir(path)
	if err := os.MkdirAll(dir, 0o750); err != nil {
		return "", err
	}
	raw, err := os.ReadFile(path)
	if errors.Is(err, os.ErrNotExist) {
		k, gerr := ecdh.X25519().GenerateKey(rand.Reader)
		if gerr != nil {
			return "", gerr
		}
		raw = []byte(base64.StdEncoding.EncodeToString(k.Bytes()) + "\n")
		err = writeAtomic(path, raw, 0o640)
	}
	if err != nil {
		return "", err
	}
	for p, mode := range map[string]os.FileMode{dir: 0o750, path: 0o640} {
		if err := os.Chmod(p, mode); err != nil {
			return "", err
		}
		if g, gerr := user.LookupGroup("systemd-network"); gerr == nil && os.Geteuid() == 0 {
			gid, _ := strconv.Atoi(g.Gid)
			if err := os.Chown(p, 0, gid); err != nil {
				return "", err
			}
		}
	}
	return PublicKey(strings.TrimSpace(string(raw)))
}

// PublicKey derives the WireGuard public key (what `wg pubkey` prints) from a base64 private key.
func PublicKey(private string) (string, error) {
	b, err := base64.StdEncoding.DecodeString(private)
	if err != nil || len(b) != 32 {
		return "", errors.New("private key file does not hold a WireGuard key")
	}
	k, err := ecdh.X25519().NewPrivateKey(b)
	if err != nil {
		return "", err
	}
	return base64.StdEncoding.EncodeToString(k.PublicKey().Bytes()), nil
}

func (l *Link) Save(path string) error {
	if err := l.Validate(); err != nil {
		return err
	}
	raw, _ := json.MarshalIndent(l, "", "  ")
	if err := os.MkdirAll(filepath.Dir(path), 0o700); err != nil {
		return err
	}
	return writeAtomic(path, append(raw, '\n'), 0o600)
}

func LoadLink(path string) (*Link, error) {
	raw, err := os.ReadFile(path)
	if err != nil {
		return nil, err
	}
	var l Link
	dec := json.NewDecoder(strings.NewReader(string(raw)))
	dec.DisallowUnknownFields()
	if err := dec.Decode(&l); err != nil {
		return nil, fmt.Errorf("relay link: %w", err)
	}
	return &l, l.Validate()
}

func writeAtomic(path string, data []byte, mode os.FileMode) error {
	tmp := path + ".tmp"
	if err := os.WriteFile(tmp, data, mode); err != nil {
		return err
	}
	if err := os.Chmod(tmp, mode); err != nil { // WriteFile's mode is cut by the umask
		return err
	}
	return os.Rename(tmp, path)
}

// PeerState is what `wg show <if> latest-handshakes|endpoints|transfer` says about one peer. It never
// carries a private key: those commands do not print one (unlike `wg show <if> dump`).
type PeerState struct {
	PublicKey string
	Endpoint  string
	Handshake time.Time // zero: never
	RxBytes   int64
	TxBytes   int64
}

// ParseWG joins the three `wg show` outputs into one state per peer, in the order of the handshakes output.
func ParseWG(handshakes, endpoints, transfer string) []PeerState {
	var out []PeerState
	idx := map[string]int{}
	each := func(text string, f func(fields []string)) {
		sc := bufio.NewScanner(strings.NewReader(text))
		for sc.Scan() {
			if fs := strings.Fields(sc.Text()); len(fs) >= 2 {
				f(fs)
			}
		}
	}
	each(handshakes, func(fs []string) {
		p := PeerState{PublicKey: fs[0]}
		if s, err := strconv.ParseInt(fs[1], 10, 64); err == nil && s > 0 {
			p.Handshake = time.Unix(s, 0)
		}
		idx[fs[0]] = len(out)
		out = append(out, p)
	})
	each(endpoints, func(fs []string) {
		if i, ok := idx[fs[0]]; ok && fs[1] != "(none)" {
			out[i].Endpoint = fs[1]
		}
	})
	each(transfer, func(fs []string) {
		if i, ok := idx[fs[0]]; ok && len(fs) >= 3 {
			out[i].RxBytes, _ = strconv.ParseInt(fs[1], 10, 64)
			out[i].TxBytes, _ = strconv.ParseInt(fs[2], 10, 64)
		}
	})
	return out
}

// Describe is the plain-language status line for one peer.
func (p PeerState) Describe(now time.Time) string {
	where := p.Endpoint
	if where == "" {
		where = "no endpoint yet"
	}
	if p.Handshake.IsZero() {
		return fmt.Sprintf("peer %s at %s: no handshake yet (the other side is down, or a firewall drops UDP)", short(p.PublicKey), where)
	}
	age := now.Sub(p.Handshake).Round(time.Second)
	state := "fresh"
	if age > FreshHandshake {
		state = "stale: the link is down or idle without keepalive"
	}
	return fmt.Sprintf("peer %s at %s: last handshake %s ago (%s); received %d bytes, sent %d bytes",
		short(p.PublicKey), where, age, state, p.RxBytes, p.TxBytes)
}

func short(k string) string {
	if len(k) > 8 {
		return k[:8] + "…"
	}
	return k
}
