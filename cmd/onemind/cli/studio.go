// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"fmt"
	"io"

	"github.com/spf13/cobra"
)

func studioCommands(a *App) []*cobra.Command {
	root := &cobra.Command{Use: "studio", Short: "Check bundled custom app templates"}
	root.AddCommand(&cobra.Command{
		Use: "templates", Short: "List bundled templates and their pinned images", Args: cobra.NoArgs,
		RunE: func(*cobra.Command, []string) error {
			return a.read("/v1/studio/templates", func(w io.Writer, value any) error {
				var rows [][]string
				for _, row := range list(obj(value)["templates"]) {
					t := obj(row)
					rows = append(rows, []string{str(t["id"]), str(t["name"]), str(t["image"])})
				}
				return table(w, "ID\tNAME\tIMAGE", rows)
			})
		},
	})
	root.AddCommand(&cobra.Command{
		Use: "plan TEMPLATE APP_ID NAME", Short: "Check a template and save a custom app revision", Args: cobra.ExactArgs(3),
		RunE: func(_ *cobra.Command, args []string) error {
			value, err := a.gwDo("POST", "/v1/studio/plan", map[string]any{
				"template": args[0], "app_id": args[1], "name": args[2],
			})
			if err != nil {
				return err
			}
			plan := decodeInto[customPlan](obj(value))
			if a.G.JSON {
				if err := printJSON(a.Stdout, value); err != nil {
					return err
				}
			}
			if plan.Verdict != "ready" {
				for _, problem := range plan.Problems {
					fmt.Fprintln(a.Stderr, sanitize(problem))
				}
				return exitWith(ExitVerifyFailed, "validation_failed", "Studio template checks did not pass")
			}
			if !a.G.JSON {
				fmt.Fprintf(a.Stdout, "%s revision %d is ready. Request %s from the Market or onemind apps.\n",
					plan.AppID, plan.Revision, plan.ActionType)
			}
			return nil
		},
	})
	return []*cobra.Command{root}
}
