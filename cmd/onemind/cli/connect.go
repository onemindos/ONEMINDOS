// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"bufio"
	"crypto/aes"
	"crypto/cipher"
	"crypto/ecdh"
	"crypto/hkdf"
	"crypto/rand"
	"crypto/sha256"
	"encoding/base64"
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"strings"

	"github.com/spf13/cobra"
	"golang.org/x/term"
)

const connectorsPath = "/v1/connectors/"

func connectCommands(a *App) []*cobra.Command {
	root := &cobra.Command{Use: "connect", Short: "Import an external account into OneMind"}
	github := connectorCommand(a, "github", "GitHub", "Import issues from one GitHub repository", "fine-grained Issues read token", "repo", "repository in owner/repo form")
	github.AddCommand(githubBackupCommand(a))
	root.AddCommand(
		connectorCommand(a, "todoist", "Todoist", "Import active Todoist tasks", "API key", "", ""),
		github,
		connectorCommand(a, "google-drive", "Google Drive", "Copy app-authorized Google Drive files", "OAuth client secret", "client-id", "registered Google OAuth device client ID"),
		&cobra.Command{
			Use: "google-calendar", Short: "Show Google Calendar connection availability", Args: cobra.NoArgs,
			RunE: func(_ *cobra.Command, _ []string) error {
				out, err := a.gwDo("GET", connectorsPath+"google-calendar", nil)
				if err != nil {
					return err
				}
				return printConnector(a, "google-calendar", "Google Calendar", out)
			},
		},
	)
	return []*cobra.Command{root}
}

func githubBackupCommand(a *App) *cobra.Command {
	return &cobra.Command{
		Use: "backup [status|enable|disable]", Short: "Manage the scheduled private copy of GitHub issues and comments",
		ValidArgs: []string{"status", "enable", "disable"}, Args: cobra.MatchAll(cobra.MaximumNArgs(1), cobra.OnlyValidArgs),
		RunE: func(_ *cobra.Command, args []string) error {
			var out any
			var err error
			if len(args) == 0 || args[0] == "status" {
				out, err = a.gwDo("GET", "/v1/connectors/github/offline-backup", nil)
			} else {
				body := map[string]any{"enabled": args[0] == "enable"}
				if body["enabled"] == true {
					current, err := a.gwDo("GET", "/v1/connectors/github/offline-backup", nil)
					if err != nil {
						return err
					}
					body["repository"] = obj(current)["repository"]
				}
				out, err = a.gwDoKeyed("PUT", "/v1/connectors/github/offline-backup", freshKey(), body)
			}
			if err != nil {
				return err
			}
			if a.G.JSON {
				return printJSON(a.Stdout, out)
			}
			view := obj(out)
			if view["connected"] != true {
				_, err = fmt.Fprintln(a.Stdout, "Connect a GitHub repository first.")
				return err
			}
			_, err = fmt.Fprintf(a.Stdout, "GitHub Issues backup enabled: %t (%s)\n", view["enabled"] == true, sanitize(str(view["repository"])))
			if err != nil {
				return err
			}
			for _, detail := range []struct{ field, label string }{
				{"next_run_at", "Next run"}, {"last_success_at", "Last successful run"},
				{"snapshot_path", "Private Files copy"}, {"error", "Last error"},
			} {
				if value := str(view[detail.field]); value != "" {
					if _, err := fmt.Fprintf(a.Stdout, "%s: %s\n", detail.label, sanitize(value)); err != nil {
						return err
					}
				}
			}
			return nil
		},
	}
}

func connectorCommand(a *App, id, name, summary, credential, sourceFlag, sourceHelp string) *cobra.Command {
	var pipe, sync, status bool
	var source string
	cmd := &cobra.Command{
		Use: id, Short: summary, Args: cobra.NoArgs,
		RunE: func(cmd *cobra.Command, _ []string) error {
			var out any
			var err error
			switch {
			case status:
				out, err = a.gwDo("GET", "/v1/connectors/"+id, nil)
			case sync:
				out, err = a.gwDoKeyed("POST", "/v1/connectors/"+id+"/sync", freshKey(), nil)
			default:
				if sourceFlag != "" && source == "" {
					return usageErr(cmd, "--"+sourceFlag+" is required to connect "+name)
				}
				if pipe && a.G.TokenStdin {
					return usageErr(cmd, "--key-stdin cannot share stdin with --token-stdin")
				}
				public, err := a.gwDo("GET", "/v1/secrets/public-key", nil)
				if err != nil {
					return err
				}
				key, err := a.connectorKey(pipe, name, credential)
				if err != nil {
					return err
				}
				sealed, err := sealConnectorKey(obj(public), id, key)
				if err != nil {
					return err
				}
				body := map[string]any{"sealed": sealed}
				if source != "" {
					body["source"] = source
				}
				out, err = a.gwDoKeyed("POST", "/v1/connectors/"+id+"/start", freshKey(), body)
				if err != nil {
					return err
				}
			}
			if err != nil {
				return err
			}
			return printConnector(a, id, name, out)
		},
	}
	cmd.Flags().BoolVar(&pipe, "key-stdin", false, "read the provider credential from standard input")
	cmd.Flags().BoolVar(&sync, "sync", false, "finish authorization or import from the connected account")
	cmd.Flags().BoolVar(&status, "status", false, "show the connection and last successful import")
	cmd.MarkFlagsMutuallyExclusive("key-stdin", "sync", "status")
	if sourceFlag != "" {
		cmd.Flags().StringVar(&source, sourceFlag, "", sourceHelp)
		cmd.MarkFlagsMutuallyExclusive(sourceFlag, "sync")
		cmd.MarkFlagsMutuallyExclusive(sourceFlag, "status")
	}
	return cmd
}

