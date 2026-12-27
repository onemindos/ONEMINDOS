// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"crypto/ecdsa"
	"crypto/elliptic"
	"crypto/rand"
	"crypto/sha256"
	"crypto/tls"
	"crypto/x509"
	"encoding/base64"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"mime"
	"net/http"
	"net/url"
	"os"
	"path/filepath"
	"regexp"
	"strings"

	onemind "github.com/onemindos/onemindos/sdk/go"
	"github.com/spf13/cobra"
)

// The contact's side of recovery (gateway permissions 25d/25e) and legacy (25f), F-01 and F-02 of the final
// review: a person who was invited to be someone's recovery contact or legacy contact accepts the invite,
// sees requests and claims, confirms or cancels, reads notices and can step down. Everything here is the
// contact's own: the key made at accept time and the contact token (omc_...) live in one 0600 file per role
// next to the CLI config, and that token reaches only the contact routes. The CLI never decides for the person:
// a vouch signs the number the person types from the owner's screen.
type contactCred struct {
	Hub       string `json:"hub"`
	ContactID string `json:"contact_id"`
	Token     string `json:"token"`
	Key       string `json:"key"` // PKCS#8 DER, base64url: a software key (key_kind "software")
}

var b64url = base64.RawURLEncoding

// contactAccept builds the accept body for an invite text: the box-signed payload names the invite id and the
// single-use nonce; the new key signs them (proof of possession, onemind-recovery-accept-v1).
func contactAccept(role, invite, label string) (id string, body map[string]any, keyDER []byte, err error) {
	parts := strings.Split(strings.TrimSpace(invite), ".")
	if len(parts) != 3 || parts[0] != "omri1" {
		return "", nil, nil, errors.New("this is not a OneMind invite (it starts with omri1.)")
	}
	raw, err := b64url.DecodeString(parts[1])
	var p struct {
		InviteID string `json:"invite_id"`
		Nonce    string `json:"nonce"`
		Role     string `json:"role"`
	}
	if err != nil || json.Unmarshal(raw, &p) != nil || p.InviteID == "" || p.Nonce == "" {
		return "", nil, nil, errors.New("the invite text is damaged; copy it again")
	}
	if p.Role != role {
		return "", nil, nil, fmt.Errorf("this invite is for a %s contact; use onemind %s contact accept", p.Role, p.Role)
	}
	key, err := ecdsa.GenerateKey(elliptic.P256(), rand.Reader)
	if err != nil {
		return "", nil, nil, err
	}
	spki, err := x509.MarshalPKIXPublicKey(&key.PublicKey)
	if err != nil {
		return "", nil, nil, err
	}
	keyDER, err = x509.MarshalPKCS8PrivateKey(key)
	if err != nil {
		return "", nil, nil, err
	}
	fp := sha256.Sum256(spki)
	nonce := sha256.Sum256([]byte("recovery-invite\n" + p.Nonce))
	proof, err := contactSign(keyDER, strings.Join([]string{"onemind-recovery-accept-v1", p.InviteID,
		hex.EncodeToString(nonce[:]), "sha256:" + hex.EncodeToString(fp[:])}, "\n"))
	if err != nil {
		return "", nil, nil, err
	}
	return p.InviteID, map[string]any{"invite": strings.TrimSpace(invite), "public_key": b64url.EncodeToString(spki),
		"key_kind": "software", "device_label": label, "proof": proof}, keyDER, nil
}

func contactSign(keyDER []byte, msg string) (string, error) {
	k, err := x509.ParsePKCS8PrivateKey(keyDER)
	key, ok := k.(*ecdsa.PrivateKey)
	if err != nil || !ok {
		return "", errors.New("the saved contact key is damaged")
	}
	sum := sha256.Sum256([]byte(msg))
	sig, err := ecdsa.SignASN1(rand.Reader, key, sum[:])
	return b64url.EncodeToString(sig), err
}

var contactRoleRe = regexp.MustCompile("^(recovery|legacy)$")

