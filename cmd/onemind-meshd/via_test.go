// SPDX-License-Identifier: Apache-2.0

package main

import (
	"context"
	"crypto/ecdsa"
	"crypto/elliptic"
	"crypto/rand"
	"crypto/tls"
	"crypto/x509"
	"crypto/x509/pkix"
	"encoding/pem"
	"errors"
	"math/big"
	"net"
	"net/netip"
	"os"
	"path/filepath"
	"strings"
	"sync/atomic"
	"testing"
	"time"
)

const controlName = "control.onemind.internal"

type ca struct {
	cert *x509.Certificate
	key  *ecdsa.PrivateKey
}

func newCA(t *testing.T, cn string) ca {
	t.Helper()
	key, err := ecdsa.GenerateKey(elliptic.P256(), rand.Reader)
	if err != nil {
		t.Fatal(err)
	}
	tpl := &x509.Certificate{SerialNumber: big.NewInt(1), Subject: pkix.Name{CommonName: cn}, IsCA: true, BasicConstraintsValid: true,
		KeyUsage: x509.KeyUsageCertSign, NotBefore: time.Now().Add(-time.Hour), NotAfter: time.Now().Add(time.Hour)}
	der, err := x509.CreateCertificate(rand.Reader, tpl, tpl, &key.PublicKey, key)
	if err != nil {
		t.Fatal(err)
	}
	c, _ := x509.ParseCertificate(der)
	return ca{c, key}
}

// leaf issues a server certificate for names; a nil issuer makes it self-signed.
func leaf(t *testing.T, issuer *ca, names ...string) tls.Certificate {
	t.Helper()
	key, _ := ecdsa.GenerateKey(elliptic.P256(), rand.Reader)
	tpl := &x509.Certificate{SerialNumber: big.NewInt(2), Subject: pkix.Name{CommonName: names[0]}, DNSNames: names,
		ExtKeyUsage: []x509.ExtKeyUsage{x509.ExtKeyUsageServerAuth}, NotBefore: time.Now().Add(-time.Hour), NotAfter: time.Now().Add(time.Hour)}
	parent, signer := tpl, any(key)
	if issuer != nil {
		parent, signer = issuer.cert, issuer.key
	}
	der, err := x509.CreateCertificate(rand.Reader, tpl, parent, &key.PublicKey, signer)
	if err != nil {
		t.Fatal(err)
	}
	return tls.Certificate{Certificate: [][]byte{der}, PrivateKey: key}
}

// relay is a stand-in for the path through the owner's relay: whatever certificate it presents for the control
// name is what the node would see. The certificate can be swapped while it runs.
type relay struct {
	addr string
	cert atomic.Pointer[tls.Certificate]
}

func startRelay(t *testing.T, c tls.Certificate) *relay {
	t.Helper()
	r := &relay{}
	r.cert.Store(&c)
	ln, err := tls.Listen("tcp", "127.0.0.1:0", &tls.Config{GetCertificate: func(*tls.ClientHelloInfo) (*tls.Certificate, error) {
		return r.cert.Load(), nil
	}})
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { ln.Close() })
	go func() {
		for {
			c, err := ln.Accept()
			if err != nil {
				return
			}
			go func() { _ = c.(*tls.Conn).Handshake(); c.Close() }()
		}
	}()
	r.addr = ln.Addr().String()
	return r
}

func viaTo(t *testing.T, r *relay, box ca) *Via {
	t.Helper()
	dir := t.TempDir()
	pemFile := filepath.Join(dir, "box-ca.pem")
	if err := os.WriteFile(pemFile, pem.EncodeToMemory(&pem.Block{Type: "CERTIFICATE", Bytes: box.cert.Raw}), 0o600); err != nil {
		t.Fatal(err)
	}
	_, port, _ := net.SplitHostPort(r.addr)
	v, err := NewVia("https://"+controlName+":"+port, "127.0.0.1", pemFile)
	if err != nil {
		t.Fatal(err)
	}
	v.Public = func(a netip.Addr) bool { return a.IsLoopback() } // the stand-in relay is on loopback
	return v
}

func lookup(v *Via, name string) ([]netip.Addr, error) {
	ctx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
	defer cancel()
	return v.Resolver().LookupNetIP(ctx, "ip4", name)
}

func TestTheControlNameResolvesToARelayThatShowsTheBoxCertificate(t *testing.T) {
	box := newCA(t, "OneMind box CA")
	v := viaTo(t, startRelay(t, leaf(t, &box, controlName, "hub.onemind.internal")), box)
	got, err := lookup(v, controlName)
	if err != nil || len(got) != 1 || got[0] != netip.MustParseAddr("127.0.0.1") {
		t.Fatalf("got %v, %v", got, err)
	}
}

