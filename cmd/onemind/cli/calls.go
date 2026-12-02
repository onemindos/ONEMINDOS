// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"fmt"
	"io"

	"github.com/spf13/cobra"
)

func callsCommand(a *App) *cobra.Command {
	group := &cobra.Command{Use: "calls", Short: "Check local voice and video call availability"}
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
	return group
}
