// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"fmt"
	"io"
	"net/http"

	onemind "github.com/onemindos/onemindos/sdk/go"
	"github.com/spf13/cobra"
)

func callsCommand(a *App) *cobra.Command {
	group := &cobra.Command{Use: "calls", Short: "Check, start and end local voice and video calls"}
	group.AddCommand(&cobra.Command{
		Use: "status", Short: "Show whether the local call relay is configured", Args: cobra.NoArgs,
		RunE: func(*cobra.Command, []string) error {
			return a.read("/v1/calls?summary=true", func(w io.Writer, value any) error {
				if obj(value)["configured"] == true {
					_, err := fmt.Fprintln(w, "Local call relay configured.")
					return err
				}
				_, err := fmt.Fprintln(w, "Calls is not set up on this box.")
				return err
			})
		},
	})
	mode := "voice"
	dial := &cobra.Command{
		Use: "dial PERSON", Short: "Send a call invitation to a person on this box", Args: cobra.ExactArgs(1),
		RunE: func(cmd *cobra.Command, args []string) error {
			if mode != "voice" && mode != "video" {
				return usageErr(cmd, "--mode must be voice or video")
			}
			return a.signalCall(map[string]any{"action": "dial", "to": args[0], "mode": mode})
		},
	}
	dial.Flags().StringVar(&mode, "mode", "voice", "voice or video")
	group.AddCommand(dial)
	group.AddCommand(&cobra.Command{
		Use: "end CALL_ID", Short: "Hang up a call", Args: cobra.ExactArgs(1),
		RunE: func(_ *cobra.Command, args []string) error {
			return a.signalCall(map[string]any{"action": "end", "id": args[0]})
		},
	})
	return group
}

// signalCall sends one call signal (calls.signal). The key is random per run: a second run is a new signal.
func (a *App) signalCall(body map[string]any) error {
	value, err := a.gwDoKeyed(http.MethodPost, "/v1/calls", onemind.NewIdempotencyKey(), body)
	if err != nil {
		return err
	}
	return a.withJSONOrText(value, func(w io.Writer, value any) error {
		_, err := fmt.Fprintf(w, "Call %s sent.\n", str(body["action"]))
		return err
	})
}
