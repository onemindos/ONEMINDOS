// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"crypto/rand"
	"encoding/hex"
	"fmt"
	"net/http"
	"net/url"
	"slices"

	"github.com/spf13/cobra"
)

type listedWiFi struct {
	Interface string   `json:"interface"`
	AP        string   `json:"ap"`
	Name      string   `json:"name"`
	Security  string   `json:"security"`
	Profile   string   `json:"profile"`
	Zone      string   `json:"zone"`
	Connected bool     `json:"connected"`
	JoinZones []string `json:"join_zones,omitempty"`
}

type listedWiFiView struct {
	Available bool           `json:"available"`
	CanJoin   bool           `json:"can_join"`
	Message   string         `json:"message"`
	Networks  []listedWiFi   `json:"networks"`
	Change    map[string]any `json:"change"`
}

func wifiCommands(a *App) *cobra.Command {
	root := &cobra.Command{Use: "wifi", Short: "Find, request and confirm a Wi-Fi connection"}
	var scan bool
	list := &cobra.Command{Use: "list", Short: "List nearby Wi-Fi networks and the current connection trial", Args: cobra.NoArgs, RunE: func(_ *cobra.Command, _ []string) error {
		c, _, err := a.client()
		if err != nil {
			return err
		}
		path := "/v1/network/wifi"
		if scan {
			path += "?scan=true"
		}
		var view listedWiFiView
		if err := c.Do(bg(), http.MethodGet, path, nil, &view); err != nil {
			return err
		}
		if a.G.JSON {
			return printJSON(a.Stdout, view)
		}
		if view.Message != "" {
			fmt.Fprintln(a.Stdout, sanitize(view.Message))
		}
		if view.Change != nil {
			fmt.Fprintf(a.Stdout, "Current trial: %s (deadline %s)\n", sanitize(fmt.Sprint(view.Change["result"])), sanitize(fmt.Sprint(view.Change["deadline"])))
		}
		for _, network := range view.Networks {
			fmt.Fprintf(a.Stdout, "%s\t%s\t%s\t%s\n", sanitize(network.Interface), sanitize(network.AP), sanitize(network.Name), sanitize(network.Security))
		}
		return nil
	}}
	list.Flags().BoolVar(&scan, "scan", false, "ask NetworkManager to refresh discovery")

	var zone string
	join := &cobra.Command{Use: "join INTERFACE ACCESS_POINT", Short: "Request a join or reconnect; approve the request in OneMind", Args: cobra.ExactArgs(2), RunE: func(_ *cobra.Command, args []string) error {
		c, _, err := a.client()
		if err != nil {
			return err
		}
		var view listedWiFiView
		if err := c.Do(bg(), http.MethodGet, "/v1/network/wifi", nil, &view); err != nil {
			return err
		}
		if !view.CanJoin {
			return exitWith(ExitUsage, "reachability_unavailable", "Switching Wi-Fi is unavailable. Check Wi-Fi status in OneMind.")
		}
		for _, network := range view.Networks {
			if network.Interface != args[0] || network.AP != args[1] || network.Security == "unsupported" {
				continue
			}
			mark := zone
			if network.Profile != "" {
				mark = network.Zone
			}
			if mark != "home" && mark != "away" {
				return exitWith(ExitUsage, "usage", "Choose --zone home for a trusted network or --zone away for another network.")
			}
			if !slices.Contains(network.JoinZones, mark) {
				return exitWith(ExitUsage, "reachability_unavailable", "No independent device can be verified on this adapter and zone.")
			}
			key := make([]byte, 16)
			if _, err := rand.Read(key); err != nil {
				return err
			}
			body := map[string]any{
				"ap": network.AP, "interface": network.Interface, "name": network.Name,
				"security": network.Security, "profile": network.Profile, "zone": mark,
				"idempotency_key": "wifi:" + hex.EncodeToString(key),
			}
			if network.Security != "open" && network.Profile == "" {
				hub, err := url.Parse(c.BaseURL())
				if err != nil || (hub.Scheme != "https" && hub.Hostname() != "localhost" && hub.Hostname() != "127.0.0.1" && hub.Hostname() != "::1") {
					return exitWith(ExitUsage, "usage", "Use an HTTPS hub connection to submit a Wi-Fi password.")
				}
				if !a.Interactive() {
					return exitWith(ExitUsage, "usage", "Enter the Wi-Fi password at an interactive terminal.")
				}
				password, err := a.accountSecret("Wi-Fi password", false)
				if err != nil {
					return err
				}
				body["password"] = password
			}
			var action map[string]any
			if err := c.Do(bg(), http.MethodPost, "/v1/network/wifi/join", body, &action); err != nil {
				return err
			}
			if a.G.JSON {
				return printJSON(a.Stdout, action)
			}
			fmt.Fprintf(a.Stdout, "Approve %s in OneMind.\n", sanitize(fmt.Sprint(action["id"])))
			return nil
		}
		return exitWith(ExitUsage, "usage", "Choose an available network from onemind network wifi list.")
	}}
	join.Flags().StringVar(&zone, "zone", "", "home for a trusted network, away to close local access")
	var verified bool
	keep := &cobra.Command{Use: "keep APPROVAL_ID --verified-reachable", Short: "Request to keep a Wi-Fi trial after verifying the hub from another device", Args: cobra.ExactArgs(1), RunE: func(_ *cobra.Command, args []string) error {
		if !verified {
			return exitWith(ExitUsage, "usage", "Open the hub from another device before passing --verified-reachable.")
		}
		c, _, err := a.client()
		if err != nil {
			return err
		}
		var change map[string]any
		if err := c.Do(bg(), http.MethodPost, "/v1/network/wifi/keep", map[string]any{"action_id": args[0], "verified_reachable": true}, &change); err != nil {
			return err
		}
		if a.G.JSON {
			return printJSON(a.Stdout, change)
		}
		fmt.Fprintf(a.Stdout, "Wi-Fi trial: %s\n", sanitize(fmt.Sprint(change["result"])))
		return nil
	}}
	keep.Flags().BoolVar(&verified, "verified-reachable", false, "attest that another device opened the hub")
	root.AddCommand(list, join, keep)
	return root
}
