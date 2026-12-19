// SPDX-License-Identifier: Apache-2.0

// Package relay is the OneMind relay role (docs/architecture/NETWORKING.md §4.4).
//
// A relay is any OneMind machine the owner controls that has a public address. It lets phones and
// laptops reach the hub from outside the home network, with no third-party account and no vendor
// server. It does one thing: read the server name a TLS client asks for (the "SNI", sent in the
// clear in the first message) and pass the still-encrypted connection to a fixed upstream for that
// name. It never decrypts, holds no key for any hub name, and closes everything else (default deny).
// Only the Go standard library is used.
package relay

import (
	"crypto/rand"
	"crypto/subtle"
	"encoding/base32"
	"encoding/hex"
	"errors"
	"fmt"
	"net/netip"
	"net/url"
	"regexp"
	"strings"
)

// PairingScheme is the prefix of the pairing text the relay prints and the owner pastes into the
// dashboard (NETWORKING.md §4.4): onemind-relay:v1?addr=<public ip>&fp=<sha256>&code=<one-time>.
const PairingScheme = "onemind-relay:v1"

var cgnat = netip.PrefixFrom(netip.AddrFrom4([4]byte{100, 64, 0, 0}), 10) // the mesh's own range: never a relay's address

var fpRe = regexp.MustCompile(`^[0-9a-f]{64}$`)

// Pairing is what the owner carries from the relay to the hub. Code is a secret: it is shown once
// and only its hash is kept on the relay.
type Pairing struct {
	Addr string // the relay's public IP address
	FP   string // sha256 (hex) of the relay's setup certificate, so the hub can pin it
	Code string // one-time code that authorises the pairing
}

// String is the pairing text.
func (p Pairing) String() string {
	q := url.Values{"addr": {p.Addr}, "fp": {p.FP}, "code": {p.Code}}
	return PairingScheme + "?" + q.Encode()
}

// ParsePairing validates a pairing text. Errors never echo the code.
func ParsePairing(s string) (Pairing, error) {
	s = strings.TrimSpace(s)
	rest, ok := strings.CutPrefix(s, PairingScheme+"?")
	if !ok {
		return Pairing{}, errors.New("not a OneMind relay pairing text")
	}
	q, err := url.ParseQuery(rest)
	if err != nil {
		return Pairing{}, errors.New("pairing text is malformed")
	}
	p := Pairing{Addr: q.Get("addr"), FP: q.Get("fp"), Code: q.Get("code")}
	if a, err := netip.ParseAddr(p.Addr); err != nil || !a.IsGlobalUnicast() || a.IsPrivate() || cgnat.Contains(a) {
		return Pairing{}, errors.New("pairing addr must be a public IP address")
	}
	if !fpRe.MatchString(p.FP) {
		return Pairing{}, errors.New("pairing fp must be 64 lower-case hex characters")
	}
	if len(p.Code) < 16 || len(p.Code) > 64 {
		return Pairing{}, errors.New("pairing code has the wrong length")
	}
	return p, nil
}

var codeEnc = base32.StdEncoding.WithPadding(base32.NoPadding)

// NewCode returns a fresh one-time code (160 random bits, upper-case base32).
func NewCode() (string, error) {
	b := make([]byte, 20)
	if _, err := rand.Read(b); err != nil {
		return "", err
	}
	return codeEnc.EncodeToString(b), nil
}

// CodeMatches compares a presented code with the stored sha256 hex hash in constant time.
func CodeMatches(presented, storedHashHex string) bool {
	got, err1 := hex.DecodeString(HashCode(presented))
	want, err2 := hex.DecodeString(storedHashHex)
	return err1 == nil && err2 == nil && len(want) == len(got) && subtle.ConstantTimeCompare(got, want) == 1
}

// HashCode is the hex sha256 of a code; the relay stores this, never the code.
func HashCode(code string) string { return sha256Hex([]byte(strings.ToUpper(strings.TrimSpace(code)))) }

func sha256Hex(b []byte) string {
	h := sha256Sum(b)
	return fmt.Sprintf("%x", h)
}

// PairingSchemeV2 is the pairing text of a relay set up for the hub to dial (NETWORKING.md §4.4, Remote access):
// onemind-relay:v2?host=<public IP or name>&port=<UDP port>&key=<WireGuard public key>&url=<https://name[:port]>.
// Nothing in it is secret: the relay's address, the port the hub dials and the relay's public key, which
// WireGuard checks on every handshake (a relay that does not hold the matching private key cannot answer),
// and the address the apps dial. `onemindd relay pair` prints it on the relay.
const PairingSchemeV2 = "onemind-relay:v2"

// DefaultLinkPort is the UDP port the relay listens on for the hub's link.
const DefaultLinkPort = 51821

