// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"fmt"
	"net/http"

	"github.com/spf13/cobra"
)

// Automatic app updates from the OneMind catalogue (core appstore/autoupdate.py, app pipeline step 4):
// `onemind apps autoupdate status|on|off`. On makes one standing approval through the owner's step-up (the
// gateway asks for it; an owner session completes it), limited to installed apps whose catalogue entry says
// auto: true. Off revokes it. Agents are refused by the gateway.

var autoUpdateReasons = map[string]string{
	"not_marked_auto":             "the catalogue does not mark it safe to update on its own",
	"not_in_the_signed_catalogue": "not from the signed OneMind catalogue",
	"tier_blocked":                "blocked until a person reviews it",
	"updated_with_the_os":         "updated with the OS",
}

func appsAutoUpdateCommand(a *App) *cobra.Command {
	root := &cobra.Command{
		Use:   "autoupdate",
		Short: "Update apps automatically from the OneMind catalogue (status | on | off)",
		Args:  cobra.NoArgs,
	}
	show := func(v any) error {
		if a.G.JSON {
			return printJSON(a.Stdout, v)
		}
		return printAutoUpdate(a, obj(v))
	}
	status := &cobra.Command{
		Use:   "status",
		Short: "Whether apps update by themselves, and which installed apps that covers (GET /v1/update-policy/auto-update)",
		Args:  cobra.NoArgs,
		RunE: func(*cobra.Command, []string) error {
			v, err := a.gwDo(http.MethodGet, "/v1/update-policy/auto-update", nil)
			if err != nil {
				return err
			}
			return show(v)
		},
	}
	set := func(on bool) *cobra.Command {
		use, short := "off", "Stop updating apps by themselves: revokes the standing approval (owner)"
		if on {
			use, short = "on", "Update the apps the catalogue marks auto: true without asking (owner; asks for your step-up)"
		}
		return &cobra.Command{
			Use:   use,
			Short: short,
			Args:  cobra.NoArgs,
			RunE: func(*cobra.Command, []string) error {
				v, err := a.gwDoKeyed(http.MethodPut, "/v1/update-policy/auto-update", freshKey(), map[string]any{"on": on})
				if err != nil {
					return err
				}
				return show(v)
			},
		}
	}
	root.AddCommand(status, set(true), set(false))
	return root
}

func printAutoUpdate(a *App, v map[string]any) error {
	state := "off"
	if v["on"] == true {
		state = "on"
		if v["forever"] == true {
			state += ", no end date"
		} else if v["expires_at"] != nil {
			state += " until " + sanitize(str(v["expires_at"]))
		}
		if v["policy_id"] != nil {
			state += " (standing approval " + sanitize(str(v["policy_id"])) + ")"
		}
	} else if v["state"] == "paused" {
		state = "paused: run `onemind apps autoupdate on` to confirm it"
	}
	fmt.Fprintf(a.Stdout, "Update apps automatically from the OneMind catalogue: %s\n", state)
	if w := obj(v["window"]); w != nil {
		fmt.Fprintf(a.Stdout, "Window: %s\n", sanitize(str(w["name"])))
	}
	for _, line := range list(v["text"]) {
		fmt.Fprintf(a.Stdout, "  - %s\n", sanitize(str(line)))
	}
	var rows [][]string
	for _, x := range list(v["apps"]) {
		m := obj(x)
		covered, why := "updates by itself", "-"
		if m["eligible"] != true {
			covered = "waits for you"
			why = str(m["reason"])
			if plain, ok := autoUpdateReasons[why]; ok {
				why = plain
			}
		}
		rows = append(rows, []string{sanitize(str(m["app_id"])), covered, sanitize(why)})
	}
	if len(rows) == 0 {
		fmt.Fprintln(a.Stdout, "No app is installed.")
		return nil
	}
	return table(a.Stdout, "APP\tUPDATES\tWHY", rows)
}
