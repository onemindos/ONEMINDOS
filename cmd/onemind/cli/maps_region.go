// SPDX-License-Identifier: Apache-2.0

package cli

// onemind map region add NAME|BBOX: file a request (map.pack.extract) to cut a region pack from the box's planet
// PMTiles source (a local file or any HTTPS host the owner configured). It only files the request; an owner
// approves it, and nothing is read or written until then.

import (
	"fmt"
	"math"
	"regexp"
	"strconv"
	"strings"

	"github.com/spf13/cobra"
)

var mapAreaName = regexp.MustCompile(`^[a-z0-9][a-z0-9-]{0,63}$`)

// parseBBox reads "west,south,east,north" in degrees. It mirrors the gateway's rules so a typo fails here, but the
// gateway checks again. A box that crosses the antimeridian is refused: cut two boxes.
func parseBBox(s string) ([4]float64, error) {
	var b [4]float64
	parts := strings.Split(s, ",")
	if len(parts) != 4 {
		return b, fmt.Errorf("a bounding box is west,south,east,north")
	}
	for i, p := range parts {
		v, err := strconv.ParseFloat(strings.TrimSpace(p), 64)
		if err != nil || math.IsNaN(v) || math.IsInf(v, 0) {
			return b, fmt.Errorf("a bounding box is four finite numbers")
		}
		b[i] = v
	}
	if !(b[0] >= -180 && b[0] < b[2] && b[2] <= 180) {
		return b, fmt.Errorf("west must be less than east, both within -180 and 180 (split a box that crosses the antimeridian)")
	}
	if !(b[1] >= -90 && b[1] < b[3] && b[3] <= 90) {
		return b, fmt.Errorf("south must be less than north, both within -90 and 90")
	}
	return b, nil
}

func mapRegionCommands(a *App) *cobra.Command {
	region := &cobra.Command{Use: "region", Short: "Cut region packs from a planet PMTiles source (waits for an owner)"}
	var reason, id string
	var maxzoom int
	var verify bool
	add := &cobra.Command{
		Use:   "add NAME|west,south,east,north",
		Short: "Request cutting a region from the box's planet source (POST /v1/actions, map.pack.extract)",
		Long: "NAME is an area in the signed catalogue; a bounding box is west,south,east,north in degrees. The planet " +
			"source is set on the box (a local file works with no network). --verify-source hash-checks a local planet " +
			"against the signed catalogue first. An owner approves the request.",
		Args: cobra.ExactArgs(1),
		RunE: func(cmd *cobra.Command, args []string) error {
			if maxzoom < 0 || maxzoom > 15 {
				return usageErr(cmd, "--maxzoom must be 0 to 15")
			}
			params := map[string]any{"maxzoom": maxzoom}
			if strings.Contains(args[0], ",") {
				b, err := parseBBox(args[0])
				if err != nil {
					return usageErr(cmd, err.Error())
				}
				params["bbox"] = b[:]
				if id != "" {
					params["pack_id"] = id
				}
			} else {
				if !mapAreaName.MatchString(args[0]) {
					return usageErr(cmd, "give an area name (lowercase letters, digits, dashes) or west,south,east,north")
				}
				if id != "" {
					return usageErr(cmd, "--id only applies to a bounding box")
				}
				params["name"] = args[0]
			}
			if verify {
				params["verify_source"] = true
			}
			return a.fileAction("map.pack.extract", params, reason, "Map region extract")
		},
	}
	add.Flags().StringVar(&reason, "reason", "", "why, shown to the owner")
	add.Flags().StringVar(&id, "id", "", "pack id for a bounding box (default: derived from the box)")
	add.Flags().IntVar(&maxzoom, "maxzoom", 15, "highest zoom to keep, 0 to 15")
	add.Flags().BoolVar(&verify, "verify-source", false, "hash-check a local planet file against the signed catalogue first")
	region.AddCommand(add)
	return region
}
