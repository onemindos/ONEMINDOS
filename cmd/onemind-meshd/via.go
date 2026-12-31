// SPDX-License-Identifier: Apache-2.0

package main

// Away from home through the owner's own relay (NETWORKING.md §4.4, founder 2026-12-13): the box's Headscale is
// named control.onemind.internal, which no network away from home resolves. With --control-via the node resolves
// that one name to the relay's public addresses instead; the relay passes TLS for it to the hub unopened. The rest
// is unchanged: the node still speaks TLS to the control name, so the relay is only a way in, never trust.
//
// The pin. Upstream's TLS dialer (net/tlsdial) accepts a certificate from the system roots, then extra roots, then
// its baked-in roots. On Linux --ca-file already makes the box CA the only system root (main_tsnet.go trustOnly);
// macOS and Windows always read their own store. So before the node is ever given a relay address, Via itself
// completes a TLS handshake to that address for the control name trusting ONLY the box CA, and drops any address
// that presents anything else: a relay that answers with its own certificate, a public one or another box's is
// never used. Each check holds for Via.TTL; a new lookup checks again.
//
// This file needs no Tailscale source, so the repo's own `go test` checks it; main_tsnet.go plugs Resolver() into
// net.DefaultResolver and tailscale's dnscache before the node starts.

import (
	"context"
	"crypto/tls"
	"crypto/x509"
	"encoding/binary"
	"encoding/pem"
	"errors"
	"fmt"
	"io"
	"net"
	"net/netip"
	"net/url"
	"os"
	"regexp"
	"strings"
	"sync"
	"time"

	"golang.org/x/net/dns/dnsmessage"
)

// ErrRelayCert is the refusal when no relay address showed the box's own certificate for the control name.
var ErrRelayCert = errors.New("the relay did not answer with this box's own certificate for its control name")

// Via maps one name (the login server's host) to the relay's addresses that pass the pin.
type Via struct {
	Name  string         // the login server's host, lower case, no trailing dot
	Port  string         // the login server's port (the relay listens on it too)
	Relay string         // the relay: a public DNS name or a public IP
	Roots *x509.CertPool // the box CA only

	Lookup func(ctx context.Context, host string) ([]netip.Addr, error) // the system's own lookup
	Dial   func(ctx context.Context, network, addr string) (net.Conn, error)
	Public func(netip.Addr) bool // which relay addresses may be used; default PublicAddr
	TTL    time.Duration         // how long a passed check holds; default 2 minutes
	Now    func() time.Time

	mu    sync.Mutex
	addrs []netip.Addr
	until time.Time
}

// notPublic are ranges a relay is never reached at: home, mesh, loopback, link-local, documentation, multicast.
var notPublic = []netip.Prefix{
	netip.MustParsePrefix("0.0.0.0/8"), netip.MustParsePrefix("10.0.0.0/8"), netip.MustParsePrefix("100.64.0.0/10"),
	netip.MustParsePrefix("127.0.0.0/8"), netip.MustParsePrefix("169.254.0.0/16"), netip.MustParsePrefix("172.16.0.0/12"),
	netip.MustParsePrefix("192.0.0.0/24"), netip.MustParsePrefix("192.0.2.0/24"), netip.MustParsePrefix("192.168.0.0/16"),
	netip.MustParsePrefix("198.18.0.0/15"), netip.MustParsePrefix("198.51.100.0/24"), netip.MustParsePrefix("203.0.113.0/24"),
	netip.MustParsePrefix("224.0.0.0/3"), netip.MustParsePrefix("::/8"), netip.MustParsePrefix("fc00::/7"),
	netip.MustParsePrefix("fe80::/10"), netip.MustParsePrefix("ff00::/8"), netip.MustParsePrefix("2001:db8::/32"),
}

// PublicAddr reports whether a relay may be reached at a: a global address, not home, mesh or loopback.
func PublicAddr(a netip.Addr) bool {
	a = a.Unmap()
	if !a.IsValid() || a.Zone() != "" || !a.IsGlobalUnicast() {
		return false
	}
	for _, p := range notPublic {
		if p.Contains(a) {
			return false
		}
	}
	return true
}

