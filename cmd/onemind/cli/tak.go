// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"io"

	"github.com/spf13/cobra"
)

func takStatus(a *App) *cobra.Command {
	return &cobra.Command{
		Use:   "status",
		Short: "Read TAK services from the box's catalog",
		Args:  cobra.NoArgs,
		RunE: func(*cobra.Command, []string) error {
			raw, err := a.gwDo("GET", "/v1/apps", nil)
			if err != nil {
				return err
			}
			matches := make([]any, 0, 2)
			for _, row := range list(raw) {
				id := str(obj(row)["id"])
				if id == "tak-server" || id == "cloudtak" {
					matches = append(matches, row)
				}
			}
			return a.withJSONOrText(matches, func(w io.Writer, _ any) error {
				rows := make([][]string, 0, len(matches))
				for _, value := range matches {
					v := obj(value)
					rows = append(rows, []string{str(v["id"]), str(v["status"]), str(v["tier"])})
				}
				return table(w, "SERVICE\tSTATUS\tTIER", rows)
			})
		},
	}
}
