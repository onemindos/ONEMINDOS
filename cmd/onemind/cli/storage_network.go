// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"bytes"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"regexp"
	"strings"

	onemind "github.com/onemindos/onemindos/sdk/go"
	"github.com/spf13/cobra"
)

var (
	networkLocationID = regexp.MustCompile(`^net-[0-9a-f]{32}$`)
	networkGeneration = regexp.MustCompile(`^sha256:[0-9a-f]{64}$`)
	networkRequestKey = regexp.MustCompile(`^[A-Za-z0-9_-]{8,200}$`)
)

func storageNetworkCommand(a *App) *cobra.Command {
	group := &cobra.Command{Use: "network", Short: "Manage read-only network locations through the gateway (owner only)"}
	group.AddCommand(&cobra.Command{
		Use: "list", Short: "Show connector availability and the ID and generation of each location", Args: cobra.NoArgs,
		RunE: func(_ *cobra.Command, _ []string) error {
			if err := a.networkStorageClient(); err != nil {
				return err
			}
			return a.read("/v1/storage/network", func(w io.Writer, raw any) error {
				view := obj(raw)
				for _, p := range list(view["protocols"]) {
					protocol := obj(p)
					message := "available"
					if protocol["available"] != true {
						message = "unavailable"
						if detail := str(protocol["message"]); detail != "" {
							message += " — " + sanitize(detail)
						}
					}
					fmt.Fprintf(w, "%s: %s\n", sanitize(str(protocol["protocol"])), message)
				}
				var rows [][]string
				for _, l := range list(view["locations"]) {
					m := obj(l)
					rows = append(rows, []string{str(m["id"]), str(m["generation"]), str(m["protocol"]),
						str(m["host"]), str(m["share"]), str(m["state"])})
				}
				return table(w, "ID\tGENERATION\tPROTOCOL\tHOST\tSHARE\tSTATE", rows)
			})
		},
	}, storageNetworkConnect(a), storageNetworkDisconnect(a))
	return group
}

// Use the normal gateway client with certificate verification and no redirects. Apply the same
// transport requirement as account commands before any owner request or retrieval of a sealing key.
func (a *App) networkStorageClient() error {
	client := a.gw
	if client == nil {
		var err error
		client, _, err = a.client()
		if err != nil {
			return err
		}
	}
	if _, err := secureAccountHub(client.BaseURL()); err != nil {
		return exitWith(ExitUsage, "usage", "network locations need an HTTPS hub URL or a loopback HTTP URL")
	}
	a.gw = client
	return nil
}

func storageNetworkConnect(a *App) *cobra.Command {
	var key string
	var smbStdin bool
	cmd := &cobra.Command{
		Use: "connect PROTOCOL HOST SHARE --idempotency-key KEY [--smb-credentials-stdin]", Args: cobra.ExactArgs(3),
		Short: "Request a read-only SMB or NFS connection for an owner to approve",
		Long: "Request a read-only connection. Use smb with a share name or nfs with an absolute export path.\n" +
			"The gateway must report the protocol available. Review the exact target in dashboard Approvals and approve with your passkey.\n" +
			"Use a new opaque key for each new request. Repeat it with the same target and sign-in to retry the same request.",
		RunE: func(cmd *cobra.Command, args []string) error {
			protocol, host, share := args[0], args[1], args[2]
			if protocol != "smb" && protocol != "nfs" {
				return usageErr(cmd, "PROTOCOL must be smb or nfs")
			}
			if strings.TrimSpace(host) == "" || strings.TrimSpace(share) == "" {
				return usageErr(cmd, "HOST and SHARE are required")
			}
			if !networkRequestKey.MatchString(key) {
				return usageErr(cmd, "--idempotency-key needs 8 to 200 letters, digits, hyphens or underscores")
			}
			if smbStdin && (protocol != "smb" || a.G.TokenStdin || a.Interactive()) {
				return usageErr(cmd, "--smb-credentials-stdin needs piped input for SMB and cannot be used with --token-stdin")
			}
			if err := a.networkStorageClient(); err != nil {
				return err
			}
			raw, err := a.gwDo(http.MethodGet, "/v1/storage/network", nil)
			if err != nil {
				return err
			}
			if err := networkProtocolAvailable(obj(raw), protocol); err != nil {
				return err
			}
			body := map[string]any{"protocol": protocol, "host": host, "share": share}
			if protocol == "smb" {
				if !smbStdin {
					return usageErr(cmd, "SMB needs --smb-credentials-stdin")
				}
				public, err := a.gwDo(http.MethodGet, "/v1/secrets/public-key", nil)
				if err != nil {
					return err
				}
				sealed, err := sealNetworkSMB(a.Stdin, obj(public))
				if err != nil {
					return err
				}
				body["sealed"] = sealed
			}
			action, err := a.gwDoKeyed(http.MethodPost, "/v1/storage/network", key, body)
			if err != nil {
				if onemind.Code(err) == "policy_refused" {
					return exitWith(ExitRefused, "policy_refused", err.Error())
				}
				if onemind.Code(err) == "network" || onemind.Code(err) == "unexpected_response" {
					return fmt.Errorf("the gateway did not confirm filing; retry with the same target, sign-in and idempotency key: %w", err)
				}
				return err
			}
			m := obj(action)
			id, state := str(m["id"]), str(m["state"])
			if m["type"] != "storage.network.connect" || id == "" || state == "" {
				return exitWith(ExitConflict, "conflict", "the gateway returned an invalid network connection request")
			}
			if a.G.JSON {
				if err := printJSON(a.Stdout, action); err != nil {
					return err
				}
			}
			if state != "awaiting_approval" {
				return exitWith(ExitConflict, "conflict", "request "+sanitize(id)+" has state "+sanitize(state)+"; check dashboard Approvals")
			}
			if a.G.JSON {
				return nil
			}
			if a.G.Quiet {
				_, err = fmt.Fprintln(a.Stdout, sanitize(id))
			} else {
				_, err = fmt.Fprintf(a.Stdout, "Request %s is waiting for approval. Review the exact NAS and share in dashboard Approvals, then approve with your passkey.\n", sanitize(id))
			}
			return err
		},
	}
	cmd.Flags().StringVar(&key, "idempotency-key", "", "opaque key for this request and exact retries")
	cmd.Flags().BoolVar(&smbStdin, "smb-credentials-stdin", false, `read piped SMB sign-in JSON with "user" and "password" fields`)
	return cmd
}