// CheckControlVia accepts the relay as a public DNS name or a public IP literal, nothing else.
func CheckControlVia(raw string) (string, error) {
	h := strings.ToLower(strings.TrimSuffix(strings.TrimSpace(raw), "."))
	if a, err := netip.ParseAddr(h); err == nil {
		if !PublicAddr(a) {
			return "", fmt.Errorf("--control-via %s is not a public address (a relay is never at home, on the mesh or on loopback)", raw)
		}
		return a.Unmap().String(), nil
	}
	if !nameRE.MatchString(h) || !strings.Contains(h, ".") {
		return "", fmt.Errorf("--control-via must be the relay's public DNS name or IP, got %q", raw)
	}
	for _, s := range []string{".local", ".internal", ".lan", ".home", ".home.arpa", ".localhost", ".invalid", ".test", ".example"} {
		if strings.HasSuffix(h, s) {
			return "", fmt.Errorf("--control-via %s is not a public name", h)
		}
	}
	return h, nil
}

// nameRE is one DNS name: labels of letters, digits and inner dashes.
var nameRE = regexp.MustCompile(`^([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)*[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$`)

// NewVia builds the mapping for a checked login server and relay, trusting only the PEM in caFile.
func NewVia(loginServer, relay, caFile string) (*Via, error) {
	u, err := url.Parse(loginServer)
	if err != nil {
		return nil, err
	}
	raw, err := os.ReadFile(caFile)
	if err != nil {
		return nil, fmt.Errorf("--control-via needs the box CA (--ca-file): %w", err)
	}
	blk, _ := pem.Decode(raw)
	if blk == nil || blk.Type != "CERTIFICATE" {
		return nil, errors.New("--ca-file is not a PEM certificate")
	}
	ca, err := x509.ParseCertificate(blk.Bytes)
	if err != nil {
		return nil, err
	}
	roots := x509.NewCertPool()
	roots.AddCert(ca)
	port := u.Port()
	if port == "" {
		port = "443"
	}
	return &Via{Name: u.Hostname(), Port: port, Relay: relay, Roots: roots}, nil
}

func (v *Via) now() time.Time {
	if v.Now != nil {
		return v.Now()
	}
	return time.Now()
}

// Addrs are the relay's addresses that showed the box's own certificate for Name, checked at most TTL ago.
func (v *Via) Addrs(ctx context.Context) ([]netip.Addr, error) {
	v.mu.Lock()
	defer v.mu.Unlock()
	if len(v.addrs) > 0 && v.now().Before(v.until) {
		return v.addrs, nil
	}
	var found []netip.Addr
	if a, err := netip.ParseAddr(v.Relay); err == nil {
		found = []netip.Addr{a}
	} else {
		lookup := v.Lookup
		if lookup == nil {
			lookup = func(ctx context.Context, h string) ([]netip.Addr, error) {
				return (&net.Resolver{}).LookupNetIP(ctx, "ip", h)
			}
		}
		if found, err = lookup(ctx, v.Relay); err != nil {
			return nil, fmt.Errorf("looking up the relay %s: %w", v.Relay, err)
		}
	}
	public := v.Public
	if public == nil {
		public = PublicAddr
	}
	var ok []netip.Addr
	for _, a := range found {
		if public(a) && v.pinned(ctx, a) == nil {
			ok = append(ok, a.Unmap())
		}
	}
	if len(ok) == 0 {
		return nil, ErrRelayCert
	}
	ttl := v.TTL
	if ttl == 0 {
		ttl = 2 * time.Minute
	}
	v.addrs, v.until = ok, v.now().Add(ttl)
	return ok, nil
}

