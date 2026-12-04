// SPDX-License-Identifier: Apache-2.0

package main

import (
	"bufio"
	"context"
	"crypto/rand"
	"crypto/subtle"
	"encoding/base64"
	"encoding/hex"
	"encoding/json"
	"io"
	"net"
	"net/http"
	"net/netip"
	"strconv"
	"strings"
	"sync"
	"time"
)

// ProxyUser is the user name in the proxy's Basic credentials; the password is the per-run token.
const ProxyUser = "onemind"

// DialFunc dials over the mesh (tsnet.Server.Dial in the real build, a fake in tests).
type DialFunc func(ctx context.Context, network, addr string) (net.Conn, error)

// Proxy is the loopback HTTP CONNECT proxy the desktop app uses to reach the box over the mesh. It is
// as narrow as it can be:
//   - it listens on 127.0.0.1 only, on a random port;
//   - every request needs the per-run token (Proxy-Authorization: Basic onemind:<token>), which only the
//     parent process sees, on this process's stdout;
//   - CONNECT only, and only to the box: its mesh ip:port, or BoxName on the box port, which it never
//     resolves but maps to the box's mesh address. It is not a way onto the internet or other mesh devices;
//   - it only forwards bytes: the app still speaks TLS end to end to the box and checks the box CA pin,
//     so the proxy (and the mesh) never sees or vouches for the content.
type Proxy struct {
	BoxPort uint16
	Token   string
	Dial    DialFunc
	// DialTimeout bounds one mesh dial; 0 means 15 s.
	DialTimeout time.Duration

	mu  sync.Mutex
	box netip.AddrPort // zero until known
	ln  net.Listener
	wg  sync.WaitGroup
}

// SetBox sets the box's mesh address. Anything outside the mesh ranges is ignored.
func (p *Proxy) SetBox(a netip.AddrPort) bool {
	a = netip.AddrPortFrom(a.Addr().Unmap(), a.Port())
	if !IsMeshAddr(a.Addr()) || a.Port() == 0 {
		return false
	}
	p.mu.Lock()
	p.box = a
	p.mu.Unlock()
	return true
}

// Box is the box's mesh address, if known.
func (p *Proxy) Box() (netip.AddrPort, bool) {
	p.mu.Lock()
	defer p.mu.Unlock()
	return p.box, p.box.IsValid()
}

// NewToken returns 32 random bytes in hex.
func NewToken() (string, error) {
	b := make([]byte, 32)
	if _, err := rand.Read(b); err != nil {
		return "", err
	}
	return hex.EncodeToString(b), nil
}

// Listen opens 127.0.0.1:0 and returns the address.
func (p *Proxy) Listen() (string, error) {
	ln, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		return "", err
	}
	p.ln = ln
	return ln.Addr().String(), nil
}

// Serve accepts until ctx ends or the listener closes.
func (p *Proxy) Serve(ctx context.Context) {
	go func() { <-ctx.Done(); p.ln.Close() }()
	for {
		c, err := p.ln.Accept()
		if err != nil {
			break
		}
		p.wg.Add(1)
		go func() { defer p.wg.Done(); p.handle(ctx, c) }()
	}
	p.wg.Wait()
}

func (p *Proxy) authorized(h string) bool {
	scheme, cred, ok := strings.Cut(h, " ")
	if !ok || !strings.EqualFold(scheme, "Basic") {
		return false
	}
	raw, err := base64.StdEncoding.DecodeString(strings.TrimSpace(cred))
	if err != nil {
		return false
	}
	want := ProxyUser + ":" + p.Token
	return p.Token != "" && subtle.ConstantTimeCompare(raw, []byte(want)) == 1
}

// allowed: the CONNECT names the box, by BoxName on the box port or by its mesh ip:port. Any other name
// or address is refused. The name is never resolved: it always means the box's mesh address.
func (p *Proxy) allowed(hostport string) bool {
	host, port, err := net.SplitHostPort(hostport)
	if err != nil {
		return false
	}
	if strings.EqualFold(strings.TrimSuffix(host, "."), BoxName) {
		return port == strconv.Itoa(int(p.BoxPort))
	}
	ap, err := netip.ParseAddrPort(hostport)
	box, known := p.Box()
	return err == nil && known && netip.AddrPortFrom(ap.Addr().Unmap(), ap.Port()) == box
}

func reply(c net.Conn, code int, msg string) {
	extra := ""
	if code == http.StatusProxyAuthRequired {
		extra = "Proxy-Authenticate: Basic realm=\"onemind-meshd\"\r\n"
	}
	_, _ = io.WriteString(c, "HTTP/1.1 "+strconv.Itoa(code)+" "+http.StatusText(code)+"\r\n"+extra+"Content-Length: "+strconv.Itoa(len(msg))+"\r\nConnection: close\r\n\r\n"+msg)
}

