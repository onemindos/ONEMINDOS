// SPDX-License-Identifier: Apache-2.0

package relay

// The relay link on NetworkManager boards (x86_64-efi, the Dell boxes, arm64-efi, rpi5, vm): the same Link,
// handed to NetworkManager's own WireGuard support (NetworkManager 1.16 and newer, in Debian 13 with no plugin)
// instead of systemd-networkd. Debian native first: no wg-quick, no extra daemon.
//
// NetworkManager has no PrivateKeyFile= like networkd, so its keyfile must hold the key itself. That keyfile is
// written straight to a file (never through nmcli arguments or the environment), 0600 root, in
// /run/NetworkManager/system-connections: a tmpfs NetworkManager reads at start, rebuilt at every boot from the
// link and key saved on /data. The key is "system-owned" (private-key-flags=0), so `nmcli connection show`
// prints it only with --show-secrets, which nothing here ever passes (nmArgsSafe, tested).

import (
	"errors"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"strings"
)

const (
	// DefaultNMDir is NetworkManager's runtime keyfile folder (read at start; tmpfs, so nothing persists there).
	DefaultNMDir = "/run/NetworkManager/system-connections"
	nmFileName   = LinkInterface + ".nmconnection"
)

// NMKeyfile is the NetworkManager keyfile for this side, the private key read from l.KeyFile. Only the link
// address is set (no default route, no DNS), and NetworkManager adds routes only for AllowedIPs, which
// Validate keeps off /0.
func (l Link) NMKeyfile() (string, error) {
	if err := l.Validate(); err != nil {
		return "", err
	}
	raw, err := os.ReadFile(l.KeyFile)
	if err != nil {
		return "", fmt.Errorf("the link's key file is missing (%v): run `onemindd relay link key`, then give the new public key to the other side", err)
	}
	priv := strings.TrimSpace(string(raw))
	if _, err := PublicKey(priv); err != nil {
		return "", err
	}
	var b strings.Builder
	fmt.Fprintf(&b, "# Written by onemindd relay link (NETWORKING.md §4.4). Do not edit: rendered from %s at every boot.\n", DefaultLinkPath)
	fmt.Fprintf(&b, "[connection]\nid=%s\ntype=wireguard\ninterface-name=%s\nautoconnect=true\nautoconnect-retries=0\n\n", LinkInterface, LinkInterface)
	fmt.Fprintf(&b, "[wireguard]\nprivate-key=%s\nprivate-key-flags=0\n", priv)
	if l.ListenPort > 0 {
		fmt.Fprintf(&b, "listen-port=%d\n", l.ListenPort)
	}
	fmt.Fprintf(&b, "\n[wireguard-peer.%s]\n", l.PeerKey)
	if l.Endpoint != "" {
		fmt.Fprintf(&b, "endpoint=%s\n", l.Endpoint)
	}
	fmt.Fprintf(&b, "allowed-ips=%s;\n", strings.Join(l.AllowedIPs, ";"))
	if l.Keepalive > 0 {
		fmt.Fprintf(&b, "persistent-keepalive=%d\n", l.Keepalive)
	}
	fmt.Fprintf(&b, "\n[ipv4]\nmethod=manual\naddress1=%s\nnever-default=true\nignore-auto-dns=true\n\n[ipv6]\nmethod=disabled\n", l.Address)
	return b.String(), nil
}

// RenderNM writes the keyfile into dir, 0600 (NetworkManager ignores a keyfile any wider). True when it changed.
func (l *Link) RenderNM(dir string) (bool, error) {
	body, err := l.NMKeyfile()
	if err != nil {
		return false, err
	}
	if err := os.MkdirAll(dir, 0o700); err != nil {
		return false, err
	}
	path := filepath.Join(dir, nmFileName)
	if old, err := os.ReadFile(path); err == nil && string(old) == body {
		return false, os.Chmod(path, 0o600)
	}
	return true, writeAtomic(path, []byte(body), 0o600)
}

// nmArgsSafe refuses any nmcli call that could print a secret. Every nmcli call here goes through nmcli().
func nmArgsSafe(args []string) error {
	for _, a := range args {
		switch a {
		case "-s", "--show-secrets", "-show-secrets", "--ask", "-a":
			return fmt.Errorf("nmcli %s is never used: it can print or prompt for the link's private key", a)
		}
	}
	return nil
}

func nmcli(args ...string) (string, error) {
	if err := nmArgsSafe(args); err != nil {
		return "", err
	}
	return runCmd("nmcli", args...)
}

// applyLinkNM renders the saved link for NetworkManager and brings it up when NetworkManager is running. At
// boot (onemind-relay-link-nm.service, before NetworkManager) it only writes the file: NetworkManager reads
// it when it starts and connects it (autoconnect).
func applyLinkNM(path, dir string, out io.Writer) error {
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
	changed, err := l.RenderNM(dir)
	if err != nil {
		return err
	}
	file := filepath.Join(dir, nmFileName)
	if _, err := nmcli("connection", "load", file); err != nil {
		fmt.Fprintf(out, "Rendered into %s; NetworkManager is not running yet and reads it when it starts.\n", dir)
		return nil
	}
	if changed {
		if _, err := nmcli("connection", "up", LinkInterface); err != nil {
			return errors.New("NetworkManager could not bring the relay link up; see `journalctl -u NetworkManager` and `onemindd relay status`")
		}
	}
	fmt.Fprintf(out, "Link %s handed to NetworkManager (%s).\n", LinkInterface, dir)
	return nil
}

// removeLinkNM takes the NetworkManager connection down and deletes its keyfile.
func removeLinkNM(dir string) {
	_, _ = nmcli("connection", "delete", LinkInterface)
	_ = os.Remove(filepath.Join(dir, nmFileName))
}

// isNetworkManager says whether this image board runs NetworkManager (os/rootfs Containerfile writes the file).
func isNetworkManager() bool {
	b, err := os.ReadFile(networkStackFile)
	return err == nil && strings.TrimSpace(string(b)) == "networkmanager"
}