// pinned completes a TLS handshake to a for Name, trusting only the box CA.
func (v *Via) pinned(ctx context.Context, a netip.Addr) error {
	dial := v.Dial
	if dial == nil {
		dial = (&net.Dialer{}).DialContext
	}
	ctx, cancel := context.WithTimeout(ctx, 10*time.Second)
	defer cancel()
	raw, err := dial(ctx, "tcp", net.JoinHostPort(a.String(), v.Port))
	if err != nil {
		return err
	}
	defer raw.Close()
	c := tls.Client(raw, &tls.Config{ServerName: v.Name, RootCAs: v.Roots, MinVersion: tls.VersionTLS12})
	return c.HandshakeContext(ctx)
}

// Resolver answers Name with Addrs and every other name with the system's own lookup. The node's control dialer
// (dnscache) and its DERP dialer (net.Dialer) both resolve through it once main_tsnet.go installs it.
func (v *Via) Resolver() *net.Resolver {
	return &net.Resolver{PreferGo: true, Dial: func(ctx context.Context, _, _ string) (net.Conn, error) {
		mine, theirs := net.Pipe()
		go v.serve(ctx, theirs)
		return mine, nil
	}}
}

// serve answers DNS over one in-memory stream (two-byte length, then the message), as Go's resolver sends it.
func (v *Via) serve(ctx context.Context, c net.Conn) {
	defer c.Close()
	for {
		var n [2]byte
		if _, err := io.ReadFull(c, n[:]); err != nil {
			return
		}
		q := make([]byte, binary.BigEndian.Uint16(n[:]))
		if _, err := io.ReadFull(c, q); err != nil {
			return
		}
		out, err := v.answer(ctx, q)
		if err != nil {
			return
		}
		binary.BigEndian.PutUint16(n[:], uint16(len(out)))
		if _, err := c.Write(append(n[:], out...)); err != nil {
			return
		}
	}
}

func (v *Via) answer(ctx context.Context, q []byte) ([]byte, error) {
	var p dnsmessage.Parser
	h, err := p.Start(q)
	if err != nil {
		return nil, err
	}
	qs, err := p.AllQuestions()
	if err != nil || len(qs) != 1 {
		return nil, errors.New("one question per message")
	}
	qn := qs[0]
	resp := dnsmessage.Header{ID: h.ID, Response: true, RecursionDesired: h.RecursionDesired, RecursionAvailable: true}
	name := strings.ToLower(strings.TrimSuffix(qn.Name.String(), "."))
	var addrs []netip.Addr
	switch {
	case qn.Type != dnsmessage.TypeA && qn.Type != dnsmessage.TypeAAAA:
		// only addresses are looked up here; anything else is an empty answer
	case name == v.Name:
		if addrs, err = v.Addrs(ctx); err != nil {
			resp.RCode = dnsmessage.RCodeServerFailure
		}
	default:
		lookup := v.Lookup
		if lookup == nil {
			lookup = func(ctx context.Context, h string) ([]netip.Addr, error) {
				return (&net.Resolver{}).LookupNetIP(ctx, "ip", h)
			}
		}
		if addrs, err = lookup(ctx, name); err != nil {
			resp.RCode = dnsmessage.RCodeNameError
		}
	}
	b := dnsmessage.NewBuilder(nil, resp)
	b.EnableCompression()
	if err := b.StartQuestions(); err != nil {
		return nil, err
	}
	if err := b.Question(qn); err != nil {
		return nil, err
	}
	if err := b.StartAnswers(); err != nil {
		return nil, err
	}
	rh := dnsmessage.ResourceHeader{Name: qn.Name, Class: dnsmessage.ClassINET, TTL: 30}
	for _, a := range addrs {
		a = a.Unmap()
		switch {
		case qn.Type == dnsmessage.TypeA && a.Is4():
			if err := b.AResource(rh, dnsmessage.AResource{A: a.As4()}); err != nil {
				return nil, err
			}
		case qn.Type == dnsmessage.TypeAAAA && a.Is6():
			if err := b.AAAAResource(rh, dnsmessage.AAAAResource{AAAA: a.As16()}); err != nil {
				return nil, err
			}
		}
	}
	return b.Finish()
}
