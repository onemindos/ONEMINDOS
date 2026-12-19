// SPDX-License-Identifier: Apache-2.0

package relay

import (
	"context"
	"crypto/ecdsa"
	"crypto/elliptic"
	"crypto/rand"
	"crypto/x509"
	"crypto/x509/pkix"
	"errors"
	"flag"
	"fmt"
	"io"
	"log/slog"
	"math/big"
	"net"
	"net/netip"
	"os"
	"os/exec"
	"os/signal"
	"strings"
	"syscall"
	"time"
)

const cliUsage = `usage:
  onemindd relay init --addr PUBLIC_IP --route NAME=HOST:PORT [--route ...] [--listen :443] [--control-listen :8444] [--config FILE]
  onemindd relay serve [--config FILE]
  onemindd relay status [--config FILE]
  onemindd relay pair --host PUBLIC_IP_OR_NAME [--port 51821] [--url https://NAME]
                          on the relay: print the pairing text for the hub's Remote access setting
  onemindd relay link key                      print this side's WireGuard public key (made once)
  onemindd relay link set --address CIDR --peer-key KEY --allowed CIDR [--allowed ...]
                          (--endpoint HOST:PORT | --listen-port N) [--keepalive S]
  onemindd relay link apply                    render the saved link for systemd-networkd (every boot)
  onemindd relay link apply-nm                 hand the saved link to NetworkManager (every boot, NetworkManager boards)
  onemindd relay link check                    bring a stale dialing link up again, with backoff (timer)
  onemindd relay link remove                   take the link down and forget it, key included
`

type routeFlags []Route

func (r *routeFlags) String() string { return fmt.Sprint(*r) }
func (r *routeFlags) Set(v string) error {
	for i := range v {
		if v[i] == '=' {
			*r = append(*r, Route{Name: v[:i], Upstream: v[i+1:]})
			return nil
		}
	}
	return fmt.Errorf("route must be NAME=HOST:PORT, got %q", v)
}

// RunCLI is `onemindd relay ...`. It returns the process exit code.
func RunCLI(args []string, stdout, stderr io.Writer) int {
	if len(args) == 0 {
		fmt.Fprint(stderr, cliUsage)
		return 2
	}
	var err error
	switch args[0] {
	case "init":
		err = cliInit(args[1:], stdout)
	case "serve":
		err = cliServe(args[1:])
	case "status":
		err = cliStatus(args[1:], stdout)
	case "link":
		err = cliLink(args[1:], stdout)
	case "pair":
		err = cliPair(args[1:], stdout)
	default:
		fmt.Fprint(stderr, cliUsage)
		return 2
	}
	if err == flag.ErrHelp {
		return 2
	}
	if err != nil {
		fmt.Fprintln(stderr, "onemindd relay:", err)
		return 1
	}
	return 0
}

func cliInit(args []string, out io.Writer) error {
	fs := flag.NewFlagSet("relay init", flag.ContinueOnError)
	addr := fs.String("addr", "", "this machine's public IP address")
	listen := fs.String("listen", ":443", "address to listen on")
	control := fs.String("control-listen", ":8444", "second address for the same routes: the mesh coordinator's port (empty: none)")
	path := fs.String("config", DefaultConfigPath, "config file to write")
	var routes routeFlags
	fs.Var(&routes, "route", "NAME=HOST:PORT: pass TLS for NAME to HOST:PORT without decrypting (repeatable)")
	if err := fs.Parse(args); err != nil {
		return err
	}
	if _, err := os.Stat(*path); err == nil {
		return fmt.Errorf("%s already exists; this machine is already a relay (delete it to start over)", *path)
	}
	code, err := NewCode()
	if err != nil {
		return err
	}
	fp, err := setupFingerprint()
	if err != nil {
		return err
	}
	cfg := &Config{Listen: *listen, ControlListen: *control, Routes: routes, CodeHash: HashCode(code), SetupFP: fp}
	if err := cfg.Validate(); err != nil {
		return err
	}
	p := Pairing{Addr: *addr, FP: fp, Code: code}
	if _, err := ParsePairing(p.String()); err != nil {
		return err
	}
	if err := cfg.Save(*path); err != nil {
		return err
	}
	fmt.Fprintln(out, "This machine is now set up as your OneMind relay. On your hub, open Network, Relay and paste this text (shown once):")
	fmt.Fprintln(out, p.String())
	return nil
}

// setupFingerprint makes the setup certificate's fingerprint. The key lives only in memory in this
// first slice; the pairing handshake that uses it is a follow-up (docs/learning/remote-access-relay.md).
func setupFingerprint() (string, error) {
	key, err := ecdsa.GenerateKey(elliptic.P256(), rand.Reader)
	if err != nil {
		return "", err
	}
	tpl := &x509.Certificate{SerialNumber: big.NewInt(1), Subject: pkix.Name{CommonName: "onemind-relay-setup"},
		NotBefore: time.Now().Add(-time.Hour), NotAfter: time.Now().AddDate(0, 0, 1)}
	der, err := x509.CreateCertificate(rand.Reader, tpl, tpl, &key.PublicKey, key)
	if err != nil {
		return "", err
	}
	return sha256Hex(der), nil
}

