// SPDX-License-Identifier: Apache-2.0

//go:build onemind_meshd

// The node itself. Compiled only by build-meshd.sh, inside the pinned tailscale/tailscale tree after the
// OneMind hardening patch, with the same ts_omit_* tags as the box's client (os/versions.lock.yaml
// tailscale_source). tsnet is upstream's embeddable userspace node (BSD-3-Clause): no TUN device, no
// root, no system service, nothing installed; the node exists only inside this process.
package main

import (
	"context"
	"crypto/x509"
	"encoding/pem"
	"errors"
	"fmt"
	"log"
	"net"
	"net/netip"
	"os"
	"os/signal"
	"path/filepath"
	"runtime"
	"syscall"

	"tailscale.com/feature/buildfeatures"
	"tailscale.com/ipn"
	"tailscale.com/net/dnscache"
	"tailscale.com/net/tsaddr"
	"tailscale.com/tsnet"
)

func facts() BuildFacts {
	return BuildFacts{
		Pinned:            true,
		DefaultControlURL: ipn.DefaultControlURL,
		Features: map[string]bool{
			"logtail":            buildfeatures.HasLogTail,
			"netlog":             buildfeatures.HasNetLog,
			"clientupdate":       buildfeatures.HasClientUpdate,
			"captiveportal":      buildfeatures.HasCaptivePortal,
			"useproxy":           buildfeatures.HasUseProxy,
			"flashappliance":     buildfeatures.HasFlashAppliance,
			"oauthkey":           buildfeatures.HasOAuthKey,
			"identityfederation": buildfeatures.HasIdentityFederation,
		},
		IsTailscaleIP: tsaddr.IsTailscaleIP,
	}
}

func main() {
	ScrubEnv()
	c, err := ParseArgs(os.Args[1:], os.Stderr)
	if err != nil {
		fmt.Fprintln(os.Stderr, "onemind-meshd:", err)
		os.Exit(2)
	}
	if c.SelfTest {
		os.Exit(SelfTest(os.Stdout, facts()))
	}
	// Refuse to run a build whose hardening is not all there, whatever the command line says.
	if SelfTest(discard{}, facts()) != 0 {
		fmt.Fprintln(os.Stderr, "onemind-meshd: this build is not the hardened one (run --selftest)")
		os.Exit(2)
	}
	ev := &Emitter{W: os.Stdout}
	if err := run(c, ev); err != nil {
		fmt.Fprintln(os.Stderr, "onemind-meshd:", err)
		ev.Emit(Event{Event: "error", Code: errCode(err)})
		os.Exit(1)
	}
}

type discard struct{}

func (discard) Write(p []byte) (int, error) { return len(p), nil }

type coded struct {
	code string
	err  error
}

func (e coded) Error() string { return e.err.Error() }
func (e coded) Unwrap() error { return e.err }

func errCode(err error) string {
	var c coded
	if errors.As(err, &c) {
		return c.code
	}
	return "mesh_client_failed"
}

// trustOnly makes the box CA the only roots where Go reads them from the environment (Linux and the
// BSDs). macOS and Windows always use the system store, so there the box's trust profile from the
// existing join flow (meshjoin.rs step 1) is what makes Headscale's certificate valid.
func trustOnly(c Config) error {
	if c.CAFile == "" {
		return nil
	}
	raw, err := os.ReadFile(c.CAFile)
	if err != nil {
		return coded{"mesh_ca_file", err}
	}
	blk, _ := pem.Decode(raw)
	if blk == nil || blk.Type != "CERTIFICATE" {
		return coded{"mesh_ca_file", errors.New("--ca-file is not a PEM certificate")}
	}
	if _, err := x509.ParseCertificate(blk.Bytes); err != nil {
		return coded{"mesh_ca_file", err}
	}
	if runtime.GOOS == "darwin" || runtime.GOOS == "windows" || runtime.GOOS == "ios" {
		return nil
	}
	empty := filepath.Join(c.StateDir, "no-cert-dir")
	if err := os.MkdirAll(empty, 0o700); err != nil {
		return coded{"mesh_state_dir", err}
	}
	os.Setenv("SSL_CERT_FILE", c.CAFile)
	os.Setenv("SSL_CERT_DIR", empty)
	return nil
}

