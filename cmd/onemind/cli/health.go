// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"io"

	"github.com/spf13/cobra"
)

func healthNodes(a *App) *cobra.Command {
	return &cobra.Command{
		Use:   "nodes",
		Short: "Read per-node health from the hub's monitoring snapshot",
		Args:  cobra.NoArgs,
		RunE: func(*cobra.Command, []string) error {
			return a.read("/v1/usage", func(w io.Writer, body any) error {
				rows := make([][]string, 0)
				for _, value := range list(obj(body)["nodes"]) {
					n := obj(value)
					rows = append(rows, []string{str(n["node_id"]), dash(sanitize(str(n["hostname"]))),
						str(n["status"]), jnum(n["age_s"]), jnum(n["temp_c"])})
				}
				return table(w, "NODE\tNAME\tSTATUS\tAGE (S)\tTEMP (C)", rows)
			})
		},
	}
}
