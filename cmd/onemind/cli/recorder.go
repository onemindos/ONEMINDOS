// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"fmt"
	"io"
	"net/http"

	"github.com/spf13/cobra"
)

func recorderCommand(a *App) *cobra.Command {
	group := &cobra.Command{Use: "recorder", Short: "Save a recording from your Files to Notes"}
	group.AddCommand(&cobra.Command{
		Use:   "status",
		Short: "Show whether local transcription is configured",
		Args:  cobra.NoArgs,
		RunE: func(*cobra.Command, []string) error {
			return a.read("/v1/recorder", func(w io.Writer, value any) error {
				ready, _ := obj(value)["transcription_configured"].(bool)
				if ready {
					_, err := fmt.Fprintln(w, "Local transcription is configured.")
					return err
				}
				_, err := fmt.Fprintln(w, "Local transcription is not set up yet.")
				return err
			})
		},
	})
	group.AddCommand(&cobra.Command{
		Use:   "request JSON_FILE",
		Short: "Propose a Notes save for audio in your Home for owner approval",
		Args:  cobra.ExactArgs(1),
		RunE: func(cmd *cobra.Command, args []string) error {
			body, err := a.readJSONInput(cmd, args[0])
			if err != nil {
				return err
			}
			value, err := a.gwDoKeyed(http.MethodPost, "/v1/recorder?approval=true", freshKey(), body)
			if err != nil {
				return err
			}
			return a.withJSONOrText(value, func(w io.Writer, value any) error {
				_, err := fmt.Fprintf(w, "Awaiting owner approval: %s\n", str(obj(value)["action_id"]))
				return err
			})
		},
	})
	return group
}
