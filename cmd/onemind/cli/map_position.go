// SPDX-License-Identifier: Apache-2.0

package cli

// onemind map position: where a physical asset stands on a surveyed site (GET and PUT /v1/assets/{id}/position).
// `set` is the owner placing it in the site's own metres; the box works out lat/lon from the site's anchors and
// the Map's live asset feed draws it. Anyone with node-inventory read access can `get` it.

import (
	"fmt"
	"io"
	"net/http"
	"net/url"
	"time"

	"github.com/spf13/cobra"
)

func mapPositionCmd(a *App) *cobra.Command {
	root := &cobra.Command{Use: "position", Short: "Where an asset (camera, device, machine ...) stands on a map site"}
	root.AddCommand(&cobra.Command{
		Use:   "get ASSET_ID",
		Short: "The asset's newest position and its age (GET /v1/assets/{id}/position)",
		Args:  cobra.ExactArgs(1),
		RunE: func(_ *cobra.Command, args []string) error {
			return a.read("/v1/assets/"+url.PathEscape(args[0])+"/position", printPosition)
		},
	})
	var kind, site, floor, area, source, at string
	var x, y, z, heading, accuracy float64
	set := &cobra.Command{
		Use:   "set ASSET_ID --kind KIND --site SITE --x M --y M",
		Short: "Place an asset on a site, in the site's metres (owner; PUT /v1/assets/{id}/position)",
		Args:  cobra.ExactArgs(1),
		RunE: func(_ *cobra.Command, args []string) error {
			if at == "" {
				at = time.Now().UTC().Format(time.RFC3339)
			} else if _, err := time.Parse(time.RFC3339, at); err != nil {
				return exitWith(ExitUsage, "usage", "--time needs an RFC 3339 time with a time zone")
			}
			body := map[string]any{"kind": kind, "site_id": site, "x": x, "y": y, "z": z, "heading_deg": heading,
				"accuracy_m": accuracy, "source": source, "time": at}
			if floor != "" {
				body["floor_id"] = floor
			}
			if area != "" {
				body["area_id"] = area
			}
			v, err := a.gwDo(http.MethodPut, "/v1/assets/"+url.PathEscape(args[0])+"/position", body)
			if err != nil {
				return err
			}
			return a.withJSONOrText(v, printPosition)
		},
	}
	f := set.Flags()
	f.StringVar(&kind, "kind", "device", "camera, device, machine, sensor, node, vehicle or lora")
	f.StringVar(&site, "site", "", "the map site's id (onemind map sites list)")
	f.StringVar(&floor, "floor", "", "the floor's id on that site")
	f.StringVar(&area, "area", "", "the area's id on that site")
	f.Float64Var(&x, "x", 0, "metres east in the site's frame")
	f.Float64Var(&y, "y", 0, "metres north in the site's frame")
	f.Float64Var(&z, "z", 0, "metres up")
	f.Float64Var(&heading, "heading", 0, "heading in degrees (0 to under 360)")
	f.Float64Var(&accuracy, "accuracy", 1, "how sure, in metres")
	f.StringVar(&source, "source", "cli", "what measured it (survey, gps, cli ...)")
	f.StringVar(&at, "time", "", "when it was observed (RFC 3339; default now)")
	_ = set.MarkFlagRequired("site")
	root.AddCommand(set)
	return root
}

func printPosition(w io.Writer, v any) error {
	m := obj(v)
	age, _ := m["age_s"].(float64)
	_, err := fmt.Fprintf(w, "%s (%s) on %s: x %v y %v z %v m, lat %v lon %v, heading %v°, ±%v m, from %s, %.0f s ago\n",
		sanitize(str(m["asset_id"])), sanitize(str(m["kind"])), sanitize(str(m["site_id"])), m["x"], m["y"], m["z"],
		m["lat"], m["lon"], m["heading_deg"], m["accuracy_m"], sanitize(str(m["source"])), age)
	return err
}