func networkProtocolAvailable(view map[string]any, protocol string) error {
	for _, p := range list(view["protocols"]) {
		m := obj(p)
		if m["protocol"] == protocol {
			if view["enabled"] == true && view["available"] == true && m["available"] == true {
				return nil
			}
			if message := str(m["message"]); message != "" {
				return exitWith(ExitRefused, "policy_refused", sanitize(message))
			}
			break
		}
	}
	return exitWith(ExitUnsupported, "unsupported", "the gateway does not report this network protocol available")
}

func sealNetworkSMB(r io.Reader, public map[string]any) (map[string]string, error) {
	if public["alg"] != "X25519" || public["sealed_alg"] != "X25519-AES256GCM" || str(public["key_id"]) == "" {
		return nil, exitWith(ExitVerifyFailed, "verify_failed", "the gateway did not provide a supported sealing key")
	}
	const maxInput = 4096
	raw, err := io.ReadAll(io.LimitReader(r, maxInput+1))
	defer clear(raw)
	var signIn struct {
		User     string `json:"user"`
		Password string `json:"password"`
	}
	dec := json.NewDecoder(bytes.NewReader(raw))
	dec.DisallowUnknownFields()
	if err != nil || len(raw) > maxInput || dec.Decode(&signIn) != nil || dec.Decode(new(any)) != io.EOF ||
		signIn.User == "" || signIn.Password == "" {
		return nil, exitWith(ExitUsage, "usage", "expected one SMB sign-in JSON object with user and password on stdin")
	}
	return sealSecretValues(public, "storage:network", map[string]map[string]string{
		"smb": {"user": signIn.User, "password": signIn.Password},
	})
}

func storageNetworkDisconnect(a *App) *cobra.Command {
	var generation string
	cmd := &cobra.Command{
		Use: "disconnect LOCATION_ID --generation GENERATION", Args: cobra.ExactArgs(1),
		Short: "Disconnect the exact location and generation shown by network list (owner only)",
		RunE: func(cmd *cobra.Command, args []string) error {
			id := args[0]
			if !networkLocationID.MatchString(id) || !networkGeneration.MatchString(generation) {
				return usageErr(cmd, "use the location ID and --generation displayed by onemind storage network list")
			}
			if err := a.networkStorageClient(); err != nil {
				return err
			}
			raw, err := a.gwDo(http.MethodPost, fmt.Sprintf("/v1/storage/network/%s/disconnect", id), map[string]string{"generation": generation})
			if err != nil {
				var response *onemind.Error
				serverError := errors.As(err, &response) && response.Status >= 500 && response.Status < 600
				if serverError || onemind.Code(err) == "network" || onemind.Code(err) == "unexpected_response" {
					return exitWith(ExitOutcomeUnknown, "outcome_unknown", "disconnect is unconfirmed; check onemind storage network list")
				}
				return err
			}
			m := obj(raw)
			if m["id"] != id || m["generation"] != generation || str(m["state"]) == "" {
				return exitWith(ExitOutcomeUnknown, "outcome_unknown", "the gateway did not confirm the requested location and generation")
			}
			if err := a.withJSONOrText(raw, func(w io.Writer, _ any) error {
				return kv(w, [][2]string{{"location", id}, {"state", sanitize(str(m["state"]))}, {"message", sanitize(str(m["message"]))}})
			}); err != nil {
				return err
			}
			if m["state"] != "disconnected" {
				return exitWith(ExitOutcomeUnknown, "outcome_unknown", "disconnect is unconfirmed; check onemind storage network list")
			}
			return nil
		},
	}
	cmd.Flags().StringVar(&generation, "generation", "", "exact generation shown by network list")
	return cmd
}