func run(c Config, ev *Emitter) error {
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()
	// The desktop app holds our stdin open; when it goes away (quit or crash) the node goes with it.
	go func() {
		var b [64]byte
		for {
			if _, err := os.Stdin.Read(b[:]); err != nil {
				stop()
				return
			}
		}
	}()
	if err := os.MkdirAll(c.StateDir, 0o700); err != nil {
		return coded{"mesh_state_dir", err}
	}
	if err := trustOnly(c); err != nil {
		return err
	}
	if c.ControlVia != "" {
		// Away from home through the owner's relay (via.go): the login server's host resolves to the relay's
		// addresses that showed the box's own certificate for it, and only those. Installed before the node
		// starts, for the control dialer (dnscache) and the DERP dialer (net.Dialer) alike.
		v, err := NewVia(c.LoginServer, c.ControlVia, c.CAFile)
		if err != nil {
			return coded{"mesh_ca_file", err}
		}
		if _, err := v.Addrs(ctx); err != nil {
			return coded{"mesh_relay_refused", err}
		}
		r := v.Resolver()
		net.DefaultResolver = r
		dnscache.Get().Forward = r
	}
	key, err := ReadAuthKey(c.AuthKeyFile)
	if err != nil {
		return coded{"mesh_key_refused", err}
	}
	quiet := func(string, ...any) {}
	srv := &tsnet.Server{
		Dir:        c.StateDir,
		Hostname:   c.Hostname,
		ControlURL: c.LoginServer, // validated: the box's Headscale, never empty, never a company host
		AuthKey:    key,
		UserLogf:   log.New(os.Stderr, "onemind-meshd: ", 0).Printf,
		Logf:       quiet,
	}
	defer srv.Close()
	if err := srv.Start(); err != nil {
		return coded{"mesh_start_failed", err}
	}
	token, err := NewToken()
	if err != nil {
		return err
	}
	p := &Proxy{BoxPort: c.BoxPort, Token: token, Dial: srv.Dial}
	if c.Box.IsValid() {
		p.SetBox(c.Box)
	}
	addr, err := p.Listen()
	if err != nil {
		return coded{"mesh_proxy_failed", err}
	}
	go p.Serve(ctx)
	ev.Emit(Event{Event: "proxy", Addr: addr, Token: token})
	ev.Emit(Event{Event: "state", State: "starting"})

	lc, err := srv.LocalClient()
	if err != nil {
		return coded{"mesh_start_failed", err}
	}
	w, err := lc.WatchIPNBus(ctx, ipn.NotifyInitialState)
	if err != nil {
		if ctx.Err() != nil {
			return nil
		}
		return coded{"mesh_start_failed", err}
	}
	defer w.Close()
	last := ""
	for {
		n, err := w.Next()
		if err != nil {
			ev.Emit(Event{Event: "state", State: "stopped"})
			if ctx.Err() != nil {
				return nil
			}
			return coded{"mesh_client_failed", err}
		}
		if n.ErrMessage != nil {
			ev.Emit(Event{Event: "error", Code: "mesh_control_error"})
			fmt.Fprintln(os.Stderr, "onemind-meshd: control:", *n.ErrMessage)
		}
		if n.State == nil {
			continue
		}
		word := StateWord(n.State.String())
		ip, box := "", ""
		if word == "connected" {
			if st, err := lc.Status(ctx); err == nil && len(st.TailscaleIPs) > 0 {
				ip = firstV4(st.TailscaleIPs).String()
				if !c.Box.IsValid() {
					var recs [][3]string
					for _, r := range st.ExtraRecords {
						recs = append(recs, [3]string{r.Name, r.Type, r.Value})
					}
					if a, ok := BoxFromRecords(recs, c.BoxPort); ok {
						p.SetBox(a)
					}
				}
			}
			if a, ok := p.Box(); ok {
				box = a.String()
			} else {
				ev.Emit(Event{Event: "error", Code: "mesh_box_unknown"})
			}
		}
		if word+ip+box != last {
			last = word + ip + box
			ev.Emit(Event{Event: "state", State: word, IP: ip, Box: box})
		}
	}
}

func firstV4(ips []netip.Addr) netip.Addr {
	for _, a := range ips {
		if a.Is4() {
			return a
		}
	}
	return ips[0]
}
