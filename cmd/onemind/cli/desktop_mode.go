// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"errors"
	"fmt"
	"net/http"
	"strings"

	onemind "github.com/onemindos/onemindos/sdk/go"
	"github.com/spf13/cobra"
)

func desktopModeCommand(a *App) *cobra.Command {
	var yes bool
	cmd := &cobra.Command{
		Use:   "mode [calm|focus|away|night|ops|omni|end-omni]",
		Short: "Read or set the hub's desktop mode; Omni lasts 30 minutes",
		Args:  cobra.MaximumNArgs(1),
		RunE: func(cmd *cobra.Command, args []string) error {
			var mode string
			if len(args) == 1 {
				mode = strings.ToLower(args[0])
				switch mode {
				case "calm", "focus", "away", "night", "ops", "end-omni":
				case "omni":
					if !yes {
						ok, err := a.confirm("Activate Omni mode for 30 minutes?", "--yes")
						if err != nil || !ok {
							return err
						}
					}
				default:
					return usageErr(cmd, "unknown desktop mode")
				}
			}
			var state map[string]any
			client, _, err := a.client()
			if err != nil {
				return err
			}
			if mode == "" {
				err = client.Do(bg(), http.MethodGet, "/v1/instance/mode", nil, &state)
			} else {
				err = client.Do(bg(), http.MethodPut, "/v1/instance/mode", map[string]string{"mode": mode}, &state)
			}
			if err != nil {
				var step *onemind.Error
				if errors.As(err, &step) && step.Reason == "step_up_required" {
					return exitWith(ExitUsage, "usage", "activating Omni needs identity verification in the dashboard's Mode menu")
				}
				return err
			}
			if a.G.JSON {
				return printJSON(a.Stdout, state)
			}
			fmt.Fprintln(a.Stdout, sanitize(str(state["mode"])))
			if expires := str(state["expires_at"]); !a.G.Quiet && expires != "" {
				fmt.Fprintln(a.Stdout, "Expires:", sanitize(expires))
			}
			return nil
		},
	}
	cmd.Flags().BoolVar(&yes, "yes", false, "confirm Omni activation")
	return cmd
}