func cliServe(args []string) error {
	fs := flag.NewFlagSet("relay serve", flag.ContinueOnError)
	path := fs.String("config", DefaultConfigPath, "config file")
	if err := fs.Parse(args); err != nil {
		return err
	}
	cfg, err := Load(*path)
	if err != nil {
		return err
	}
	lns, err := listenAll(cfg)
	if err != nil {
		return err
	}
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()
	log := slog.Default()
	log.Info("relay: serving", "listen", cfg.Listen, "control_listen", cfg.ControlListen, "routes", len(cfg.Routes))
	return serveAll(ctx, NewRouter(cfg, log), lns)
}

// listenAll opens Listen and, when set, ControlListen; it closes what it opened if one fails.
func listenAll(cfg *Config) ([]net.Listener, error) {
	var lns []net.Listener
	for _, a := range []string{cfg.Listen, cfg.ControlListen} {
		if a == "" {
			continue
		}
		ln, err := net.Listen("tcp", a)
		if err != nil {
			for _, l := range lns {
				l.Close()
			}
			return nil, err
		}
		lns = append(lns, ln)
	}
	return lns, nil
}

// serveAll serves the same routes (default deny) on every listener; the first failure stops them all.
func serveAll(ctx context.Context, r *Router, lns []net.Listener) error {
	ctx, cancel := context.WithCancel(ctx)
	defer cancel()
	errs := make(chan error, len(lns))
	for _, ln := range lns {
		go func(ln net.Listener) { errs <- r.Serve(ctx, ln) }(ln)
	}
	var first error
	for range lns {
		if err := <-errs; err != nil && first == nil {
			first = err
			cancel()
		}
	}
	return first
}

func cliStatus(args []string, out io.Writer) error {
	fs := flag.NewFlagSet("relay status", flag.ContinueOnError)
	path := fs.String("config", DefaultConfigPath, "config file")
	if err := fs.Parse(args); err != nil {
		return err
	}
	cfg, err := Load(*path)
	switch {
	case os.IsNotExist(err):
		fmt.Fprintln(out, "This machine is not a relay. Run `onemindd relay init` to make it one.")
	case err != nil:
		return err
	default:
		fmt.Fprintf(out, "relay: listening on %s, paired: %t\n", cfg.Listen, cfg.Paired)
		if cfg.ControlListen != "" {
			fmt.Fprintf(out, "relay: also listening on %s (the mesh coordinator's port)\n", cfg.ControlListen)
		}
		for _, r := range cfg.Routes {
			fmt.Fprintf(out, "  %s -> %s (passed through encrypted)\n", r.Name, r.Upstream)
		}
	}
	linkStatus(out, time.Now(), DefaultLinkPath)
	return nil
}

// runCmd runs a host tool and returns its standard output (tests replace it).
var runCmd = func(name string, args ...string) (string, error) {
	b, err := exec.Command(name, args...).Output()
	return string(b), err
}

// networkStackFile says which network stack the image board uses (os/rootfs Containerfile).
var networkStackFile = "/usr/lib/onemind/network-stack"

// linkStatus is the WireGuard part of `relay status`, on the hub and on the relay alike.
func linkStatus(out io.Writer, now time.Time, linkPath string) {
	if _, err := os.Stat(linkPath); err != nil {
		fmt.Fprintln(out, "WireGuard link: none on this machine.")
		return
	}
	hs, err := runCmd("wg", "show", LinkInterface, "latest-handshakes")
	if err != nil {
		fmt.Fprintf(out, "WireGuard link %s: saved, but `wg show` failed (%v): is the interface up (networkctl status %s) and wireguard-tools installed?\n",
			LinkInterface, err, LinkInterface)
		return
	}
	ep, _ := runCmd("wg", "show", LinkInterface, "endpoints")
	tr, _ := runCmd("wg", "show", LinkInterface, "transfer")
	peers := ParseWG(hs, ep, tr)
	if len(peers) == 0 {
		fmt.Fprintf(out, "WireGuard link %s: up, but it has no peer.\n", LinkInterface)
	}
	for _, p := range peers {
		fmt.Fprintf(out, "WireGuard link %s: %s\n", LinkInterface, p.Describe(now))
	}
}

type cidrFlags []string

func (c *cidrFlags) String() string     { return strings.Join(*c, ",") }
func (c *cidrFlags) Set(v string) error { *c = append(*c, v); return nil }

