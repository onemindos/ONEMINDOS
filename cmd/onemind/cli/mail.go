// SPDX-License-Identifier: Apache-2.0
package cli

import (
	"net/http"

	"github.com/spf13/cobra"
)

func mailCommands(a *App) []*cobra.Command {
	root := &cobra.Command{Use: "mail", Short: "Read and sync your private Mail inbox or request a send"}
	root.AddCommand(&cobra.Command{
		Use: "accounts", Short: "List your configured accounts", Args: cobra.NoArgs,
		RunE: func(*cobra.Command, []string) error {
			return a.getTable("/v1/mail/accounts", "ID\tADDRESS\tIMAP\tSMTP", func(r map[string]any) []string {
				return []string{str(r["account_id"]), str(r["address"]), str(r["imap_host"]), str(r["smtp_host"])}
			})
		},
	}, &cobra.Command{
		Use: "sync ACCOUNT_ID", Short: "Copy recent Inbox messages to this box", Args: cobra.ExactArgs(1),
		RunE: func(_ *cobra.Command, args []string) error {
			result, err := a.gwDoKeyed(http.MethodPost, "/v1/mail/sync", freshKey(), map[string]any{"account_id": args[0]})
			if err != nil {
				return err
			}
			row := obj(result)
			return a.printDone(result, "Copied %s message(s). Above the size limit: %s.",
				jnum(row["imported"]), jnum(row["skipped_large"]))
		},
	})
	records := builtinRecordsCommand(a, "mail")
	for _, cmd := range records.Commands() {
		if cmd.Name() == "create" || cmd.Name() == "update" || cmd.Name() == "delete" {
			records.RemoveCommand(cmd)
		}
	}
	root.AddCommand(records)
	var file string
	request := &cobra.Command{
		Use: "request", Short: "Request approval for a send, sharing change or sealed setup", Args: cobra.NoArgs,
		RunE: func(cmd *cobra.Command, _ []string) error {
			if file == "-" && a.G.TokenStdin {
				return usageErr(cmd, "--file - cannot share stdin with --token-stdin")
			}
			body, err := a.readJSONInput(cmd, file)
			if err != nil {
				return err
			}
			return a.requestWrite("Mail change", http.MethodPost, "/v1/mail/requests", body)
		},
	}
	request.Flags().StringVar(&file, "file", "", "JSON request file or - for standard input")
	root.AddCommand(request)
	return []*cobra.Command{root}
}

func init() { groups = append(groups, mailCommands) }