// contactCommands is `onemind <role> contact`, role "recovery" or "legacy".
func contactCommands(a *App, role string) *cobra.Command {
	legacy := role == "legacy"
	pick := func(rec, leg string) string {
		if legacy {
			return leg
		}
		return rec
	}
	file := func() (string, error) {
		p, err := configPath(a.G.ConfigFile)
		if err != nil || !contactRoleRe.MatchString(role) {
			return "", err
		}
		return filepath.Join(filepath.Dir(p), "contact", role+".json"), nil
	}
	// load returns a client that carries only the contact token, for the gateway that issued it.
	load := func() (*contactCred, func(method, path string, body, out any) error, error) {
		path, err := file()
		if err != nil {
			return nil, nil, err
		}
		raw, err := os.ReadFile(path)
		if errors.Is(err, os.ErrNotExist) {
			return nil, nil, exitWith(ExitNotFound, "not_found", "you are not a "+role+" contact on this computer: accept an invite first (onemind "+role+" contact accept <invite>)")
		}
		var cred contactCred
		if err != nil || json.Unmarshal(raw, &cred) != nil || cred.Token == "" {
			return nil, nil, exitWith(ExitUsage, "usage", "the saved contact file is damaged: "+path)
		}
		t, err := a.resolveHubOnly()
		if err != nil {
			return nil, nil, err
		}
		if strings.TrimRight(t.hub, "/") != cred.Hub {
			return nil, nil, exitWith(ExitUsage, "usage", "this contact belongs to a different gateway; select the gateway you accepted on")
		}
		t.token = cred.Token
		c, err := a.clientFor(t)
		if err != nil {
			return nil, nil, err
		}
		return &cred, func(method, p string, body, out any) error { return c.Do(bg(), method, p, body, out) }, nil
	}
	show := func(v any, pairs func(map[string]any) [][2]string) error {
		if a.G.JSON {
			return printJSON(a.Stdout, v)
		}
		return kv(a.Stdout, pairs(obj(v)))
	}
	root := &cobra.Command{Use: "contact", Short: "Be someone's " + role + " contact: accept an invite, see requests, confirm, step down"}

	var label string
	var household bool
	accept := &cobra.Command{Use: "accept <invite>", Short: "Accept an invite; the contact key stays on this computer", Args: cobra.ExactArgs(1),
		RunE: func(cmd *cobra.Command, args []string) error {
			path, err := file()
			if err != nil {
				return err
			}
			if _, err := os.Stat(path); err == nil {
				return usageErr(cmd, "this computer is already a "+role+" contact: step down first (onemind "+role+" contact resign)")
			}
			id, body, keyDER, err := contactAccept(role, args[0], label)
			if err != nil {
				return usageErr(cmd, err.Error())
			}
			t, err := a.resolve() // a household invite is accepted from that adult's own session; an outside one needs none
			if err != nil {
				return err
			}
			if !household {
				t.token = ""
			}
			c, err := a.clientFor(t)
			if err != nil {
				return err
			}
			var r map[string]any
			if err := c.Do(bg(), http.MethodPost, fmt.Sprintf(pick("/v1/recovery/invites/%s/accept", "/v1/legacy/invites/%s/accept"), url.PathEscape(id)), body, &r); err != nil {
				return err
			}
			one := obj(r["one_time"])
			if err := os.MkdirAll(filepath.Dir(path), 0o700); err != nil {
				return err
			}
			saved, _ := json.Marshal(contactCred{Hub: strings.TrimRight(t.hub, "/"), ContactID: str(r["contact_id"]),
				Token: str(one["contact_token"]), Key: b64url.EncodeToString(keyDER)})
			if err := writeFile0600(path, saved); err != nil {
				return err
			}
			if a.G.JSON {
				delete(r, "one_time")
				return printJSON(a.Stdout, r)
			}
			fmt.Fprintf(a.Stdout, "You are a %s contact for %s. You count from %s (the owner's cooling-off).\n", role,
				sanitize(str(r["owner_display_name"])), sanitize(str(r["usable_at"])))
			if k := str(one["access_key"]); k != "" {
				fmt.Fprintf(a.Stdout, "Your legacy access key (shown once; print it and keep it safe; it is not saved on this computer, and `claim` asks you for it):\n%s\n", sanitize(k))
			}
			return nil
		}}
	accept.Flags().StringVar(&label, "label", "", "a name for this computer")
	accept.Flags().BoolVar(&household, "household", false, "the invite is for an adult in the household: accept with your signed-in session")

	status := &cobra.Command{Use: "status", Short: "Who you are a contact for, and from when you count", Args: cobra.NoArgs,
		RunE: func(*cobra.Command, []string) error {
			_, do, err := load()
			if err != nil {
				return err
			}
			var r map[string]any
			if err := do(http.MethodGet, pick("/v1/recovery/contact", "/v1/legacy/contact"), nil, &r); err != nil {
				return err
			}
			return show(r, func(m map[string]any) [][2]string {
				return [][2]string{{"owner", sanitize(str(m["owner_display_name"]))}, {"state", str(m["state"])}, {"counts from", dash(str(m["usable_at"]))}}
			})
		}}
	notices := &cobra.Command{Use: "notices", Short: "What you are told about the owner's setup, recoveries and claims", Args: cobra.NoArgs,
		RunE: func(*cobra.Command, []string) error {
			_, do, err := load()
			if err != nil {
				return err
			}
			var rows []map[string]any
			if err := do(http.MethodGet, pick("/v1/recovery/contact/notices", "/v1/legacy/contact/notices"), nil, &rows); err != nil {
				return err
			}
			if a.G.JSON {
				return printJSON(a.Stdout, rows)
			}
			if len(rows) == 0 {
				fmt.Fprintln(a.Stdout, "No notices.")
				return nil
			}
			out := make([][]string, 0, len(rows))
			for _, r := range rows {
				out = append(out, []string{str(r["at"]), sanitize(str(r["event"]))})
			}
			return table(a.Stdout, "WHEN	EVENT", out)
		}}
	resign := &cobra.Command{Use: "resign", Short: "Stop being a contact; the owner is told and your token stops working", Args: cobra.NoArgs,
		RunE: func(*cobra.Command, []string) error {
			_, do, err := load()
			if err != nil {
				return err
			}
			var r map[string]any
			if err := do(http.MethodPost, pick("/v1/recovery/contact/resign", "/v1/legacy/contact/resign"), nil, &r); err != nil {
				return err
			}
			if path, err := file(); err == nil {
				_ = os.Remove(path)
			}
			return show(r, func(m map[string]any) [][2]string { return [][2]string{{"state", str(m["state"])}} })
		}}
	root.AddCommand(accept, status, notices, resign)

	if !legacy {
		requests := &cobra.Command{Use: "requests", Short: "Recoveries of your owner waiting for you", Args: cobra.NoArgs,
			RunE: func(*cobra.Command, []string) error {
				_, do, err := load()
				if err != nil {
					return err
				}
				var rows []map[string]any
				if err := do(http.MethodGet, "/v1/recovery/requests", nil, &rows); err != nil {
					return err
				}
				if a.G.JSON {
					return printJSON(a.Stdout, rows)
				}
				if len(rows) == 0 {
					fmt.Fprintln(a.Stdout, "No recovery is waiting for you.")
					return nil
				}
				out := make([][]string, 0, len(rows))
				for _, r := range rows {
					ch, _ := json.Marshal(r["choices"])
					out = append(out, []string{str(r["id"]), sanitize(str(r["owner_display_name"])), str(r["state"]), dash(str(r["expires_at"])), string(ch)})
				}
				fmt.Fprintln(a.Stdout, "Call your owner. Pick the number shown on THEIR screen: onemind recovery contact vouch <id> <number>. If it is not them, cancel.")
				return table(a.Stdout, "ID	OWNER	STATE	EXPIRES	CHOICES", out)
			}}
		vouch := &cobra.Command{Use: "vouch <request-id> <number>", Short: "Confirm it is really your owner: the 2 digits on their screen, signed with your key", Args: cobra.ExactArgs(2),
			RunE: func(cmd *cobra.Command, args []string) error {
				if !regexp.MustCompile("^[0-9]{2}$").MatchString(args[1]) {
					return usageErr(cmd, "the number is the 2 digits shown on your owner's screen")
				}
				cred, do, err := load()
				if err != nil {
					return err
				}
				var rows []map[string]any
				if err := do(http.MethodGet, "/v1/recovery/requests", nil, &rows); err != nil {
					return err
				}
				challenge, found := "", false
				for _, r := range rows {
					if str(r["id"]) == args[0] {
						challenge, found = str(r["challenge"]), true
					}
				}
				if !found || challenge == "" {
					return exitWith(ExitNotFound, "not_found", "no recovery "+args[0]+" is waiting for you")
				}
				keyDER, err := b64url.DecodeString(cred.Key)
				if err != nil {
					return exitWith(ExitUsage, "usage", "the saved contact key is damaged")
				}
				sig, err := contactSign(keyDER, strings.Join([]string{"onemind-recovery-vouch-v1", args[0], args[1], challenge}, "\n"))
				if err != nil {
					return err
				}
				var r map[string]any
				if err := do(http.MethodPost, "/v1/recovery/requests/"+url.PathEscape(args[0])+"/vouch", map[string]any{"picked": args[1], "signature": sig}, &r); err != nil {
					return err
				}
				return show(r, func(m map[string]any) [][2]string {
					return [][2]string{{"state", str(m["state"])}, {"can finish after", dash(str(m["not_before"]))}}
				})
			}}
		cancel := &cobra.Command{Use: "cancel <request-id>", Short: "Stop a recovery of your owner that you do not trust", Args: cobra.ExactArgs(1),
			RunE: func(_ *cobra.Command, args []string) error {
				_, do, err := load()
				if err != nil {
					return err
				}
				var r map[string]any
				if err := do(http.MethodPost, "/v1/recovery/requests/"+url.PathEscape(args[0])+"/cancel", nil, &r); err != nil {
					return err
				}
				return show(r, func(m map[string]any) [][2]string { return [][2]string{{"state", str(m["state"])}} })
			}}
		root.AddCommand(requests, vouch, cancel)
		return root
	}

	claims := &cobra.Command{Use: "claims", Short: "Your legacy claims", Args: cobra.NoArgs,
		RunE: func(*cobra.Command, []string) error {
			_, do, err := load()
			if err != nil {
				return err
			}
			var rows []map[string]any
			if err := do(http.MethodGet, "/v1/legacy/claims", nil, &rows); err != nil {
				return err
			}
			if a.G.JSON {
				return printJSON(a.Stdout, rows)
			}
			if len(rows) == 0 {
				fmt.Fprintln(a.Stdout, "No claims. File one with onemind legacy contact claim --certificate <file>.")
				return nil
			}
			out := make([][]string, 0, len(rows))
			for _, r := range rows {
				out = append(out, []string{str(r["id"]), str(r["state"]), str(r["ends_at"]), dash(str(r["access_until"]))})
			}
			return table(a.Stdout, "ID	STATE	CAN BE GRANTED AFTER	EXPORT OPEN UNTIL", out)
		}}
	var certFile, accessKey string
	claim := &cobra.Command{Use: "claim", Short: "Ask for legacy access: your access key and the death certificate (PDF, JPEG or PNG, at most 180 KiB)", Args: cobra.NoArgs,
		RunE: func(cmd *cobra.Command, _ []string) error {
			if certFile == "" {
				return usageErr(cmd, "--certificate <file> is the death certificate (PDF, JPEG or PNG)")
			}
			_, do, err := load()
			if err != nil {
				return err
			}
			if strings.TrimSpace(accessKey) == "" {
				return usageErr(cmd, "--access-key <key> is the legacy access key printed when you accepted; it is not saved on this computer")
			}
			data, err := os.ReadFile(certFile)
			if err != nil {
				return err
			}
			if len(data) > 180*1024 {
				return usageErr(cmd, "the certificate is larger than 180 KiB: send a smaller scan")
			}
			ctype := mime.TypeByExtension(strings.ToLower(filepath.Ext(certFile)))
			if ctype == "image/jpg" || (ctype == "" && strings.EqualFold(filepath.Ext(certFile), ".jpg")) {
				ctype = "image/jpeg"
			}
			var r map[string]any
			if err := do(http.MethodPost, "/v1/legacy/claims", map[string]any{"access_key": accessKey, "certificate_type": ctype,
				"certificate": base64.StdEncoding.EncodeToString(data)}, &r); err != nil {
				return err
			}
			return show(r, func(m map[string]any) [][2]string {
				return [][2]string{{"claim", str(m["id"])}, {"state", str(m["state"])}, {"can be granted after", str(m["ends_at"])}}
			})
		}}
	claim.Flags().StringVar(&certFile, "certificate", "", "the death certificate file")
	claim.Flags().StringVar(&accessKey, "access-key", "", "your legacy access key, as printed when you accepted (never saved)")
	confirm := &cobra.Command{Use: "confirm <claim-id>", Short: "Confirm another contact's claim as the second person", Args: cobra.ExactArgs(1),
		RunE: func(_ *cobra.Command, args []string) error {
			_, do, err := load()
			if err != nil {
				return err
			}
			var r map[string]any
			if err := do(http.MethodPost, "/v1/legacy/claims/"+url.PathEscape(args[0])+"/confirm", nil, &r); err != nil {
				return err
			}
			return show(r, func(m map[string]any) [][2]string { return [][2]string{{"state", str(m["state"])}} })
		}}
	var outFile string
	export := &cobra.Command{Use: "export", Short: "After a granted claim: list the read-only export, or save it with --out <file>", Args: cobra.NoArgs,
		RunE: func(*cobra.Command, []string) error {
			cred, do, err := load()
			if err != nil {
				return err
			}
			var m map[string]any
			if err := do(http.MethodGet, "/v1/legacy/export", nil, &m); err != nil {
				return err
			}
			if outFile == "" {
				if a.G.JSON {
					return printJSON(a.Stdout, m)
				}
				files, _ := m["files"].([]any)
				fmt.Fprintf(a.Stdout, "%d files, %v bytes, read only until %s. Save them with --out <file>.tar.\n", len(files), m["total_bytes"], dash(str(m["access_until"])))
				return nil
			}
			return contactDownload(cred, outFile, a.Stdout)
		}}
	export.Flags().StringVar(&outFile, "out", "", "save the export (a tar file) here")
	root.AddCommand(claims, claim, confirm, export)
	return root
}

