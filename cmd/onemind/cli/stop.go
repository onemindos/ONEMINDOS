// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"errors"
	"fmt"
	"net/http"
	"strings"

	"github.com/spf13/cobra"

	onemind "github.com/onemindos/onemindos/sdk/go"
)

// stopCommands is `onemind stop` (C9): the owner's software Stop. `apply` holds a scope (everything,
// one category, a place, a node, or what one agent started) and prints what the hub confirmed and
// what it could not confirm. `resume` releases one Stop; the hub asks for identity verification
// first, which this command cannot give, so it points to the dashboard's Stop screen.
func stopCommands(a *App) []*cobra.Command {
	root := &cobra.Command{Use: "stop", Short: "Software Stop: hold agents, actions, apps or machines (owner only)"}
	const path = "/v1/stop"

	scopeText := func(row map[string]any) string {
		scope := obj(row["scope"])
		if id := str(scope["id"]); id != "" {
			return str(scope["kind"]) + ":" + id
		}
		return str(scope["kind"])
	}
	confirmed := func(row map[string]any) (int, int) {
		targets, _ := row["targets"].([]any)
		n := 0
		for _, t := range targets {
			if str(obj(t)["status"]) == "confirmed" {
				n++
			}
		}
		return n, len(targets)
	}
	show := func(row map[string]any) error {
		if a.G.JSON {
			return printJSON(a.Stdout, row)
		}
		if a.G.Quiet {
			fmt.Fprintln(a.Stdout, sanitize(str(row["id"])))
			return nil
		}
		state := "released"
		if on, _ := row["active"].(bool); on {
			state = "active"
		}
		n, total := confirmed(row)
		fmt.Fprintf(a.Stdout, "Stop %s: %s, %s, %s. %s. The hub confirmed %d of %d targets.\n", sanitize(str(row["id"])),
			sanitize(scopeText(row)), sanitize(str(row["level"])), sanitize(str(row["duration"])), state, n, total)
		targets, _ := row["targets"].([]any)
		rows := make([][]string, 0, len(targets))
		for _, t := range targets {
			o := obj(t)
			rows = append(rows, []string{str(o["kind"]), str(o["id"]), str(o["status"]), str(o["detail"])})
		}
		if len(rows) == 0 {
			return nil
		}
		return table(a.Stdout, "KIND\tTARGET\tSTATUS\tDETAIL", rows)
	}

	list := &cobra.Command{Use: "list", Short: "The Stops on this hub, newest first (GET " + path + ")", Args: cobra.NoArgs,
		RunE: func(*cobra.Command, []string) error {
			c, _, err := a.client()
			if err != nil {
				return err
			}
			var all []map[string]any
			if err := c.Do(bg(), http.MethodGet, "/v1/stop", nil, &all); err != nil {
				return err
			}
			if a.G.JSON {
				return printJSON(a.Stdout, all)
			}
			if len(all) == 0 {
				fmt.Fprintln(a.Stdout, "No Stop has been applied on this hub.")
				return nil
			}
			rows := make([][]string, 0, len(all))
			for _, row := range all {
				state := "released"
				if on, _ := row["active"].(bool); on {
					state = "active"
				}
				n, total := confirmed(row)
				rows = append(rows, []string{str(row["id"]), scopeText(row), str(row["level"]), str(row["duration"]), state,
					fmt.Sprintf("%d/%d", n, total)})
			}
			return table(a.Stdout, "ID\tSCOPE\tLEVEL\tDURATION\tSTATE\tCONFIRMED", rows)
		}}

	var scope, level, duration string
	var yes bool
	apply := &cobra.Command{Use: "apply", Short: "Apply a Stop now (POST " + path + "; owner only, audited)", Args: cobra.NoArgs,
		Example: "  onemind stop apply --scope everything\n  onemind stop apply --scope category:apps --for 1h",
		RunE: func(cmd *cobra.Command, _ []string) error {
			kind, id, _ := strings.Cut(scope, ":")
			kind = strings.ReplaceAll(kind, "-", "_")
			switch kind {
			case "everything":
				if id != "" {
					return usageErr(cmd, "--scope everything takes no id")
				}
			case "category", "place", "node", "started_by":
				if id == "" {
					return usageErr(cmd, "--scope "+kind+" needs an id, as in "+kind+":<id>")
				}
			default:
				return usageErr(cmd, "--scope is everything, category:<id>, place:<id>, node:<id> or started-by:<agent-id>")
			}
			body := map[string]any{"scope": map[string]any{"kind": kind}, "level": strings.ReplaceAll(level, "-", "_"),
				"duration": strings.ReplaceAll(duration, "-", "_")}
			if id != "" {
				body["scope"] = map[string]any{"kind": kind, "id": id}
			}
			if !yes {
				ok, err := a.confirm("Apply this Stop ("+scope+") now? Signed-out sessions and revoked tokens do not come back on resume.", "--yes")
				if err != nil || !ok {
					return err
				}
			}
			c, _, err := a.client()
			if err != nil {
				return err
			}
			var row map[string]any
			if err := c.DoIdempotent(bg(), http.MethodPost, "/v1/stop", freshKey(), body, &row); err != nil {
				return err
			}
			return show(row)
		}}
	apply.Flags().StringVar(&scope, "scope", "", "everything, category:<id>, place:<id>, node:<id> or started-by:<agent-id> (required)")
	apply.Flags().StringVar(&level, "level", "pause", "pause, freeze or safe-state")
	apply.Flags().StringVar(&duration, "for", "until-resumed", "15m, 1h or until-resumed")
	apply.Flags().BoolVar(&yes, "yes", false, "apply without asking")
	_ = apply.MarkFlagRequired("scope")

	resume := &cobra.Command{Use: "resume <stop-id>", Short: "Release one Stop (DELETE " + path + "/<id>; owner only, audited)",
		Args: cobra.ExactArgs(1),
		RunE: func(_ *cobra.Command, args []string) error {
			c, _, err := a.client()
			if err != nil {
				return err
			}
			var row map[string]any
			if err := c.DoIdempotent(bg(), http.MethodDelete, "/v1/stop/"+pathID(args[0]), freshKey(), nil, &row); err != nil {
				var ge *onemind.Error
				if errors.As(err, &ge) && ge.Reason == "step_up_required" {
					return exitWith(ExitUsage, "usage", "releasing a Stop needs identity verification: open Stop in the dashboard and resume it there")
				}
				return err
			}
			return show(row)
		}}

	root.AddCommand(list, apply, resume)
	return []*cobra.Command{root}
}
