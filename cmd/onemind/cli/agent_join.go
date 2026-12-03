// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"crypto/sha256"
	"crypto/x509"
	"encoding/hex"
	"encoding/json"
	"encoding/pem"
	"errors"
	"fmt"
	"io"
	"net/http"
	"net/url"
	"os"
	"os/user"
	"path/filepath"
	"regexp"
	"strings"

	"github.com/nats-io/nkeys"
	"github.com/spf13/cobra"
)

// agentJoinCommands is `onemind agent join` (MH-7): the agent's side of the lobby (MH-6). It makes
// an NKEY seed (or reuses the one it made before), saves the box CA, writes a NATS CLI context that
// points at both, and prints the pairing code the owner types plus the two settings the stock
// Synadia nats-channel plugin reads: NATS_CONTEXT and SYNADIA_OWNER. The seed stays in the user's
// own config dir (mode 0600) and is never printed; only the public key and the code are.
func agentJoinCommands(a *App) []*cobra.Command {
	root := &cobra.Command{Use: "agent", Short: "Join this machine's AI agent to a OneMind hub"}
	var name, owner, natsURL, pin string
	join := &cobra.Command{
		Use:   "join",
		Short: "Make an agent key, trust the box CA, and print the pairing code and plugin settings",
		Args:  cobra.NoArgs,
		RunE: func(cmd *cobra.Command, _ []string) error {
			return a.agentJoin(cmd, name, owner, natsURL, pin)
		},
	}
	join.Flags().StringVar(&name, "name", "onemind", "name of the NATS context and key files (a-z, 0-9, dash)")
	join.Flags().StringVar(&owner, "owner", "", "SYNADIA_OWNER label (default: your user name)")
	join.Flags().StringVar(&natsURL, "nats-url", "", "the hub's NATS address (default: tls://<hub host>:4222)")
	join.Flags().StringVar(&pin, "pin", "", "box CA sha256 to require (from the pairing QR or `onemind tls show`)")
	root.AddCommand(join)
	return []*cobra.Command{root}
}

var (
	agentCtxNameRe = regexp.MustCompile(`^[a-z0-9][a-z0-9-]{0,31}$`)
	agentOwnerRe   = regexp.MustCompile(`^[A-Za-z0-9_-]{1,32}$`)
)

// AgentPairingCode is the code the hub shows for a waiting key. It must equal
// core/onemind_core/agent_lobby.py pairing_code: sha256("onemind-agent-lobby-v1\n"+key), first
// 40 bits as eight Crockford base32 characters.
func AgentPairingCode(pub string) string {
	const crockford = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
	sum := sha256.Sum256([]byte("onemind-agent-lobby-v1\n" + pub))
	var n uint64
	for _, b := range sum[:5] {
		n = n<<8 | uint64(b)
	}
	c := make([]byte, 8)
	for i := range c {
		c[i] = crockford[(n>>(35-5*uint(i)))&31]
	}
	return string(c[:4]) + "-" + string(c[4:])
}

// natsContextFile is the NATS CLI context (nats context save): the keys the nats tooling and the
// stock plugin read. It holds paths, never the seed itself.
type natsContextFile struct {
	Description string `json:"description"`
	URL         string `json:"url"`
	NKey        string `json:"nkey"`
	CA          string `json:"ca"`
}