func printConnector(a *App, id, name string, out any) error {
	if a.G.JSON {
		return printJSON(a.Stdout, out)
	}
	view := obj(out)
	if unavailable := str(view["unavailable_reason"]); unavailable != "" {
		_, err := fmt.Fprintln(a.Stdout, sanitize(unavailable))
		return err
	}
	if authorization := obj(view["authorization"]); len(authorization) > 0 {
		_, err := fmt.Fprintf(a.Stdout, "Open %s and enter %s. Run onemind connect %s --sync in %s seconds.\n",
			sanitize(str(authorization["verification_url"])), sanitize(str(authorization["user_code"])), id,
			jnum(authorization["retry_after_seconds"]))
		return err
	}
	if view["connected"] != true {
		_, err := fmt.Fprintf(a.Stdout, "%s is disconnected.\n", name)
		return err
	}
	last := obj(view["last"])
	if len(last) == 0 {
		_, err := fmt.Fprintf(a.Stdout, "%s is connected. Run onemind connect %s --sync to import.\n", name, id)
		return err
	}
	path := sanitize(str(last["snapshot_path"]))
	if id == "google-drive" {
		_, err := fmt.Fprintf(a.Stdout, "%s connected. %s files copied, %s skipped. Private Files copy: %s\n",
			name, jnum(last["files"]), jnum(last["skipped"]), path)
		return err
	}
	_, err := fmt.Fprintf(a.Stdout, "%s connected. %s new tasks. Private Files copy: %s\n", name, jnum(last["created"]), path)
	return err
}

func (a *App) connectorKey(pipe bool, provider, credential string) (string, error) {
	var key string
	if pipe {
		in := bufio.NewScanner(a.Stdin)
		in.Buffer(make([]byte, 4098), 4098)
		if !in.Scan() {
			return "", errors.New("could not read the provider credential")
		}
		key = strings.TrimSpace(in.Text())
	} else {
		tty, ok := a.Stdin.(*os.File)
		if !ok || !term.IsTerminal(int(tty.Fd())) {
			return "", errors.New("use a terminal or pass --key-stdin")
		}
		fmt.Fprintf(a.Stderr, "%s %s (input hidden): ", provider, credential)
		bytes, err := term.ReadPassword(int(tty.Fd()))
		fmt.Fprintln(a.Stderr)
		if err != nil {
			return "", err
		}
		key = strings.TrimSpace(string(bytes))
		clear(bytes)
	}
	if len(key) == 0 || len(key) > 4096 {
		return "", errors.New("the credential must contain 1 to 4096 characters")
	}
	return key, nil
}

// The existing onemind/app-secrets sealed input protocol (appsecrets/crypto.py).
func sealConnectorKey(public map[string]any, provider, key string) (map[string]string, error) {
	return sealSecret(public, "connector:"+provider, "connector", key)
}

// sealSecret seals {"values": {secret: {"api_key": key}}} to the box for the context
// onemind/app-secrets/<target>, so only this box can open it and only for that target.
func sealSecret(public map[string]any, target, secret, key string) (map[string]string, error) {
	return sealSecretValues(public, target, map[string]map[string]string{secret: {"api_key": key}})
}

func sealSecretValues(public map[string]any, target string, values map[string]map[string]string) (map[string]string, error) {
	base64url := base64.RawURLEncoding
	data, err := base64url.DecodeString(str(public["key"]))
	if err != nil {
		return nil, errors.New("invalid gateway sealing key")
	}
	curve := ecdh.X25519()
	box, err := curve.NewPublicKey(data)
	if err != nil {
		return nil, errors.New("invalid gateway sealing key")
	}
	ephemeral, err := curve.GenerateKey(rand.Reader)
	if err != nil {
		return nil, err
	}
	shared, err := ephemeral.ECDH(box)
	if err != nil {
		return nil, err
	}
	epk := ephemeral.PublicKey().Bytes()
	sym, err := hkdf.Key(sha256.New, shared, append(epk, data...), "onemind sealed-input v1", 32)
	if err != nil {
		return nil, err
	}
	block, err := aes.NewCipher(sym)
	if err != nil {
		return nil, err
	}
	gcm, err := cipher.NewGCM(block)
	if err != nil {
		return nil, err
	}
	nonce := make([]byte, gcm.NonceSize())
	if _, err := rand.Read(nonce); err != nil {
		return nil, err
	}
	cleartext, err := json.Marshal(map[string]any{"values": values})
	if err != nil {
		return nil, err
	}
	defer clear(cleartext)
	ct := gcm.Seal(nonce, nonce, cleartext, []byte("onemind/app-secrets/"+target))
	return map[string]string{"alg": "X25519-AES256GCM", "epk": base64url.EncodeToString(epk),
		"ct": base64url.EncodeToString(ct), "kid": str(public["key_id"])}, nil
}
