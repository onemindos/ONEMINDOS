// SPDX-License-Identifier: Apache-2.0

package cli

// onemind radios: the radios found on the machines (GET /v1/radios) and confirming what one is
// (POST /v1/radios/{id}/confirm). Confirming is a person's statement, never an agent's: the gateway
// answers 403 to every token that is not an owner's. It opens, probes and sends nothing, and it does
// not give any app the radio (that is a separate approval).

import (
	"fmt"
	"io"
	"net/http"
	"net/url"

	"github.com/spf13/cobra"
)

func radiosCommands(a *App) []*cobra.Command {
	root := &cobra.Command{Use: "radios", Short: "Radios found on your machines, and confirming what one is (owner only)"}
	root.AddCommand(&cobra.Command{
		Use:   "list",
		Short: "Every USB radio on every machine (GET /v1/radios); changes nothing",
		Args:  cobra.NoArgs,
		RunE: func(*cobra.Command, []string) error {
			return a.read("/v1/radios", func(w io.Writer, v any) error {
				if len(list(v)) == 0 {
					_, err := io.WriteString(w, "No radios found.\n")
					return err
				}
				var rows [][]string
				for _, r := range list(v) {
					m := obj(r)
					c := obj(m["confirm"])
					state := "-"
					if len(c) > 0 {
						state = "not confirmed"
						if c["confirmed"] == true {
							state = "confirmed as " + str(c["label"])
						}
					}
					rows = append(rows, []string{str(m["id"]), dash(str(m["hostname"])), str(m["node_status"]), str(m["kind"]), dash(str(m["model"])), state})
				}
				return table(w, "RADIO\tMACHINE\tSTATE\tKIND\tMODEL\tCONFIRMATION", rows)
			})
		},
	})
	var profile string
	confirm := &cobra.Command{
		Use:   "confirm RADIO_ID [--profile P]",
		Short: "Say what a found radio is, as an owner (POST /v1/radios/{id}/confirm); an agent token is refused",
		Args:  cobra.ExactArgs(1),
		RunE: func(cmd *cobra.Command, args []string) error {
			id := args[0]
			if profile == "" {
				// Use the profile the radio's own card asks about, so a person does not need to know its name.
				cards, err := a.gwDo(http.MethodGet, "/v1/radios", nil)
				if err != nil {
					return err
				}
				for _, r := range list(cards) {
					if str(obj(r)["id"]) == id {
						profile = str(obj(obj(r)["confirm"])["profile"])
					}
				}
				if profile == "" {
					return exitWith(ExitNotFound, "not_found", "no radio "+id+" asks to be confirmed; see `onemind radios list`")
				}
			}
			v, err := a.gwDo(http.MethodPost, "/v1/radios/"+url.PathEscape(id)+"/confirm", map[string]any{"profile": profile})
			if err != nil {
				return err
			}
			return a.withJSONOrText(v, func(w io.Writer, v any) error {
				c := obj(obj(v)["confirm"])
				if err := kv(w, [][2]string{{"radio", id}, {"confirmed as", str(c["label"])}, {"at", dash(str(c["confirmed_at"]))}}); err != nil {
					return err
				}
				_, err := io.WriteString(w, "Nothing was opened or sent.\n")
				return err
			})
		},
	}
	confirm.Flags().StringVar(&profile, "profile", "", "what the radio is (default: what its card asks, for example meshcore-companion-usb)")
	root.AddCommand(confirm)
	return []*cobra.Command{root, oneradioCommand(a)}
}

// oneradioCommand is `onemind oneradio` (GET /v1/oneradio): the radio tools the image carries from Debian with their
// versions, the RTL-SDR receivers the machines report, and the OneRadio kits with what the image has. Read-only.
func oneradioCommand(a *App) *cobra.Command {
	return &cobra.Command{
		Use:   "oneradio",
		Short: "OneRadio: ham radio and LoRa tools in the image, receivers and kits (GET /v1/oneradio); changes nothing",
		Args:  cobra.NoArgs,
		RunE: func(*cobra.Command, []string) error {
			return a.read("/v1/oneradio", func(w io.Writer, v any) error {
				m := obj(v)
				var tools [][]string
				for _, t := range list(m["tools"]) {
					tm := obj(t)
					state := "not installed"
					if tm["present"] == true {
						state = str(tm["version"])
					}
					tools = append(tools, []string{str(tm["package"]), dash(str(tm["command"])), state})
				}
				if err := table(w, "PACKAGE\tCOMMAND\tINSTALLED", tools); err != nil {
					return err
				}
				var rx [][]string
				for _, r := range list(m["receivers"]) {
					rm := obj(r)
					rx = append(rx, []string{dash(str(rm["hostname"])), str(rm["node_status"]), dash(str(rm["model"])), str(rm["usb_id"])})
				}
				if len(rx) == 0 {
					if _, err := io.WriteString(w, "\nNo SDR receiver found.\n\n"); err != nil {
						return err
					}
				} else {
					if _, err := io.WriteString(w, "\n"); err != nil {
						return err
					}
					if err := table(w, "MACHINE\tSTATE\tRECEIVER\tUSB ID", rx); err != nil {
						return err
					}
					if _, err := io.WriteString(w, "\n"); err != nil {
						return err
					}
				}
				var kits [][]string
				for _, k := range list(m["kits"]) {
					km := obj(k)
					pk := list(km["packages"])
					have := 0
					for _, p := range pk {
						if obj(p)["in_image"] == true {
							have++
						}
					}
					state := fmt.Sprintf("%d of %d in the image", have, len(pk))
					if km["installed"] == true {
						state = "installed"
					}
					kits = append(kits, []string{str(km["id"]), str(km["name"]), str(km["task"]), state})
				}
				if err := table(w, "KIT\tNAME\tDEBIAN TASK\tSTATE", kits); err != nil {
					return err
				}
				for _, key := range []string{"kit_install", "messages"} {
					if av := obj(m[key]); av["available"] != true && str(av["reason"]) != "" {
						if _, err := io.WriteString(w, "\n"+str(av["reason"])+"\n"); err != nil {
							return err
						}
					}
				}
				return nil
			})
		},
	}
}
