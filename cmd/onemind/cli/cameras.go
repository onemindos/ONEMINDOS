// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"io"
	"net/http"

	"github.com/spf13/cobra"
)

func camerasCommands(a *App) []*cobra.Command {
	root := &cobra.Command{Use: "cameras", Short: "Frigate camera portal status"}
	root.AddCommand(&cobra.Command{
		Use:   "status",
		Short: "Show whether the hub's Frigate engine is installed",
		Args:  cobra.NoArgs,
		RunE: func(*cobra.Command, []string) error {
			registry, err := a.gwDo(http.MethodGet, builtinRegistryPath, nil)
			if err != nil {
				return err
			}
			visible := false
			for _, entry := range list(registry) {
				if obj(entry)["id"] == "cameras" {
					visible = true
					break
				}
			}
			if !visible {
				return exitWith(ExitPermissionDenied, "permission_denied", "Cameras is unavailable for this account")
			}
			raw, err := a.gwDo(http.MethodGet, "/v1/apps", nil)
			if err != nil {
				return err
			}
			result := map[string]any{"engine": "frigate", "status": "unavailable"}
			for _, entry := range list(raw) {
				app := obj(entry)
				if app["id"] == "frigate" {
					result["status"] = app["status"]
					result["installed"] = app["installed"]
					result["market_blocked"] = app["tier"] == "blocked"
					break
				}
			}
			return a.withJSONOrText(result, func(w io.Writer, _ any) error {
				fields := [][2]string{{"Engine", "Frigate"}, {"Status", str(result["status"])}}
				if result["market_blocked"] == true && result["installed"] != true {
					fields = append(fields, [2]string{"Market", "Installation blocked"})
				}
				return kv(w, fields)
			})
		},
	})
	return []*cobra.Command{root}
}

func init() { groups = append(groups, camerasCommands) }
