// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"fmt"
	"net/http"

	"github.com/spf13/cobra"
)

// terminalCommands are `onemind terminal status|ticket` (worklist #35): the box shell the dashboard's Terminal app
// opens. `status` says whether this box can open one and why not. `ticket` asks for the one-minute WebSocket ticket;
// the gateway gives it only to an owner signed in with an account session (`onemind login --username`) after a fresh
// step-up, never to a token, so on the command line `ssh admin@<box>` stays the everyday way in.
func terminalCommands(a *App) []*cobra.Command {
	root := &cobra.Command{Use: "terminal", Short: "The box shell the dashboard's Terminal opens (owner)"}
	root.AddCommand(&cobra.Command{
		Use:   "status",
		Short: "Whether this box can open a shell, as whom, and its idle timeout",
		Args:  cobra.NoArgs,
		RunE: func(*cobra.Command, []string) error {
			c, _, err := a.client()
			if err != nil {
				return err
			}
			var out struct {
				Available   bool    `json:"available"`
				Message     *string `json:"message"`
				User        string  `json:"user"`
				IdleTimeout int     `json:"idle_timeout_s"`
				Open        int     `json:"open_sessions"`
				Max         int     `json:"max_sessions"`
				CLIHint     string  `json:"cli_hint"`
			}
			if err := c.Do(bg(), http.MethodGet, "/v1/terminal", nil, &out); err != nil {
				return err
			}
			if a.G.JSON {
				return printJSON(a.Stdout, out)
			}
			if !out.Available {
				msg := "this box cannot open a shell"
				if out.Message != nil {
					msg = *out.Message
				}
				fmt.Fprintln(a.Stdout, "Terminal: unavailable. "+sanitize(msg))
				return nil
			}
			fmt.Fprintf(a.Stdout, "Terminal: available, as %s. %d of %d sessions open; closes after %d idle minutes.\n",
				sanitize(out.User), out.Open, out.Max, out.IdleTimeout/60)
			fmt.Fprintln(a.Stdout, "Open it in the dashboard (Apps > Terminal), or use: ssh "+sanitize(out.User)+"@<box>")
			return nil
		},
	})
	root.AddCommand(&cobra.Command{
		Use:   "ticket",
		Short: "A one-minute ticket for the terminal WebSocket (owner account session and a fresh step-up)",
		Args:  cobra.NoArgs,
		RunE: func(*cobra.Command, []string) error {
			c, _, err := a.client()
			if err != nil {
				return err
			}
			var raw any
			if err := c.Do(bg(), http.MethodPost, "/v1/terminal/sessions", nil, &raw); err != nil {
				return err
			}
			return printJSON(a.Stdout, raw)
		},
	})
	return []*cobra.Command{root}
}
