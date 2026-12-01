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

func connectCommands(a *App) []*cobra.Command {
	root := &cobra.Command{Use: "connect", Short: "Import an external account into OneMind"}
	var pipe, sync, status bool
	cmd := &cobra.Command{
		Use: "todoist", Short: "Connect Todoist and import its active tasks", Args: cobra.NoArgs,
		RunE: func(cmd *cobra.Command, _ []string) error {
			var out any
			var err error
			switch {
			case status:
				out, err = a.gwDo("GET", "/v1/connectors/todoist", nil)
			case sync:
				out, err = a.gwDoKeyed("POST", "/v1/connectors/todoist/sync", freshKey(), nil)
			default:
				if pipe && a.G.TokenStdin {
					return usageErr(cmd, "--key-stdin cannot share stdin with --token-stdin")
				}
				public, err := a.gwDo("GET", "/v1/secrets/public-key", nil)
				if err != nil {
					return err
				}
				key, err := a.connectorKey(pipe)
				if err != nil {
					return err
				}
				sealed, err := sealConnectorKey(obj(public), "todoist", key)
				if err != nil {
					return err
				}
				out, err = a.gwDoKeyed("POST", "/v1/connectors/todoist/start", freshKey(), map[string]any{"sealed": sealed})
				if err != nil {
					return err
				}
			}
			if err != nil {
				return err
			}
			if a.G.JSON {
				return printJSON(a.Stdout, out)
			}
			view := obj(out)
			if view["connected"] != true {
				_, err = fmt.Fprintln(a.Stdout, "Todoist is disconnected.")
				return err
			}
			last := obj(view["last"])
			if len(last) == 0 {
				_, err = fmt.Fprintln(a.Stdout, "Todoist is connected. Run onemind connect todoist --sync to import.")
			} else {
				_, err = fmt.Fprintf(a.Stdout, "Todoist connected. %s new tasks. Private Files copy: %s\n",
					jnum(last["created"]), sanitize(str(last["snapshot_path"])))
			}
			return err
		},
	}
	cmd.Flags().BoolVar(&pipe, "key-stdin", false, "read one API key from standard input")
	cmd.Flags().BoolVar(&sync, "sync", false, "import from the connected account")
	cmd.Flags().BoolVar(&status, "status", false, "show the current connection and last successful import")
	cmd.MarkFlagsMutuallyExclusive("key-stdin", "sync", "status")
	root.AddCommand(cmd)
	return []*cobra.Command{root}
}

func (a *App) connectorKey(pipe bool) (string, error) {
	var key string
	if pipe {
		in := bufio.NewScanner(a.Stdin)
		in.Buffer(make([]byte, 4098), 4098)
		if !in.Scan() {
			return "", errors.New("could not read the API key")
		}
		key = strings.TrimSpace(in.Text())
	} else {
		tty, ok := a.Stdin.(*os.File)
		if !ok || !term.IsTerminal(int(tty.Fd())) {
			return "", errors.New("use a terminal or pass --key-stdin")
		}
		fmt.Fprint(a.Stderr, "Todoist API key (input hidden): ")
		bytes, err := term.ReadPassword(int(tty.Fd()))
		fmt.Fprintln(a.Stderr)
		if err != nil {
			return "", err
		}
		key = strings.TrimSpace(string(bytes))
		clear(bytes)
	}
	if len(key) == 0 || len(key) > 4096 {
		return "", errors.New("the API key must contain 1 to 4096 characters")
	}
	return key, nil
}

// The existing onemind/app-secrets sealed input protocol (appsecrets/crypto.py).
func sealConnectorKey(public map[string]any, provider, key string) (map[string]string, error) {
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
	cleartext, err := json.Marshal(map[string]any{"values": map[string]any{"connector": map[string]string{"api_key": key}}})
	if err != nil {
		return nil, err
	}
	defer clear(cleartext)
	ct := gcm.Seal(nonce, nonce, cleartext, []byte("onemind/app-secrets/connector:"+provider))
	return map[string]string{"alg": "X25519-AES256GCM", "epk": base64url.EncodeToString(epk),
		"ct": base64url.EncodeToString(ct), "kid": str(public["key_id"])}, nil
}
