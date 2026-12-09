// SPDX-License-Identifier: Apache-2.0

package cli

// `onemind fleet` (OneFleet, founder app list 2026-12-06): every machine and device that joined this OneMind
// (GET /v1/fleet) and the actions the API already offers for each. `do` runs one listed action exactly as the
// gateway described it: a request is FILED (POST /v1/actions) and waits for an owner's approval; a direct action
// (taking a device off) is the same call that device's own command makes. The CLI never approves anything.

import (
	"fmt"
	"io"
	"net/http"
	"strconv"
	"strings"
	"time"

	"github.com/spf13/cobra"
)

func fleetGroupCommands(a *App) []*cobra.Command {
	root := &cobra.Command{Use: "fleet", Short: "OneFleet: every machine and device that joined this OneMind, and their actions"}
	var kind string
	root.AddCommand(&cobra.Command{
		Use: "list", Short: "Every member with health, OS version, rollout state and position (GET /v1/fleet)", Args: cobra.NoArgs,
		RunE: func(*cobra.Command, []string) error {
			return a.read("/v1/fleet", func(w io.Writer, v any) error { return fleetTable(w, obj(v), kind) })
		},
	})
	root.Commands()[0].Flags().StringVar(&kind, "kind", "", "only this kind: hub, node, vm, phone, app_device, mesh_device, integration_device")
	root.AddCommand(&cobra.Command{
		Use: "show MEMBER_ID", Short: "One member and the actions it offers (from GET /v1/fleet)", Args: cobra.ExactArgs(1),
		RunE: func(_ *cobra.Command, args []string) error {
			v, err := a.gwDo(http.MethodGet, "/v1/fleet", nil)
			if err != nil {
				return err
			}
			m := fleetMember(v, args[0])
			if m == nil {
				return exitWith(ExitNotFound, "not_found", "no fleet member "+sanitize(args[0])+"; see `onemind fleet list`")
			}
			return a.withJSONOrText(m, func(w io.Writer, _ any) error { return fleetDetail(w, m) })
		},
	})
	var confirm, reason string
	do := &cobra.Command{
		Use:   "do MEMBER_ID ACTION_ID",
		Short: "Run one action a member lists: a request waits for an owner's approval; a direct one happens now",
		Args:  cobra.ExactArgs(2),
		RunE: func(_ *cobra.Command, args []string) error {
			v, err := a.gwDo(http.MethodGet, "/v1/fleet", nil)
			if err != nil {
				return err
			}
			m := fleetMember(v, args[0])
			if m == nil {
				return exitWith(ExitNotFound, "not_found", "no fleet member "+sanitize(args[0])+"; see `onemind fleet list`")
			}
			var act map[string]any
			for _, x := range list(m["actions"]) {
				if str(obj(x)["id"]) == args[1] {
					act = obj(x)
				}
			}
			if act == nil {
				return exitWith(ExitNotFound, "not_found", fmt.Sprintf("%s offers no action %s (or you are not an owner); see `onemind fleet show %s`", sanitize(args[0]), sanitize(args[1]), sanitize(args[0])))
			}
			what := str(act["label"]) + ": " + str(m["name"])
			switch str(act["kind"]) {
			case "request":
				params := map[string]any{}
				for k, val := range obj(act["params"]) {
					params[k] = val
				}
				if field := str(act["confirm"]); field != "" {
					if confirm == "" {
						return exitWith(ExitUsage, "usage", "this action erases something: pass --confirm with the member's name, typed by you")
					}
					params[field] = confirm
				}
				return a.fileAction(str(act["type"]), params, reason, what)
			case "direct":
				method := strings.ToUpper(str(act["method"]))
				if method != http.MethodPost && method != http.MethodDelete {
					return exitWith(ExitUsage, "usage", "unexpected method from the gateway: "+sanitize(method))
				}
				var body any
				if b := obj(act["body"]); len(b) > 0 {
					body = b
				}
				out, err := a.gwDoKeyed(method, str(act["path"]), "cli-"+strconv.FormatInt(time.Now().UnixNano(), 36), body)
				if err != nil {
					return err
				}
				if a.G.JSON {
					return printJSON(a.Stdout, out)
				}
				fmt.Fprintf(a.Stdout, "%s: done.\n", sanitize(what))
				return nil
			}
			return exitWith(ExitUsage, "usage", "unknown action kind "+sanitize(str(act["kind"])))
		},
	}
	do.Flags().StringVar(&confirm, "confirm", "", "the member's name, typed, for an action that erases it")
	do.Flags().StringVar(&reason, "reason", "", "why, shown to the owner who approves")
	root.AddCommand(do)
	return []*cobra.Command{root}
}

func fleetMember(v any, id string) map[string]any {
	for _, x := range list(obj(v)["members"]) {
		if str(obj(x)["id"]) == id {
			return obj(x)
		}
	}
	return nil
}

func fleetOS(m map[string]any) string {
	o := obj(m["os"])
	if len(o) == 0 {
		return "-"
	}
	s := dash(str(o["version"]))
	if av := str(o["available_version"]); av != "" && av != str(o["version"]) {
		s += " (" + av + " on offer)"
	}
	return s
}

func fleetWhere(m map[string]any) string {
	l := obj(m["location"])
	if len(l) == 0 {
		return "-"
	}
	lat, _ := l["latitude"].(float64)
	lon, _ := l["longitude"].(float64)
	return fmt.Sprintf("%.4f,%.4f", lat, lon)
}

func fleetTable(w io.Writer, v map[string]any, kind string) error {
	var rows [][]string
	for _, x := range list(v["members"]) {
		m := obj(x)
		if kind != "" && str(m["kind"]) != kind {
			continue
		}
		var acts []string
		for _, a := range list(m["actions"]) {
			acts = append(acts, str(obj(a)["id"]))
		}
		rollout := "-"
		if r := obj(m["rollout"]); len(r) > 0 {
			rollout = str(r["state"])
		}
		rows = append(rows, []string{sanitize(str(m["id"])), str(m["kind"]), sanitize(str(m["name"])), str(m["health"]),
			sanitize(fleetOS(m)), rollout, fleetWhere(m), dash(strings.Join(acts, ","))})
	}
	if err := table(w, "ID\tKIND\tNAME\tHEALTH\tOS\tROLLOUT\tWHERE\tACTIONS", rows); err != nil {
		return err
	}
	var gaps []string
	for _, s := range list(v["sources"]) {
		if st := str(obj(s)["state"]); st != "ok" {
			gaps = append(gaps, str(obj(s)["name"])+" "+st)
		}
	}
	if len(gaps) > 0 {
		fmt.Fprintf(w, "\nNot listed: %s\n", strings.Join(gaps, ", "))
	}
	return nil
}

func fleetDetail(w io.Writer, m map[string]any) error {
	if err := kv(w, [][2]string{{"id", sanitize(str(m["id"]))}, {"kind", str(m["kind"])}, {"name", sanitize(str(m["name"]))},
		{"health", str(m["health"])}, {"about", dash(sanitize(str(m["detail"])))}, {"os", sanitize(fleetOS(m))},
		{"where", fleetWhere(m)}, {"last seen", dash(str(m["last_seen"]))}}); err != nil {
		return err
	}
	var rows [][]string
	for _, x := range list(m["actions"]) {
		a := obj(x)
		rows = append(rows, []string{str(a["id"]), str(a["kind"]), sanitize(str(a["label"]))})
	}
	if len(rows) == 0 {
		fmt.Fprintln(w, "\nNo actions (only an owner sees them).")
		return nil
	}
	fmt.Fprintln(w)
	return table(w, "ACTION\tKIND\tWHAT", rows)
}
