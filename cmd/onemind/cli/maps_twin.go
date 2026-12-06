// SPDX-License-Identifier: Apache-2.0

package cli

// onemind map twin and onemind account map-scenes. `map twin show` reads where the owner placed the box and its joined
// machines (GET /v1/map/twin); `map twin place` and `unplace` are the owner's word for where one thing is (PUT and DELETE
// /v1/map/twin/places/{key}); nothing here is measured. `account map-scenes` reads or replaces the signed-in person's
// saved Map views (GET and PUT /v1/me/map-scenes).

import (
	"fmt"
	"io"
	"net/http"
	"net/url"

	"github.com/spf13/cobra"
)

func mapTwinCommands(a *App) *cobra.Command {
	group := &cobra.Command{Use: "twin", Short: "Where the box and its joined machines are on the map (the owner's word)"}
	group.AddCommand(&cobra.Command{
		Use:   "show",
		Short: "Where the owner placed the box and its machines (GET /v1/map/twin)",
		Args:  cobra.NoArgs,
		RunE: func(*cobra.Command, []string) error {
			return a.read("/v1/map/twin", func(w io.Writer, v any) error {
				rows := [][]string{}
				for _, p := range list(obj(v)["places"]) {
					pm := obj(p)
					lat, _ := pm["lat"].(float64)
					lon, _ := pm["lon"].(float64)
					rows = append(rows, []string{sanitize(str(pm["key"])), fmt.Sprintf("%.5f, %.5f", lat, lon), str(pm["set_at"])})
				}
				if len(rows) == 0 {
					fmt.Fprintln(w, "Nothing is placed yet. Place the box with: onemind map twin place box --lat LAT --lon LON")
					return nil
				}
				return table(w, "WHAT\tLAT, LON\tPLACED", rows)
			})
		},
	})
	var lat, lon float64
	place := &cobra.Command{
		Use:   "place KEY --lat LAT --lon LON",
		Short: "Say where the box (box), a node (node:ID) or a machine (machine:NAME) is; owner only (PUT /v1/map/twin/places/KEY)",
		Args:  cobra.ExactArgs(1),
		RunE: func(cmd *cobra.Command, args []string) error {
			if !cmd.Flags().Changed("lat") || !cmd.Flags().Changed("lon") {
				return usageErr(cmd, "give both --lat and --lon, in decimal degrees")
			}
			v, err := a.gwDo(http.MethodPut, "/v1/map/twin/places/"+url.PathEscape(args[0]), map[string]any{"lat": lat, "lon": lon})
			if err != nil {
				return err
			}
			return a.printDone(v, "Placed %s at %.5f, %.5f (your word; the map labels it as placed by you).", sanitize(args[0]), lat, lon)
		},
	}
	place.Flags().Float64Var(&lat, "lat", 0, "degrees north (WGS 84)")
	place.Flags().Float64Var(&lon, "lon", 0, "degrees east (WGS 84)")
	var yes bool
	unplace := &cobra.Command{
		Use:   "unplace KEY",
		Short: "Take a placement off the map; owner only (DELETE /v1/map/twin/places/KEY)",
		Args:  cobra.ExactArgs(1),
		RunE: func(cmd *cobra.Command, args []string) error {
			if err := requireYes(cmd, yes, "take "+sanitize(args[0])+" off the map"); err != nil {
				return err
			}
			if _, err := a.gwDo(http.MethodDelete, "/v1/map/twin/places/"+url.PathEscape(args[0]), nil); err != nil {
				return err
			}
			return a.printDone(map[string]any{"removed": args[0]}, "Took %s off the map.", sanitize(args[0]))
		},
	}
	unplace.Flags().BoolVar(&yes, "yes", false, "confirm")
	group.AddCommand(place, unplace)
	return group
}

func accountMapScenesCmd(a *App) *cobra.Command {
	group := &cobra.Command{Use: "map-scenes", Short: "Read or replace your saved Map scenes (views of the Map)"}
	group.AddCommand(&cobra.Command{
		Use:   "show",
		Short: "Your saved Map scenes (GET /v1/me/map-scenes)",
		Args:  cobra.NoArgs,
		RunE: func(cmd *cobra.Command, _ []string) error {
			client, err := a.selectedAccountClient(false)
			if err != nil {
				return err
			}
			var doc map[string]any
			if err := client.Do(cmd.Context(), http.MethodGet, "/v1/me/map-scenes", nil, &doc); err != nil {
				return err
			}
			n := len(list(doc["scenes"]))
			return a.printDone(doc, "%d saved Map scenes.", n)
		},
	})
	var file string
	save := &cobra.Command{
		Use:   "save --file scenes.json",
		Short: "Replace your saved Map scenes with a {\"scenes\": [...]} document (PUT /v1/me/map-scenes)",
		Args:  cobra.NoArgs,
		RunE: func(cmd *cobra.Command, _ []string) error {
			doc, err := a.readJSONInput(cmd, file)
			if err != nil {
				return err
			}
			client, err := a.selectedAccountClient(false)
			if err != nil {
				return err
			}
			var saved map[string]any
			if err := client.Do(cmd.Context(), http.MethodPut, "/v1/me/map-scenes", doc, &saved); err != nil {
				return err
			}
			return a.printDone(saved, "Saved %d Map scenes.", len(list(saved["scenes"])))
		},
	}
	save.Flags().StringVar(&file, "file", "", "the scenes document, or - for standard input")
	group.AddCommand(save)
	return group
}