func cliLink(args []string, out io.Writer) error {
	if len(args) == 0 {
		return errors.New("link needs key, set, apply, apply-nm, check or remove")
	}
	fs := flag.NewFlagSet("relay link "+args[0], flag.ContinueOnError)
	key := fs.String("key", DefaultKeyPath, "this side's private key file (made once, 0640 root:systemd-network)")
	path := fs.String("link", DefaultLinkPath, "where the link is saved")
	dir := fs.String("dir", DefaultNetworkDir, "systemd-networkd folder to render into")
	nmDir := fs.String("nm-dir", DefaultNMDir, "NetworkManager keyfile folder to render into (NetworkManager boards)")
	state := fs.String("state", DefaultCheckState, "where `check` keeps its backoff")
	l := Link{}
	var allowed cidrFlags
	fs.StringVar(&l.Address, "address", "", "this side's address on the link, CIDR")
	fs.StringVar(&l.PeerKey, "peer-key", "", "the other side's public key (its `onemindd relay link key`)")
	fs.StringVar(&l.Endpoint, "endpoint", "", "host:port to dial (the hub dials the relay)")
	fs.IntVar(&l.ListenPort, "listen-port", 0, "UDP port to listen on (the relay)")
	fs.IntVar(&l.Keepalive, "keepalive", -1, "seconds between keepalives (default 25 when dialing)")
	fs.Var(&allowed, "allowed", "CIDR the peer may send from (repeatable)")
	if err := fs.Parse(args[1:]); err != nil {
		return err
	}
	switch args[0] {
	case "key":
		pub, err := EnsureKey(*key)
		if err == nil {
			fmt.Fprintln(out, pub)
		}
		return err
	case "set":
		l.KeyFile, l.AllowedIPs = *key, allowed
		if l.Keepalive < 0 {
			l.Keepalive = 0
			if l.Endpoint != "" {
				l.Keepalive = 25 // the hub dials out through NAT: keep the mapping open (§4.4)
			}
		}
		if err := l.Validate(); err != nil {
			return err
		}
		pub, err := EnsureKey(*key)
		if err != nil {
			return err
		}
		if err := l.Save(*path); err != nil {
			return err
		}
		fmt.Fprintf(out, "Link saved. This side's public key (give it to the other side): %s\n", pub)
		if isNetworkManager() {
			return applyLinkNM(*path, *nmDir, out)
		}
		return applyLink(*path, *dir, out)
	case "apply":
		return applyLink(*path, *dir, out)
	case "apply-nm":
		if !isNetworkManager() {
			return errors.New("this board uses systemd-networkd; use `onemindd relay link apply`")
		}
		return applyLinkNM(*path, *nmDir, out)
	case "check":
		return checkLink(time.Now(), *path, *state, isNetworkManager(), out)
	case "remove":
		if isNetworkManager() {
			removeLinkNM(*nmDir)
		} else {
			_, _ = runCmd("networkctl", "delete", LinkInterface)
			RemoveRendered(*dir)
		}
		_ = os.Remove(*state)
		for _, p := range []string{*path, *key} {
			if err := os.Remove(p); err != nil && !os.IsNotExist(err) {
				return err
			}
		}
		if !isNetworkManager() {
			_, _ = runCmd("networkctl", "reload")
		}
		fmt.Fprintln(out, "Link removed and its key deleted.")
		return nil
	}
	return fmt.Errorf("unknown link command %q", args[0])
}

func applyLink(path, dir string, out io.Writer) error {
	if isNetworkManager() {
		return errors.New("this board uses NetworkManager: `onemindd relay link apply` renders for systemd-networkd only; use `onemindd relay link apply-nm`")
	}
	l, err := LoadLink(path)
	if os.IsNotExist(err) {
		fmt.Fprintln(out, "No relay link saved; nothing to apply.")
		return nil
	}
	if err != nil {
		return err
	}
	if _, err := EnsureKey(l.KeyFile); err != nil { // the first apply after the gateway saved a link makes the key
		return err
	}
	changed, err := l.Render(dir)
	if err != nil {
		return err
	}
	if _, err := runCmd("networkctl", "reload"); err != nil {
		fmt.Fprintf(out, "Rendered into %s; systemd-networkd is not running yet and reads it when it starts.\n", dir)
		return nil
	}
	if changed {
		_, _ = runCmd("networkctl", "reconfigure", LinkInterface)
	}
	fmt.Fprintf(out, "Link %s rendered into %s and applied.\n", LinkInterface, dir)
	return nil
}

// cliPair runs on the relay: it makes the relay's link key once and prints the pairing text the owner pastes into
// the hub's Remote access setting. Nothing in it is secret.
func cliPair(args []string, out io.Writer) error {
	fs := flag.NewFlagSet("relay pair", flag.ContinueOnError)
	host := fs.String("host", "", "this relay's public IP address or public DNS name")
	port := fs.Int("port", DefaultLinkPort, "UDP port the hub dials for the link")
	u := fs.String("url", "", "where the apps reach this relay (default https://HOST)")
	key := fs.String("key", DefaultKeyPath, "this side's private key file")
	if err := fs.Parse(args); err != nil {
		return err
	}
	if *u == "" {
		*u = "https://" + *host
		if a, err := netip.ParseAddr(*host); err == nil && a.Is6() {
			*u = "https://[" + *host + "]"
		}
	}
	p := PairingV2{Host: strings.ToLower(*host), Port: *port, URL: *u}
	pub, err := EnsureKey(*key)
	if err != nil {
		return err
	}
	p.Key = pub
	if _, err := ParsePairingV2(p.String()); err != nil {
		return err
	}
	fmt.Fprintln(out, "On your hub, open Settings, Remote access, choose Your own relay and paste this text:")
	fmt.Fprintln(out, p.String())
	return nil
}
