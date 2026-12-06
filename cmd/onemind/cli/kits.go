// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"fmt"
	"io"
	"net/http"
	"strings"

	"github.com/spf13/cobra"
)

// kitsCommands: `onemind kits [KIT_ID]` lists kits (the same read as `onemind apps kits`), and `onemind kits install
// KIT_ID` asks for every app of a kit under one approval (kit.install). Filing approves nothing: the owner reads the
// one card (every app's own plan and every risk) and approves it once with `onemind actions approve`.
func kitsCommands(a *App) []*cobra.Command {
	kits := appsKitsCommand(a)
	kits.Short = "Kits (named sets of apps): list them, or install one under one approval"
	kits.AddCommand(kitsInstallCommand(a))
	return []*cobra.Command{kits}
}

func kitsInstallCommand(a *App) *cobra.Command {
	var apps []string
	cmd := &cobra.Command{
		Use:   "install KIT_ID",
		Short: "Ask for every app of a kit under one approval; an owner approves it once",
		Long: "Files one kit.install request. Its plan lists every app's own install plan (images, ports, data volumes,\n" +
			"permissions) and every risk. At approval each app is checked again; one that cannot be installed fails\n" +
			"the whole kit with its reason. If one app fails while installing, the apps this kit installed are removed\n" +
			"again (their data stays) and the result says exactly what happened. Agents may ask; only an owner approves.",
		Args: cobra.ExactArgs(1),
		RunE: func(_ *cobra.Command, args []string) error {
			body := map[string]any{}
			if len(apps) > 0 {
				body["apps"] = apps
			}
			path := "/v1/kits/" + pathID(args[0]) + "/install"
			v, err := a.gwDoKeyed(http.MethodPost, path, idemKey("cli-kit-", args[0], strings.Join(apps, ",")), body)
			if err != nil {
				return err
			}
			if !a.G.JSON && !a.G.Quiet {
				printKitPlan(a.Stdout, obj(obj(v)["plan"]))
			}
			return a.printRequested("kit.install "+args[0], v)
		},
	}
	cmd.Flags().StringSliceVar(&apps, "app", nil, "only these apps of the kit (repeat or comma-separate); default: every app not installed yet")
	return cmd
}

// printKitPlan shows the one card: what each app is, what it does, and every risk.
func printKitPlan(w io.Writer, plan map[string]any) {
	if s := str(plan["summary"]); s != "" {
		fmt.Fprintln(w, s)
	}
	rows := [][]string{}
	for _, m := range list(plan["apps"]) {
		app := obj(m)
		risk := obj(app["risk"])
		what := "install"
		if str(app["action"]) == "already_installed" {
			what = "already installed, left alone"
		}
		rows = append(rows, []string{str(app["order"]), str(app["app_id"]), dash(str(app["version"])), what,
			dash(str(risk["level"])), dash(str(app["licence_class"])), fmt.Sprint(len(list(app["images"])))})
	}
	if len(rows) > 0 {
		_ = table(w, "#\tAPP\tVERSION\tSTEP\tRISK\tLICENCE\tIMAGES", rows)
	}
	for _, r := range list(plan["risks"]) {
		risk := obj(r)
		fmt.Fprintf(w, "  risk %s, %s: %s\n", str(risk["level"]), str(risk["app_id"]), str(risk["text"]))
	}
	for _, line := range list(plan["warnings"]) {
		fmt.Fprintf(w, "  - %s\n", str(line))
	}
}