var hostRe = regexp.MustCompile(`^([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$`)

var privateSuffixes = []string{".local", ".internal", ".localhost", ".lan", ".home", ".arpa", ".test", ".invalid", ".onion"}

// PairingV2 is what the owner carries from the relay to the hub's Remote access setting.
type PairingV2 struct {
	Host string // the relay's public IP address or public DNS name
	Port int    // UDP port of the relay's end of the link
	Key  string // the relay's WireGuard public key
	URL  string // https://name[:port]: where the apps dial the relay (its SNI listener)
}

func (p PairingV2) String() string {
	q := url.Values{"host": {p.Host}, "port": {fmt.Sprint(p.Port)}, "key": {p.Key}, "url": {p.URL}}
	return PairingSchemeV2 + "?" + q.Encode()
}

// Endpoint is host:port for the link's Endpoint=.
func (p PairingV2) Endpoint() string {
	if a, err := netip.ParseAddr(p.Host); err == nil && a.Is6() {
		return "[" + p.Host + "]:" + fmt.Sprint(p.Port)
	}
	return p.Host + ":" + fmt.Sprint(p.Port)
}

// notPublic are global-looking ranges that never reach the internet: documentation (RFC 5737, RFC 3849), benchmarking
// (RFC 2544, which holds the relay link itself) and the IETF protocol block. Python's is_global refuses the same.
var notPublic = []netip.Prefix{
	netip.MustParsePrefix("192.0.0.0/24"), netip.MustParsePrefix("192.0.2.0/24"), netip.MustParsePrefix("198.51.100.0/24"),
	netip.MustParsePrefix("203.0.113.0/24"), netip.MustParsePrefix("198.18.0.0/15"), netip.MustParsePrefix("240.0.0.0/4"),
	netip.MustParsePrefix("2001:db8::/32"), netip.MustParsePrefix("2001::/23"), netip.MustParsePrefix("2002::/16"),
}

// publicHost: a public IP address, or a DNS name that can resolve on the internet.
func publicHost(h string) bool {
	if a, err := netip.ParseAddr(h); err == nil {
		for _, n := range notPublic {
			if n.Contains(a) {
				return false
			}
		}
		return a.IsGlobalUnicast() && !a.IsPrivate() && !cgnat.Contains(a) && !homeOrMesh(netip.PrefixFrom(a, a.BitLen()))
	}
	if !hostRe.MatchString(h) {
		return false
	}
	for _, s := range privateSuffixes {
		if strings.HasSuffix(h, s) {
			return false
		}
	}
	return true
}

// ParsePairingV2 validates a v2 pairing text. Everything is checked; nothing is repaired.
func ParsePairingV2(s string) (PairingV2, error) {
	rest, ok := strings.CutPrefix(strings.TrimSpace(s), PairingSchemeV2+"?")
	if !ok {
		return PairingV2{}, errors.New("not a OneMind relay pairing text (onemind-relay:v2?...): run `onemindd relay pair` on the relay")
	}
	q, err := url.ParseQuery(rest)
	if err != nil {
		return PairingV2{}, errors.New("pairing text is malformed")
	}
	for k, v := range q {
		if len(v) != 1 || (k != "host" && k != "port" && k != "key" && k != "url") {
			return PairingV2{}, fmt.Errorf("pairing text has an unknown or repeated field %q", k)
		}
	}
	p := PairingV2{Host: strings.ToLower(q.Get("host")), Key: q.Get("key"), URL: q.Get("url")}
	if !publicHost(p.Host) {
		return PairingV2{}, errors.New("pairing host must be a public IP address or a public DNS name")
	}
	if _, err := fmt.Sscan(q.Get("port"), &p.Port); err != nil || p.Port < 1 || p.Port > 65535 || fmt.Sprint(p.Port) != q.Get("port") {
		return PairingV2{}, errors.New("pairing port must be a number from 1 to 65535")
	}
	if !validKey(p.Key) {
		return PairingV2{}, errors.New("pairing key must be a WireGuard public key")
	}
	u, err := url.Parse(p.URL)
	if err != nil || u.Scheme != "https" || u.User != nil || (u.Path != "" && u.Path != "/") || u.RawQuery != "" || u.Fragment != "" || !publicHost(u.Hostname()) {
		return PairingV2{}, errors.New("pairing url must be https://name[:port] on a public name or address")
	}
	if port := u.Port(); port != "" {
		var n int
		if _, err := fmt.Sscan(port, &n); err != nil || n < 1 || n > 65535 {
			return PairingV2{}, errors.New("pairing url has a bad port")
		}
	}
	p.URL = strings.TrimSuffix(p.URL, "/")
	return p, nil
}
