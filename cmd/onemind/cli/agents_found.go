// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"fmt"
	"net/http"
	"slices"

	"github.com/spf13/cobra"
)

// MH-11: `onemind agents found` lists agent programs that onemindd saw installed on each machine
// (the heartbeat's agents_found), and `onemind agents connect` files the owner-approval card that
// starts connecting one. The hub never sets anything up without that approval.

// agentHarnesses is the probe's list (internal/heartbeat AgentHarnesses); the gateway checks it again.
var agentHarnesses = []string{"claude", "codex", "hermes", "opencode", "pi", "gemini", "grok", "openclaw", "deerflow"}

type foundRow struct {
	Node     string `json:"node_id"`
	Hostname string `json:"hostname"`
	Harness  string `json:"harness"`
	Via      string `json:"via"`
	Online   bool   `json:"online"`
}

func (a *App) foundAgents() ([]foundRow, error) {
	c, _, err := a.client()
	if err != nil {
		return nil, err
	}
	var nodes []struct {
		NodeID      string `json:"node_id"`
		Hostname    string `json:"hostname"`
		Presence    string `json:"presence"`
		AgentsFound []struct {
			Harness string `json:"harness"`
			Via     string `json:"via"`
		} `json:"agents_found"`
	}
	if err := c.Do(bg(), http.MethodGet, "/v1/nodes", nil, &nodes); err != nil {
		return nil, err
	}
	rows := []foundRow{}
	for _, n := range nodes {
		for _, f := range n.AgentsFound {
			rows = append(rows, foundRow{n.NodeID, n.Hostname, f.Harness, f.Via, n.Presence == "online"})
		}
	}
	return rows, nil
}

func agentsFound(a *App) *cobra.Command {
	return &cobra.Command{Use: "found", Short: "List agent programs found installed on your machines, connected or not", Args: cobra.NoArgs,
		RunE: func(*cobra.Command, []string) error {
			rows, err := a.foundAgents()
			if err != nil {
				return err
			}
			if a.G.JSON {
				return printJSON(a.Stdout, rows)
			}
			if len(rows) == 0 {
				if !a.G.Quiet {
					fmt.Fprintln(a.Stdout, "No agent program was found on any machine.")
				}
				return nil
			}
			out := [][]string{}
			for _, r := range rows {
				out = append(out, []string{r.Harness, sanitize(r.Hostname), r.Node, map[bool]string{true: "online", false: "offline"}[r.Online], r.Via})
			}
			return table(a.Stdout, "AGENT\tMACHINE\tNODE\tSTATE\tFOUND VIA", out)
		}}
}

func agentsConnect(a *App) *cobra.Command {
	return &cobra.Command{Use: "connect NODE_ID HARNESS", Short: "Ask to connect an agent program found on a machine; an owner approves in the dashboard",
		Args: cobra.ExactArgs(2),
		RunE: func(_ *cobra.Command, args []string) error {
			if !slices.Contains(agentHarnesses, args[1]) {
				return fmt.Errorf("HARNESS must be one of: %v", agentHarnesses)
			}
			rows, err := a.foundAgents()
			if err != nil {
				return err
			}
			if !slices.ContainsFunc(rows, func(r foundRow) bool { return r.Node == args[0] && r.Harness == args[1] }) {
				return fmt.Errorf("%s is not reported on machine %s; see onemind agents found", args[1], args[0])
			}
			return a.fileAction("agent.connect", map[string]any{"node_id": args[0], "harness": args[1]}, "", "Agent connect")
		}}
}
