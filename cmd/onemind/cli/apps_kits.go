// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"fmt"
	"io"

	"github.com/spf13/cobra"
)

// appsKitsCommand lists the kits on the box's catalogue (Market 3.0 task 13). It only reads: a member is installed
// by its own `onemind apps install APP_ID`, or the whole kit under one approval with `onemind kits install KIT_ID`.
func appsKitsCommand(a *App) *cobra.Command {
	return &cobra.Command{
		Use:   "kits [KIT_ID]",
		Short: "List kits (named sets of apps) and each member's status and risk level",
		Args:  cobra.MaximumNArgs(1),
		RunE: func(_ *cobra.Command, args []string) error {
			path := "/v1/kits"
			if len(args) == 1 {
				path += "/" + pathID(args[0])
			}
			return a.read(path, func(w io.Writer, value any) error {
				kits := list(value)
				if len(args) == 1 {
					kits = []any{value}
				}
				rows := [][]string{}
				for _, k := range kits {
					kit := obj(k)
					for _, m := range list(kit["apps"]) {
						app := obj(m)
						state := "available"
						if app["in_catalog"] != true {
							state = "not in the catalogue"
						}
						rows = append(rows, []string{str(kit["id"]), str(app["id"]), optionalWord(app["optional"] == true),
							str(app["status"]), dash(str(app["risk"])), state})
					}
				}
				if len(rows) == 0 {
					_, err := fmt.Fprintln(w, "No kits on this box's catalogue.")
					return err
				}
				return table(w, "KIT\tAPP\tREQUIRED\tSTATUS\tRISK\tCATALOGUE", rows)
			})
		},
	}
}

func optionalWord(optional bool) string {
	if optional {
		return "optional"
	}
	return "yes"
}
