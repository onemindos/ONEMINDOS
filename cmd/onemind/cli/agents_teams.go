// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"fmt"
	"net/http"
	"net/url"

	"github.com/spf13/cobra"
)

// agentsTeams is `onemind agents teams` (MH-17): a controller agent, the team's scope ceiling, members that
// hold a subset of it, a daily budget per member. Everything is owner only. A new hire is a request
// (agent.team.hire) the owner approves in Approvals; the CLI only files it.
func agentsTeams(a *App) *cobra.Command {
	root := &cobra.Command{Use: "teams", Short: "Agent teams: controller, scope ceiling, members and budgets (owner only)"}
	show := func(teams []map[string]any) error {
		if a.G.JSON {
			return printJSON(a.Stdout, map[string]any{"teams": teams})
		}
		if len(teams) == 0 {
			fmt.Fprintln(a.Stdout, "No agent teams yet. Create one with `onemind agents teams set NAME --controller AGENT --scope SCOPE`.")
			return nil
		}
		for _, t := range teams {
			fmt.Fprintf(a.Stdout, "%s: led by %s, ceiling %s\n", sanitize(fmt.Sprint(t["name"])), sanitize(fmt.Sprint(t["controller"])), sanitize(joinAny(t["scopes"])))
			members, _ := t["members"].([]any)
			for _, m := range members {
				row, _ := m.(map[string]any)
				session := "no session"
				if s, ok := row["session"].(string); ok && s != "" {
					session = "session " + s
				}
				fmt.Fprintf(a.Stdout, "  %s (%s): %s, %v/%v requests today\n", sanitize(fmt.Sprint(row["id"])), sanitize(session),
					sanitize(joinAny(row["scopes"])), row["used_24h"], row["budget_per_day"])
			}
			pending, _ := t["pending_hires"].([]any)
			for _, p := range pending {
				row, _ := p.(map[string]any)
				fmt.Fprintf(a.Stdout, "  waiting for your approval: %s (request %s)\n", sanitize(fmt.Sprint(row["member"])), sanitize(fmt.Sprint(row["action_id"])))
			}
		}
		return nil
	}
	one := func(method, path string, body any) error {
		c, _, err := a.client()
		if err != nil {
			return err
		}
		var raw map[string]any
		if err := c.Do(bg(), method, path, body, &raw); err != nil {
			return err
		}
		if a.G.JSON {
			return printJSON(a.Stdout, raw)
		}
		return show([]map[string]any{raw})
	}

	list := &cobra.Command{Use: "list", Short: "Every team with its members and hires waiting (GET /v1/agents/teams)", Args: cobra.NoArgs,
		RunE: func(_ *cobra.Command, _ []string) error {
			c, _, err := a.client()
			if err != nil {
				return err
			}
			var out struct {
				Teams []map[string]any `json:"teams"`
			}
			if err := c.Do(bg(), http.MethodGet, "/v1/agents/teams", nil, &out); err != nil {
				return err
			}
			return show(out.Teams)
		}}
	var controller string
	var scopes []string
	set := &cobra.Command{Use: "set NAME", Short: "Create a team or change its controller and ceiling; a lower ceiling narrows members", Args: cobra.ExactArgs(1),
		RunE: func(cmd *cobra.Command, args []string) error {
			if controller == "" || len(scopes) == 0 {
				return usageErr(cmd, "give --controller and at least one --scope")
			}
			return one(http.MethodPut, fmt.Sprintf("/v1/agents/teams/%s", url.PathEscape(args[0])), map[string]any{"controller": controller, "scopes": scopes})
		}}
	set.Flags().StringVar(&controller, "controller", "", "the agent that leads the team")
	set.Flags().StringSliceVar(&scopes, "scope", nil, "a scope in the team ceiling (repeat or comma-separate)")
	del := &cobra.Command{Use: "delete NAME", Short: "Dissolve a team", Args: cobra.ExactArgs(1),
		RunE: func(_ *cobra.Command, args []string) error {
			c, _, err := a.client()
			if err != nil {
				return err
			}
			var raw map[string]any
			if err := c.Do(bg(), http.MethodDelete, fmt.Sprintf("/v1/agents/teams/%s", url.PathEscape(args[0])), nil, &raw); err != nil {
				return err
			}
			if a.G.JSON {
				return printJSON(a.Stdout, raw)
			}
			fmt.Fprintf(a.Stdout, "Team %s dissolved.\n", sanitize(args[0]))
			return nil
		}}
	var hireScopes []string
	var budget int
	var session string
	hire := &cobra.Command{Use: "hire TEAM AGENT", Short: "Request a member for a team (or new scopes for one); you approve it in Approvals", Args: cobra.ExactArgs(2),
		RunE: func(cmd *cobra.Command, args []string) error {
			if len(hireScopes) == 0 {
				return usageErr(cmd, "give at least one --scope, inside the team ceiling")
			}
			params := map[string]any{"team": args[0], "member": args[1], "scopes": hireScopes, "budget_per_day": budget}
			if session != "" {
				params["session"] = session
			}
			return a.fileAction("agent.team.hire", params, "", "Team hire")
		}}
	hire.Flags().StringSliceVar(&hireScopes, "scope", nil, "a scope for the member (a subset of the ceiling)")
	hire.Flags().IntVar(&budget, "budget", 100, "the member's requests per day")
	hire.Flags().StringVar(&session, "session", "", "the harness session the member runs in")
	var newBudget int
	bud := &cobra.Command{Use: "budget TEAM AGENT", Short: "Set a member's daily request budget", Args: cobra.ExactArgs(2),
		RunE: func(cmd *cobra.Command, args []string) error {
			if !cmd.Flags().Changed("budget") {
				return usageErr(cmd, "give --budget")
			}
			return one(http.MethodPut, fmt.Sprintf("/v1/agents/teams/%s/members/%s/budget", url.PathEscape(args[0]), url.PathEscape(args[1])), map[string]any{"budget_per_day": newBudget})
		}}
	bud.Flags().IntVar(&newBudget, "budget", 0, "requests per day")
	rm := &cobra.Command{Use: "remove TEAM AGENT", Short: "Take a member off a team", Args: cobra.ExactArgs(2),
		RunE: func(_ *cobra.Command, args []string) error {
			return one(http.MethodDelete, fmt.Sprintf("/v1/agents/teams/%s/members/%s", url.PathEscape(args[0]), url.PathEscape(args[1])), nil)
		}}
	root.AddCommand(list, set, del, hire, bud, rm)
	return root
}
