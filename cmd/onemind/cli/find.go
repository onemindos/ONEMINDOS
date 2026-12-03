// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"fmt"
	"net/http"

	"github.com/spf13/cobra"
)

func findCommands(a *App) []*cobra.Command {
	group := &cobra.Command{Use: "find", Short: "Find your paired devices on your box"}
	group.AddCommand(&cobra.Command{
		Use: "list", Short: "List your paired devices and last shared locations", Args: cobra.NoArgs,
		RunE: func(*cobra.Command, []string) error {
			var view map[string]any
			raw, err := getBoth(a, "/v1/find", &view)
			if err != nil {
				return explainDevices(err)
			}
			if a.G.JSON {
				return printRawJSON(a, raw)
			}
			var rows [][]string
			for _, item := range list(view["devices"]) {
				device := obj(item)
				location := "—"
				if loc := obj(device["location"]); loc != nil {
					location = fmt.Sprintf("%v, %v (%s)", loc["latitude"], loc["longitude"], str(loc["recorded_at"]))
				}
				rows = append(rows, []string{str(device["id"]), sanitize(str(device["label"])), dash(str(device["last_seen_at"])), location})
			}
			return table(a.Stdout, "ID\tDEVICE\tLAST SEEN\tLAST SHARED LOCATION", rows)
		},
	}, &cobra.Command{
		Use: "ring DEVICE_ID", Short: "Request an owner-approved sound on a paired device", Args: cobra.ExactArgs(1),
		RunE: func(_ *cobra.Command, args []string) error {
			action, err := a.gwDoKeyed(http.MethodPost, "/v1/find/devices/"+pathID(args[0])+"/ring", freshKey(), nil)
			if err != nil {
				return explainDevices(err)
			}
			return a.printRequested("sound", action)
		},
	})
	return []*cobra.Command{group}
}
