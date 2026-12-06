// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"errors"
	"fmt"
	"net/http"
	"net/url"
	"time"

	"github.com/spf13/cobra"

	onemind "github.com/onemindos/onemindos/sdk/go"
)

// Rolling back one app (core appstore/releases.py): `onemind apps releases APP` reads what the box kept, and
// `onemind apps rollback APP` files app.rollback, shows its plan and, for an owner, approves it in the same
// session. The OS and other apps are never touched.

func appsReleasesCommand(a *App) *cobra.Command {
	return &cobra.Command{
		Use:   "releases APP_ID",
		Short: "The app's kept releases and what a rollback returns to (GET /v1/apps/{app_id}/releases)",
		Args:  cobra.ExactArgs(1),
		RunE: func(_ *cobra.Command, args []string) error {
			c, _, err := a.client()
			if err != nil {
				return err
			}
			var v map[string]any
			if err := c.Do(bg(), http.MethodGet, "/v1/apps/"+url.PathEscape(args[0])+"/releases", nil, &v); err != nil {
				return err
			}
			if a.G.JSON {
				return printJSON(a.Stdout, v)
			}
			var rows [][]string
			for _, r := range list(v["releases"]) {
				m := obj(r)
				mark := ""
				if m["current"] == true {
					mark = "running"
				} else if m["rolled_back_at"] != nil {
					mark = "rolled back"
				}
				data := "-"
				if d := obj(m["data_snapshot"]); d != nil {
					data = "none: " + str(d["reason"])
					if d["available"] == true {
						data = "kept " + str(d["taken_at"])
					}
				}
				rows = append(rows, []string{str(m["revision"]), str(m["version"]), str(m["installed_by"]), str(m["recorded_at"]), data, dash(mark)})
			}
			if err := table(a.Stdout, "REVISION\tVERSION\tBY\tKEPT AT\tDATA BEFORE NEXT UPDATE\tSTATE", rows); err != nil {
				return err
			}
			if v["can_roll_back"] == true {
				to := obj(v["rollback_to"])
				dr := obj(v["data_rollback"])
				data := "code and settings only (" + str(dr["reason"]) + ")"
				if dr["available"] == true {
					data = "code and settings; data too with --restore-data"
				}
				fmt.Fprintf(a.Stdout, "Rollback returns to %s (revision %s): %s\n", str(to["version"]), str(to["revision"]), data)
			} else {
				fmt.Fprintf(a.Stdout, "No rollback: %s\n", str(v["reason"]))
			}
			auto := obj(v["auto_rollback"])
			fmt.Fprintf(a.Stdout, "After an update that stays unhealthy %s min: %s (onemind update policy set --after-update-unhealthy)\n",
				str(auto["unhealthy_minutes"]), str(auto["mode"]))
			return nil
		},
	}
}

func appsRollbackCommand(a *App) *cobra.Command {
	var noApprove, yes, restoreData bool
	var to int
	var wait time.Duration
	cmd := &cobra.Command{
		Use:   "rollback APP_ID",
		Short: "Return one app to its previous release, then approve it (owners); --restore-data also brings back its pre-update data",
		Args:  cobra.ExactArgs(1),
		RunE: func(cmd *cobra.Command, args []string) error {
			waitSet := cmd.Flags().Changed("wait")
			if !noApprove && !yes && !a.Interactive() {
				return exitWith(ExitUsage, "usage", "stdin is not a terminal: pass --no-approve to only file the request (or --yes to approve it as the owner)")
			}
			c, _, err := a.client()
			if err != nil {
				return err
			}
			params := map[string]any{"app_id": args[0]}
			if to > 0 {
				params["to_revision"] = to
			}
			if restoreData {
				params["restore_data"] = true
			}
			var plan map[string]any
			if err := c.Do(bg(), http.MethodPost, "/v1/plans", map[string]any{"type": onemind.ActionAppRollback, "params": params}, &plan); err != nil {
				return err
			}
			if plan["policy_verdict"] != "needs_approval" {
				return exitWith(ExitConflict, "stale_precondition", "the box refuses this rollback: "+str(plan["reason"]))
			}
			act, err := c.Actions.Request(bg(), onemind.ActionRequest{Type: onemind.ActionAppRollback, AppID: args[0],
				ToRevision: to, RestoreData: restoreData})
			if err != nil {
				return err
			}
			if !a.G.JSON {
				p := obj(plan["plan"])
				fmt.Fprintf(a.Stdout, "Requested action %s  %s %s (risk %s)\n", act.Id, onemind.ActionAppRollback, args[0], str(plan["risk"]))
				fmt.Fprintln(a.Stdout, str(p["summary"]))
				for _, w := range list(p["warnings"]) {
					fmt.Fprintf(a.Stdout, "  - %s\n", str(w))
				}
			}
			if noApprove {
				if waitSet {
					return a.waitAction(c, act.Id, wait)
				}
				if a.G.JSON {
					return printJSON(a.Stdout, act)
				}
				fmt.Fprintf(a.Stdout, "Waiting for an owner: onemind actions approve %s\n", act.Id)
				return nil
			}
			ok := yes
			if !ok {
				if ok, err = a.confirm("Approve the rollback?", "--yes"); err != nil {
					return err
				}
			}
			if !ok {
				return exitWith(ExitPending, "pending", fmt.Sprintf("left waiting for approval: onemind actions approve %s", act.Id))
			}
			if _, err := a.approveOrConfirmLicence(c, act, onemind.ApproveConfirmations{}, yes, nil); err != nil {
				if errors.Is(err, onemind.ErrPermissionDenied) {
					return exitWith(ExitPermissionDenied, "permission_denied",
						fmt.Sprintf("requested %s, but this principal may not approve; an owner runs: onemind actions approve %s", act.Id, act.Id))
				}
				return err
			}
			if !waitSet {
				wait = 10 * time.Minute
			}
			return a.waitAction(c, act.Id, wait)
		},
	}
	cmd.Flags().IntVar(&to, "to", 0, "REVISION: the kept release to return to (see onemind apps releases); default the one before the running release")
	cmd.Flags().BoolVar(&restoreData, "restore-data", false, "also put back the app's data from just before the update (the current data is kept as a snapshot)")
	cmd.Flags().BoolVar(&noApprove, "no-approve", false, "only file the request (scripts, agents, non-owners)")
	cmd.Flags().BoolVar(&yes, "yes", false, "approve without asking (owner)")
	cmd.Flags().DurationVar(&wait, "wait", 10*time.Minute, "wait for the outcome (default 10m)")
	cmd.Flags().Lookup("wait").NoOptDefVal = "10m"
	return cmd
}
