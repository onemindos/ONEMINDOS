// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"fmt"
	"io"

	"github.com/spf13/cobra"
)

func nativeLibraryCommands(a *App) []*cobra.Command {
	var groups []*cobra.Command
	for _, kind := range []string{"media", "news", "library"} {
		group := &cobra.Command{Use: kind, Short: "Browse the locally installed " + kind + " engine"}
		group.AddCommand(&cobra.Command{
			Use: "list", Short: "List recent items", Args: cobra.NoArgs,
			RunE: func(*cobra.Command, []string) error {
				return a.read("/v1/native-library/"+kind, func(w io.Writer, data any) error {
					result := obj(data)
					if result["state"] != "ready" {
						_, err := fmt.Fprintf(w, "%s: %s\n", str(result["engine"]), str(result["state"]))
						return err
					}
					var rows [][]string
					for _, item := range list(result["items"]) {
						entry := obj(item)
						rows = append(rows, []string{sanitize(str(entry["title"])), sanitize(str(entry["detail"]))})
					}
					return table(w, "TITLE\tDETAIL", rows)
				})
			},
		})
		groups = append(groups, group)
	}
	return groups
}