func (p *Proxy) handle(ctx context.Context, c net.Conn) {
	defer c.Close()
	_ = c.SetReadDeadline(time.Now().Add(10 * time.Second))
	br := bufio.NewReaderSize(c, 4096)
	req, err := http.ReadRequest(br)
	if err != nil {
		reply(c, http.StatusBadRequest, "bad request")
		return
	}
	switch {
	case !p.authorized(req.Header.Get("Proxy-Authorization")):
		reply(c, http.StatusProxyAuthRequired, "token required")
		return
	case req.Method != http.MethodConnect:
		reply(c, http.StatusMethodNotAllowed, "CONNECT only")
		return
	case !p.allowed(req.Host):
		reply(c, http.StatusForbidden, "only the paired box's mesh address")
		return
	}
	box, known := p.Box()
	if !known {
		reply(c, http.StatusServiceUnavailable, "the box's mesh address is not known yet")
		return
	}
	timeout := p.DialTimeout
	if timeout == 0 {
		timeout = 15 * time.Second
	}
	dctx, cancel := context.WithTimeout(ctx, timeout)
	up, err := p.Dial(dctx, "tcp", box.String())
	cancel()
	if err != nil {
		reply(c, http.StatusBadGateway, "the box is not reachable over the mesh")
		return
	}
	defer up.Close()
	_ = c.SetReadDeadline(time.Time{})
	if _, err := io.WriteString(c, "HTTP/1.1 200 Connection established\r\n\r\n"); err != nil {
		return
	}
	// Bytes the client sent right behind the request (a TLS ClientHello that did not wait) go first.
	if n := br.Buffered(); n > 0 {
		b, _ := br.Peek(n)
		if _, err := up.Write(b); err != nil {
			return
		}
	}
	done := make(chan struct{}, 2)
	go func() { _, _ = io.Copy(up, c); closeWrite(up); done <- struct{}{} }()
	go func() { _, _ = io.Copy(c, up); closeWrite(c); done <- struct{}{} }()
	select {
	case <-done:
		<-done
	case <-ctx.Done():
	}
}

func closeWrite(c net.Conn) {
	if cw, ok := c.(interface{ CloseWrite() error }); ok {
		_ = cw.CloseWrite()
	} else {
		_ = c.Close()
	}
}

// Event is one line on stdout for the desktop app: the proxy address and token first, then each state.
type Event struct {
	Event string `json:"event"`           // proxy | state | error
	Addr  string `json:"addr,omitempty"`  // proxy: 127.0.0.1:port
	Token string `json:"token,omitempty"` // proxy: the Basic password
	State string `json:"state,omitempty"` // state: starting | needs_key | connecting | connected | stopped
	IP    string `json:"ip,omitempty"`    // state connected: this computer's mesh address
	Box   string `json:"box,omitempty"`   // state connected: the box's mesh address the proxy dials
	Code  string `json:"code,omitempty"`  // error: a stable code the app turns into words
}

// Emitter writes events as JSON lines, one at a time.
type Emitter struct {
	mu sync.Mutex
	W  io.Writer
}

func (e *Emitter) Emit(ev Event) {
	b, _ := json.Marshal(ev)
	e.mu.Lock()
	defer e.mu.Unlock()
	_, _ = e.W.Write(append(b, '\n'))
}

// BoxFromRecords finds BoxName among the DNS records the box's Headscale sent (name, type, value) and
// returns it on port, only when it is a mesh address.
func BoxFromRecords(records [][3]string, port uint16) (netip.AddrPort, bool) {
	for _, r := range records {
		if !strings.EqualFold(strings.TrimSuffix(r[0], "."), BoxName) || (r[1] != "" && r[1] != "A" && r[1] != "AAAA") {
			continue
		}
		if a, err := netip.ParseAddr(r[2]); err == nil && IsMeshAddr(a) && a.Zone() == "" {
			return netip.AddrPortFrom(a.Unmap(), port), true
		}
	}
	return netip.AddrPort{}, false
}

// StateWord maps an upstream backend state name to the app's word.
func StateWord(ipnState string) string {
	switch ipnState {
	case "Running":
		return "connected"
	case "NeedsLogin", "NeedsMachineAuth":
		return "needs_key"
	case "Starting":
		return "connecting"
	case "Stopped":
		return "stopped"
	default:
		return "starting"
	}
}
