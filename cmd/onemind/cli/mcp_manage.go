// SPDX-License-Identifier: Apache-2.0

package cli

// OneMCP owner commands under `onemind mcp` (founder app list 2026-12-06): the box's MCP server as the owner sees it
// (GET /v1/mcp/overview), the per-tool switches and the audit of agents' calls (GET /v1/mcp/calls). These run with
// the owner's context, not an agent token. Switching a tool off is immediate; switching it on only FILES
// mcp.tool.enable, which an owner approves. No agent can reach these routes.

import (
	"fmt"
	"io"
	"net/http"
	"net/url"
	"strconv"
	"strings"
	"time"

	"github.com/spf13/cobra"
)

func mcpManageCommands(a *App) []*cobra.Command {
	tools := &cobra.Command{
		Use: "tools", Short: "Every tool the box's MCP server can serve, with its scope and switch (owner)", Args: cobra.NoArgs,
		RunE: func(*cobra.Command, []string) error {
			return a.read("/v1/mcp/overview", func(w io.Writer, v any) error {
				var rows [][]string
				for _, x := range list(obj(v)["tools"]) {
					t := obj(x)
					state := "on"
					if t["enabled"] != true {
						state = "off"
					} else if t["available"] != true {
						state = "app off"
					}
					src := str(t["source"])
					if app := str(t["app_id"]); app != "" {
						src += ":" + app
					}
					rows = append(rows, []string{str(t["name"]), src, str(t["effect"]), str(t["scope"]), state})
				}
				return table(w, "TOOL\tSOURCE\tEFFECT\tSCOPE\tSTATE", rows)
			})
		},
	}
	agents := &cobra.Command{
		Use: "agents", Short: "Every agent credential that reaches /mcp and the tools its scopes show it (owner)", Args: cobra.NoArgs,
		RunE: func(*cobra.Command, []string) error {
			return a.read("/v1/mcp/overview", func(w io.Writer, v any) error {
				o := obj(v)
				var rows [][]string
				for _, x := range list(o["agents"]) {
					g := obj(x)
					var names []string
					for _, t := range list(g["tools"]) {
						names = append(names, str(t))
					}
					rows = append(rows, []string{sanitize(str(g["id"])), str(g["source"]), strconv.Itoa(len(names)), dash(strings.Join(names, ","))})
				}
				if err := table(w, "AGENT\tSOURCE\tTOOLS\tNAMES", rows); err != nil {
					return err
				}
				if o["kill_switch"] == true {
					fmt.Fprintln(w, "\nThe agent stop switch is ON: every agent is refused (onemind stop).")
				}
				return nil
			})
		},
	}
	var agent string
	var limit int
	calls := &cobra.Command{
		Use: "calls", Short: "Agents' MCP calls, newest first: tool and outcome, never arguments (owner)", Args: cobra.NoArgs,
		RunE: func(*cobra.Command, []string) error {
			q := url.Values{"limit": {strconv.Itoa(limit)}}
			if agent != "" {
				q.Set("agent", agent)
			}
			return a.read("/v1/mcp/calls?"+q.Encode(), func(w io.Writer, v any) error {
				var rows [][]string
				for _, x := range list(v) {
					c := obj(x)
					rows = append(rows, []string{str(c["seq"]), dash(str(c["ts"])), dash(sanitize(str(c["agent"]))), str(c["event"]), dash(sanitize(str(c["tool"]))), dash(str(c["outcome"]))})
				}
				return table(w, "SEQ\tTIME\tAGENT\tEVENT\tTOOL\tOUTCOME", rows)
			})
		},
	}
	calls.Flags().StringVar(&agent, "agent", "", "only this agent's calls, e.g. hermes or agent:claude")
	calls.Flags().IntVar(&limit, "limit", 50, "how many (1-500)")
	tool := &cobra.Command{Use: "tool", Short: "Switch one MCP tool off now, or ask to switch it on (an owner approves)"}
	tool.AddCommand(&cobra.Command{
		Use: "off TOOL", Short: "Switch a tool off for every agent, at once (POST /v1/mcp/tools/{tool}/disable)", Args: cobra.ExactArgs(1),
		RunE: func(_ *cobra.Command, args []string) error {
			v, err := a.gwDo(http.MethodPost, "/v1/mcp/tools/"+url.PathEscape(args[0])+"/disable", nil)
			if err != nil {
				return err
			}
			return a.withJSONOrText(v, func(w io.Writer, _ any) error {
				_, err := fmt.Fprintf(w, "%s is off for every agent.\n", sanitize(args[0]))
				return err
			})
		},
	})
	tool.AddCommand(&cobra.Command{
		Use: "on TOOL", Short: "Ask to switch a tool back on (POST /v1/mcp/tools/{tool}/enable); an owner approves it", Args: cobra.ExactArgs(1),
		RunE: func(_ *cobra.Command, args []string) error {
			v, err := a.gwDoKeyed(http.MethodPost, "/v1/mcp/tools/"+url.PathEscape(args[0])+"/enable", "cli-"+strconv.FormatInt(time.Now().UnixNano(), 36), nil)
			if err != nil {
				return err
			}
			return a.printRequested("switch MCP tool "+sanitize(args[0])+" on", v)
		},
	})
	return []*cobra.Command{tools, agents, calls, tool}
}