func (a *App) agentJoin(cmd *cobra.Command, name, owner, natsURL, pin string) error {
	if !agentCtxNameRe.MatchString(name) {
		return usageErr(cmd, "--name is a-z, 0-9 and dashes, at most 32")
	}
	if owner == "" {
		owner = "agent"
		if u, err := user.Current(); err == nil {
			owner = regexp.MustCompile(`[^A-Za-z0-9_-]`).ReplaceAllString(u.Username, "-")
		}
	}
	if !agentOwnerRe.MatchString(owner) {
		if len(owner) > 32 {
			owner = owner[:32]
		}
		if !agentOwnerRe.MatchString(owner) {
			return usageErr(cmd, "--owner is letters, digits, - and _, at most 32")
		}
	}
	t, err := a.resolve()
	if err != nil {
		return err
	}
	hub, err := url.Parse(strings.TrimRight(t.hub, "/"))
	if err != nil || hub.Hostname() == "" {
		return exitWith(ExitUsage, "usage", "the hub address is not a URL")
	}
	if natsURL == "" {
		natsURL = "tls://" + hub.Hostname() + ":4222"
	}
	if u, err := url.Parse(natsURL); err != nil || (u.Scheme != "tls" && u.Scheme != "nats") || u.Host == "" {
		return usageErr(cmd, "--nats-url is tls://host:port (or nats://host:port)")
	}

	caPEM, fp, err := a.fetchBoxCA(hub.String(), pin)
	if err != nil {
		return err
	}

	cfgPath, err := configPath(a.G.ConfigFile)
	if err != nil {
		return err
	}
	cfgDir := filepath.Dir(cfgPath)
	agentDir := filepath.Join(cfgDir, "agents")
	if err := os.MkdirAll(agentDir, 0o700); err != nil {
		return err
	}
	seedPath := filepath.Join(agentDir, name+".nk")
	pub, created, err := ensureAgentSeed(seedPath)
	if err != nil {
		return err
	}
	caPath := filepath.Join(agentDir, name+"-ca.pem")
	if err := os.WriteFile(caPath, caPEM, 0o644); err != nil {
		return err
	}
	ctxDir := filepath.Join(filepath.Dir(cfgDir), "nats", "context")
	if err := os.MkdirAll(ctxDir, 0o700); err != nil {
		return err
	}
	ctxPath := filepath.Join(ctxDir, name+".json")
	raw, _ := json.MarshalIndent(natsContextFile{
		Description: "OneMind agent " + name, URL: natsURL, NKey: seedPath, CA: caPath,
	}, "", "  ")
	if err := writeFile0600(ctxPath, append(raw, '\n')); err != nil {
		return err
	}

	code := AgentPairingCode(pub)
	if a.G.JSON {
		return printJSON(a.Stdout, map[string]any{
			"schema": "onemind.cli.agent_join/v1", "public_key": pub, "pairing_code": code, "ca_sha256": fp,
			"nats_url": natsURL, "nats_context": name, "context_file": ctxPath, "synadia_owner": owner, "key_created": created,
		})
	}
	w := a.Stdout
	if created {
		fmt.Fprintf(w, "Made a new agent key; the seed is in %s (mode 0600, never printed).\n", seedPath)
	} else {
		fmt.Fprintf(w, "Reusing the agent key in %s.\n", seedPath)
	}
	fmt.Fprintf(w, "Box CA      sha256 %s (saved to %s)\n", fp, caPath)
	fmt.Fprintf(w, "NATS        %s, context %s\n", natsURL, ctxPath)
	fmt.Fprintf(w, "Public key  %s\n\n", pub)
	fmt.Fprintf(w, "Pairing code: %s\n\n", code)
	fmt.Fprintf(w, "Set these for the stock nats-channel plugin:\n  NATS_CONTEXT=%s\n  SYNADIA_OWNER=%s\n\n", name, owner)
	fmt.Fprintln(w, "Start the agent so it connects; it waits in the lobby for 15 minutes. The owner then runs:")
	fmt.Fprintf(w, "  onemind agents lobby approve %s --name %s\n", code, name)
	fmt.Fprintln(w, "Scopes still need the owner's approval (onemind agents join).")
	return nil
}

// fetchBoxCA downloads the public box CA (GET /v1/tls/ca.crt) and, with pin, requires its sha256.
func (a *App) fetchBoxCA(hub, pin string) ([]byte, string, error) {
	cl := &http.Client{Timeout: a.G.Timeout}
	resp, err := cl.Get(hub + "/v1/tls/ca.crt?format=pem")
	if err != nil {
		return nil, "", exitWith(ExitUnreachable, "network", sanitize(err.Error()))
	}
	defer resp.Body.Close()
	body, err := io.ReadAll(io.LimitReader(resp.Body, 1<<20))
	if err != nil {
		return nil, "", exitWith(ExitUnreachable, "network", sanitize(err.Error()))
	}
	if resp.StatusCode != http.StatusOK {
		return nil, "", exitWith(ExitError, "error", fmt.Sprintf("the box answered %d for its CA", resp.StatusCode))
	}
	blk, _ := pem.Decode(body)
	if blk == nil || blk.Type != "CERTIFICATE" {
		return nil, "", exitWith(ExitError, "unexpected_response", "the box did not send a PEM certificate")
	}
	if _, err := x509.ParseCertificate(blk.Bytes); err != nil {
		return nil, "", exitWith(ExitError, "unexpected_response", "the box did not send a certificate")
	}
	sum := sha256.Sum256(blk.Bytes)
	fp := hex.EncodeToString(sum[:])
	if pin != "" && !strings.EqualFold(strings.ReplaceAll(pin, ":", ""), fp) {
		return nil, "", exitWith(ExitError, "fingerprint_mismatch", "the CA's sha256 is "+fp+", not the pinned "+sanitize(pin)+": nothing saved")
	}
	return body, fp, nil
}

// ensureAgentSeed returns the public key of the seed at path, making the seed (0600, exclusive
// create) when there is none. An unreadable or invalid file is an error; it is never overwritten.
func ensureAgentSeed(path string) (pub string, created bool, err error) {
	if raw, rerr := os.ReadFile(path); rerr == nil {
		kp, perr := nkeys.FromSeed([]byte(strings.TrimSpace(string(raw))))
		if perr != nil {
			return "", false, fmt.Errorf("%s is not an NKEY seed; move it away or pick another --name", path)
		}
		defer kp.Wipe()
		pub, err = kp.PublicKey()
		return pub, false, err
	} else if !errors.Is(rerr, os.ErrNotExist) {
		return "", false, rerr
	}
	kp, err := nkeys.CreateUser()
	if err != nil {
		return "", false, err
	}
	defer kp.Wipe()
	seed, err := kp.Seed()
	if err != nil {
		return "", false, err
	}
	f, err := os.OpenFile(path, os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0o600)
	if err != nil {
		return "", false, err
	}
	if _, err = f.Write(append(seed, '\n')); err != nil {
		f.Close()
		return "", false, err
	}
	if err = f.Close(); err != nil {
		return "", false, err
	}
	pub, err = kp.PublicKey()
	return pub, true, err
}
