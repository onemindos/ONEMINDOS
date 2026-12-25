// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"strings"

	"github.com/spf13/cobra"
)

// remoteAccessView is the part of GET /v1/mesh/reach (the Remote access owner API, core reach.py) the CLI prints.
// The dashboard's Settings > Remote access page reads and changes the same API; neither has a path of its own.
type remoteAccessView struct {
	Mode   string `json:"mode"`
	Status *struct {
		State           string  `json:"state"`
		Detail          string  `json:"detail"`
		LastHandshake   *string `json:"last_handshake"`
		LastCheckPassed *string `json:"last_check_passed"`
	} `json:"status"`
	Away struct {
		Relay  *string `json:"relay"`
		Domain *string `json:"domain"`
	} `json:"away"`
	Closed map[string]struct {
		State  string `json:"state"`
		Detail string `json:"detail"`
	} `json:"closed"`
}

var methodWords = map[string]string{"off": "off", "port_forward": "your home router's port", "relay": "your own relay",
	"domain": "your own domain"}

// remoteAccessCommand is `onemind mesh remote-access`: the owner's Remote access setting (founder, 2026-12-13).
// With no flag it shows the state. --off applies at once and closes everything it opened. --router-port and
// --relay file mesh.reach.set, which the owner approves with a passkey (on the phone or the dashboard).
func remoteAccessCommand(a *App) *cobra.Command {
	var off, routerPort, test bool
	var relay string
	cmd := &cobra.Command{
		Use:   "remote-access [--off | --router-port | --relay PAIRING_TEXT|-] [--test]",
		Short: "Show or change Remote access: reach this box away from home through its own mesh (owner only)",
		Args:  cobra.NoArgs,
		RunE: func(cmd *cobra.Command, _ []string) error {
			n := 0
			for _, on := range []bool{off, routerPort, relay != ""} {
				if on {
					n++
				}
			}
			if n > 1 {
				return exitWith(ExitUsage, "usage", "remote-access: choose one of --off, --router-port and --relay")
			}
			c, _, err := a.client()
			if err != nil {
				return err
			}
			if test {
				var t struct {
					Result string `json:"result"`
					Detail string `json:"detail"`
					Checks []struct {
						ID, State, Text string
					} `json:"checks"`
					Proof string `json:"proof"`
				}
				if err := c.DoIdempotent(bg(), http.MethodPost, "/v1/mesh/reach/test", freshKey(), nil, &t); err != nil {
					return err
				}
				if a.G.JSON {
					return printJSON(a.Stdout, t)
				}
				fmt.Fprintf(a.Stdout, "live test: %s. %s\n", sanitize(t.Result), sanitize(t.Detail))
				for _, ch := range t.Checks {
					fmt.Fprintf(a.Stdout, "  %-14s %-5s %s\n", sanitize(ch.ID), sanitize(ch.State), sanitize(ch.Text))
				}
				fmt.Fprintln(a.Stdout, sanitize(t.Proof))
				return nil
			}
			body := map[string]any{}
			switch {
			case off:
				body["mode"] = "off"
			case routerPort:
				body["mode"] = "port_forward"
			case relay != "":
				text := relay
				if relay == "-" { // the pairing text on stdin, so it never sits in the shell history
					b, err := io.ReadAll(io.LimitReader(a.Stdin, 4096))
					if err != nil {
						return err
					}
					text = string(b)
				}
				body["mode"], body["relay_pairing"] = "relay", strings.TrimSpace(text)
			}
			if len(body) == 0 {
				var v remoteAccessView
				if err := c.Do(bg(), http.MethodGet, "/v1/mesh/reach", nil, &v); err != nil {
					return err
				}
				if a.G.JSON {
					return printJSON(a.Stdout, v)
				}
				return printRemoteAccess(a.Stdout, v)
			}
			var raw json.RawMessage
			if err := c.DoIdempotent(bg(), http.MethodPost, "/v1/mesh/reach", freshKey(), body, &raw); err != nil {
				return err
			}
			var act struct {
				meshDeviceAction
				Type string `json:"type"`
			}
			if json.Unmarshal(raw, &act) == nil && act.Type == "mesh.reach.set" {
				if a.G.JSON {
					return printJSON(a.Stdout, act)
				}
				fmt.Fprintf(a.Stdout, "request %s: %s\n", sanitize(act.ID), sanitize(act.State))
				if act.Plan != nil {
					fmt.Fprintf(a.Stdout, "plan: %s\n", sanitize(act.Plan.Summary))
					for _, s := range act.Plan.Steps {
						fmt.Fprintf(a.Stdout, "  - %s\n", sanitize(s))
					}
				}
				fmt.Fprintln(a.Stdout, "It applies when you approve it with your passkey (phone or dashboard: Approvals).")
				return nil
			}
			var v remoteAccessView
			if err := json.Unmarshal(raw, &v); err != nil {
				return err
			}
			if a.G.JSON {
				return printJSON(a.Stdout, v)
			}
			return printRemoteAccess(a.Stdout, v)
		},
	}
	f := cmd.Flags()
	f.BoolVar(&off, "off", false, "turn Remote access off now: closes the router forward, the firewall opening and the relay link")
	f.BoolVar(&routerPort, "router-port", false, "reach the box through your home router's port (UPnP or NAT-PMP)")
	f.StringVar(&relay, "relay", "", "reach the box through your own relay: the text `onemindd relay pair` printed there, or - to read it from stdin")
	f.BoolVar(&test, "test", false, "run the live test: each piece of the way in as the box sees it")
	return cmd
}

func printRemoteAccess(out io.Writer, v remoteAccessView) error {
	how := methodWords[v.Mode]
	if how == "" {
		how = v.Mode
	}
	state := "off"
	if v.Status != nil {
		state = v.Status.State
	}
	if v.Mode == "off" {
		fmt.Fprintln(out, "Remote access: off")
	} else {
		fmt.Fprintf(out, "Remote access: %s, through %s\n", sanitize(state), sanitize(how))
	}
	if v.Status != nil {
		fmt.Fprintln(out, sanitize(v.Status.Detail))
		if v.Status.LastHandshake != nil {
			fmt.Fprintf(out, "last handshake with your relay: %s\n", sanitize(*v.Status.LastHandshake))
		}
		if v.Status.LastCheckPassed != nil {
			fmt.Fprintf(out, "last check that passed: %s\n", sanitize(*v.Status.LastCheckPassed))
		}
	}
	if v.Away.Relay != nil {
		fmt.Fprintf(out, "apps away from home dial: %s\n", sanitize(*v.Away.Relay))
	}
	for _, k := range []string{"router", "firewall", "relay_link"} {
		if c, ok := v.Closed[k]; ok {
			fmt.Fprintf(out, "closed %s: %s. %s\n", k, sanitize(c.State), sanitize(c.Detail))
		}
	}
	return nil
}
