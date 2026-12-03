// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"context"
	"fmt"
	"net/http"
	"sort"
	"strings"

	"github.com/spf13/cobra"

	onemind "github.com/onemindos/onemindos/sdk/go"
)

// Lane K4: `onemind selftest` walks the box's features through the same doors a person, a script and an
// AI agent use, and says works, partly or broken for each. Read only: it sends GET requests and nothing else.
//
//	works   the box answered with data
//	partly  the box said honestly that the feature is off, not set up or not allowed for this token
//	broken  the box crashed, was unreachable, refused the token or answered with an error that is not one of those
//
// Part one calls the REST routes below with this token (the path a script and the dashboard take). Part two
// asks the box to walk every read tool this token may use (GET /v1/selftest, the same walk the run_selftest
// MCP tool does), which is the path an agent takes.

type selftestProbe struct{ ID, Feature, Path string }

var selftestProbes = []selftestProbe{
	{"instance", "Box identity", "/v1/instance"},
	{"nodes", "Machines and nodes", "/v1/nodes"},
	{"apps", "Market catalogue and installed apps", "/v1/apps"},
	{"status", "Box status (needs-attention view)", "/v1/status"},
	{"alerts", "Alerts", "/v1/alerts"},
	{"backups", "Backups", "/v1/backups/status"},
	{"os-updates", "OS updates", "/v1/os/updates"},
	{"storage", "Storage", "/v1/storage"},
	{"update-policy", "App update settings", "/v1/update-policy"},
	{"audit-verify", "Audit log hash chain", "/v1/audit/verify"},
	{"machines", "Virtual machines", "/v1/machines"},
	{"usage", "Live usage", "/v1/usage"},
}

type selftestRow struct {
	Surface string `json:"surface"`
	ID      string `json:"id"`
	Feature string `json:"feature"`
	State   string `json:"state"`
	Detail  string `json:"detail,omitempty"`
}

// classifySelftest turns a GET's error into a state. nil is works.
func classifySelftest(err error) (state, detail string) {
	if err == nil {
		return "works", ""
	}
	switch code := onemind.Code(err); code {
	case "not_found", "unavailable", "permission_denied", "app_disabled":
		return "partly", code + ": " + sanitize(err.Error())
	default:
		return "broken", sanitize(err.Error())
	}
}

func selftestCommands(a *App) []*cobra.Command {
	var serverOnly, restOnly bool
	cmd := &cobra.Command{
		Use:   "selftest",
		Short: "Check every feature through the API and the MCP tools: works, partly or broken (read only)",
		Long: "Walks the box with this token and prints works, partly or broken per feature. It only reads.\n" +
			"REST: GET each core route a script or the dashboard uses. MCP: the box tries every read tool this\n" +
			"token may use (GET /v1/selftest). partly means the box said the feature is off, not set up or not\n" +
			"allowed for you. Exit 0 when nothing is broken, 1 when something is.",
		Args: cobra.NoArgs,
		RunE: func(cmd *cobra.Command, _ []string) error {
			if serverOnly && restOnly {
				return usageErr(cmd, "--server-only and --rest-only cannot be combined")
			}
			c, _, err := a.client()
			if err != nil {
				return err
			}
			var rows []selftestRow
			if !serverOnly {
				for _, p := range selftestProbes {
					var raw any
					st, d := classifySelftest(c.Do(context.Background(), http.MethodGet, p.Path, nil, &raw))
					rows = append(rows, selftestRow{"rest", p.ID, p.Feature, st, d})
				}
			}
			if !restOnly {
				var walk struct {
					Features []struct{ ID, Feature, State, Detail string } `json:"features"`
				}
				if err := c.Do(context.Background(), http.MethodGet, "/v1/selftest", nil, &walk); err != nil {
					st, d := classifySelftest(err)
					rows = append(rows, selftestRow{"mcp", "selftest", "The box's own read-tool walk (GET /v1/selftest)", st, d})
				}
				for _, f := range walk.Features {
					rows = append(rows, selftestRow{"mcp", f.ID, f.Feature, f.State, sanitize(f.Detail)})
				}
			}
			count := map[string]int{}
			for _, r := range rows {
				count[r.State]++
			}
			if a.G.JSON {
				if err := printJSON(a.Stdout, map[string]any{"schema": "onemind.cli.selftest/v1", "read_only": true,
					"summary": count, "features": rows}); err != nil {
					return err
				}
			} else {
				sort.SliceStable(rows, func(i, j int) bool { return rows[i].Surface < rows[j].Surface })
				out := make([][]string, 0, len(rows))
				for _, r := range rows {
					out = append(out, []string{r.Surface, strings.ToUpper(r.State), r.Feature, r.Detail})
				}
				if err := table(a.Stdout, "VIA\tRESULT\tFEATURE\tNOTE", out); err != nil {
					return err
				}
				fmt.Fprintf(a.Stdout, "\n%d works, %d partly, %d broken, %d skipped (read only: nothing was changed)\n",
					count["works"], count["partly"], count["broken"], count["skipped"])
			}
			if count["broken"] > 0 {
				return exitWith(ExitError, "selftest_failed", fmt.Sprintf("%d feature(s) broken", count["broken"]))
			}
			return nil
		},
	}
	cmd.Flags().BoolVar(&serverOnly, "server-only", false, "only the box's own read-tool walk (the MCP path)")
	cmd.Flags().BoolVar(&restOnly, "rest-only", false, "only the REST routes")
	return []*cobra.Command{cmd}
}
