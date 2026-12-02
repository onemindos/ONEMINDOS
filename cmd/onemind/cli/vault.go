// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"encoding/base64"
	"encoding/hex"
	"net/http"
	"strconv"
	"strings"

	"github.com/spf13/cobra"
)

func vaultCommands(a *App) []*cobra.Command {
	group := &cobra.Command{Use: "vault", Short: "List Vault credentials or request sealed additions and rotations"}
	group.AddCommand(&cobra.Command{
		Use: "list", Short: "List credential names and versions (owner only)", Args: cobra.NoArgs,
		RunE: func(*cobra.Command, []string) error {
			return a.getTable("/v1/vault/credentials", "NAME\tVERSION\tUPDATED", func(row map[string]any) []string {
				return []string{str(row["name"]), jnum(row["version"]), str(row["updated_at"])}
			})
		},
	}, vaultChange(a, false), vaultChange(a, true))
	return []*cobra.Command{group}
}

func vaultChange(a *App, rotating bool) *cobra.Command {
	var file, key string
	use, count := "add NAME", 1
	if rotating {
		use, count = "rotate NAME VERSION", 2
	}
	cmd := &cobra.Command{
		Use: use, Short: "File a sealed Vault request for owner approval", Args: cobra.ExactArgs(count),
		RunE: func(cmd *cobra.Command, args []string) error {
			expected := 0
			if rotating {
				version, err := strconv.Atoi(args[1])
				if err != nil || version < 1 || version > 2147483646 {
					return usageErr(cmd, "give the current version printed by onemind vault list")
				}
				expected = version
			}
			if file == "-" && a.G.TokenStdin {
				return usageErr(cmd, "--sealed-file - cannot share stdin with --token-stdin")
			}
			sealed, err := a.readJSONInput(cmd, file)
			if err != nil {
				return err
			}
			if !isVaultSealedInput(sealed) {
				return usageErr(cmd, "use a sealed envelope from onemind-secrets vault-seal NAME")
			}
			if key == "" {
				key = freshKey()
			}
			body := map[string]any{"name": args[0], "expected_version": expected, "sealed": sealed}
			action, err := a.gwDoKeyed(http.MethodPost, "/v1/vault/credentials", key, body)
			if err != nil {
				return err
			}
			return a.printRequested("Vault credential change", action)
		},
	}
	cmd.Flags().StringVar(&file, "sealed-file", "", "JSON from onemind-secrets vault-seal NAME, or - for standard input")
	cmd.Flags().StringVar(&key, "idempotency-key", "", "repeat this key to retry the same request")
	return cmd
}

func isVaultSealedInput(value map[string]any) bool {
	for key := range value {
		switch key {
		case "alg", "kid", "epk", "ct":
		default:
			return false
		}
	}
	if value["alg"] != "X25519-AES256GCM" {
		return false
	}
	if kid, exists := value["kid"]; exists {
		id, prefix := strings.CutPrefix(str(kid), "sk_")
		if raw, err := hex.DecodeString(id); !prefix || err != nil || len(raw) != 8 {
			return false
		}
	}
	pub, pubErr := base64.RawURLEncoding.DecodeString(str(value["epk"]))
	ct, ctErr := base64.RawURLEncoding.DecodeString(str(value["ct"]))
	return pubErr == nil && len(pub) == 32 && ctErr == nil && len(ct) >= 28 && len(ct) <= 64*1024
}