// The founder's rule for PR3 and PR4: an away client rejects a relay that presents any certificate other than the
// pinned box CA's for the control name. Each wrong one leaves the name unresolved, so the node never dials it.
func TestAWrongCertificateRelayIsNeverUsed(t *testing.T) {
	box := newCA(t, "OneMind box CA")
	other := newCA(t, "another box's CA")
	public := newCA(t, "a public CA the computer trusts")
	for name, c := range map[string]tls.Certificate{
		"its own self-signed certificate":       leaf(t, nil, controlName),
		"another box's certificate":             leaf(t, &other, controlName),
		"a certificate from another trusted CA": leaf(t, &public, controlName),
		"the box CA, but for another name":      leaf(t, &box, "hub.onemind.internal"),
	} {
		t.Run(name, func(t *testing.T) {
			v := viaTo(t, startRelay(t, c), box)
			if _, err := v.Addrs(context.Background()); !errors.Is(err, ErrRelayCert) {
				t.Fatalf("Addrs: %v", err)
			}
			if got, err := lookup(v, controlName); err == nil {
				t.Fatalf("the control name resolved to %v through a relay with %s", got, name)
			}
		})
	}
}

func TestARelayThatChangesItsCertificateIsDroppedAtTheNextCheck(t *testing.T) {
	box := newCA(t, "OneMind box CA")
	r := startRelay(t, leaf(t, &box, controlName))
	v := viaTo(t, r, box)
	now := time.Now()
	v.Now = func() time.Time { return now }
	if _, err := lookup(v, controlName); err != nil {
		t.Fatal(err)
	}
	bad := leaf(t, nil, controlName)
	r.cert.Store(&bad)
	now = now.Add(3 * time.Minute) // past the TTL
	if got, err := lookup(v, controlName); err == nil {
		t.Fatalf("still resolved to %v after the relay changed its certificate", got)
	}
}

func TestOtherNamesGoToTheSystemAndHomeAddressesAreNeverARelay(t *testing.T) {
	box := newCA(t, "OneMind box CA")
	v := viaTo(t, startRelay(t, leaf(t, &box, controlName)), box)
	asked := ""
	v.Lookup = func(_ context.Context, h string) ([]netip.Addr, error) {
		asked = h
		return []netip.Addr{netip.MustParseAddr("8.8.8.8")}, nil
	}
	if got, err := lookup(v, "example.org"); err != nil || asked != "example.org" || got[0] != netip.MustParseAddr("8.8.8.8") {
		t.Fatalf("got %v %v (asked %q)", got, err, asked)
	}
	for _, a := range []string{"192.168.1.10", "10.0.0.1", "172.16.0.1", "100.64.0.1", "127.0.0.1", "169.254.1.1", "fd7a:115c:a1e0::1", "fe80::1", "::1"} {
		if PublicAddr(netip.MustParseAddr(a)) {
			t.Errorf("%s accepted as a relay address", a)
		}
	}
	if !PublicAddr(netip.MustParseAddr("8.8.8.8")) || !PublicAddr(netip.MustParseAddr("2606:4700::1111")) {
		t.Fatal("a public address refused")
	}
	v.Public = nil // the real rule: a relay that resolves to a home address is not used, whatever it presents
	v.Relay = "relay.example.net"
	v.Lookup = func(context.Context, string) ([]netip.Addr, error) {
		return []netip.Addr{netip.MustParseAddr("192.168.1.10")}, nil
	}
	if _, err := v.Addrs(context.Background()); !errors.Is(err, ErrRelayCert) {
		t.Fatalf("a home address was used as the relay: %v", err)
	}
}

func TestControlViaFlag(t *testing.T) {
	dir := t.TempDir()
	base := []string{"--login-server", "https://control.onemind.internal:8444", "--state-dir", dir}
	c, err := ParseArgs(append(base, "--control-via", "Relay.Example.Org.", "--ca-file", filepath.Join(dir, "ca.pem")), &strings.Builder{})
	if err != nil || c.ControlVia != "relay.example.org" {
		t.Fatalf("%+v %v", c, err)
	}
	if _, err := ParseArgs(append(base, "--control-via", "relay.example.org"), &strings.Builder{}); err == nil {
		t.Fatal("--control-via without --ca-file accepted")
	}
	for _, bad := range []string{"192.168.1.10", "100.64.0.1", "127.0.0.1", "relay.local", "hub.onemind.internal", "relay", "relay.example.org:443", "-x"} {
		if _, err := CheckControlVia(bad); err == nil {
			t.Errorf("--control-via %q accepted", bad)
		}
	}
	if got, err := CheckControlVia("8.8.4.4"); err != nil || got != "8.8.4.4" {
		t.Fatalf("%q %v", got, err)
	}
}