// contactDownload streams the export tar to a new 0600 file. The SDK client decodes JSON only, so this is one plain
// GET with the contact token; it trusts the box CA in ONEMIND_GATEWAY_CA like the SDK does.
func contactDownload(cred *contactCred, out string, w io.Writer) error {
	tr := &http.Transport{TLSClientConfig: &tls.Config{MinVersion: tls.VersionTLS12}}
	if ca := strings.TrimSpace(os.Getenv("ONEMIND_GATEWAY_CA")); ca != "" {
		pool := x509.NewCertPool()
		if !pool.AppendCertsFromPEM([]byte(ca)) {
			return exitWith(ExitUsage, "usage", "ONEMIND_GATEWAY_CA holds no certificate")
		}
		tr.TLSClientConfig.RootCAs = pool
	}
	client := &http.Client{Transport: tr, CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }}
	req, err := http.NewRequestWithContext(bg(), http.MethodGet, cred.Hub+"/v1/legacy/export/download", nil)
	if err != nil {
		return err
	}
	req.Header.Set("Authorization", "Bearer "+cred.Token)
	req.Header.Set(onemind.ErrorsHeader, "2")
	resp, err := client.Do(req)
	if err != nil {
		return exitWith(ExitUnreachable, "network", "the download failed: "+err.Error())
	}
	defer resp.Body.Close()
	if resp.StatusCode != http.StatusOK {
		msg, _ := io.ReadAll(io.LimitReader(resp.Body, 2048))
		return exitWith(ExitRefused, "download_refused", fmt.Sprintf("the gateway answered %d: %s", resp.StatusCode, sanitize(string(msg))))
	}
	f, err := os.OpenFile(out, os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0o600)
	if err != nil {
		return err
	}
	n, err := io.Copy(f, resp.Body)
	if cerr := f.Close(); err == nil {
		err = cerr
	}
	if err != nil {
		_ = os.Remove(out)
		return err
	}
	fmt.Fprintf(w, "Saved %d bytes to %s.\n", n, out)
	return nil
}
