// SPDX-License-Identifier: Apache-2.0

package cli

// onemind map and onemind subjects. `map packs list` and `map sites list` read (GET /v1/map/packs, GET /v1/sites).
// `map packs add` and `remove` only FILE a request (map.pack.add / map.pack.remove) that waits for an owner; nothing
// is downloaded or deleted until it is approved. `subjects list` and `subjects check` read the event subject tree and
// never publish anything.

import (
	"fmt"
	"io"
	"net/http"
	"net/url"
	"os"
	"strconv"
	"strings"

	"github.com/spf13/cobra"
)

func mapCommands(a *App) []*cobra.Command {
	root := &cobra.Command{Use: "map", Aliases: []string{"maps"}, Short: "Offline maps: installed packs and map sites"}
	packs := &cobra.Command{Use: "packs", Short: "Offline map packs (adding or removing waits for an owner)"}
	packs.AddCommand(&cobra.Command{
		Use:   "list",
		Short: "The installed map packs and the free map disk (GET /v1/map/packs)",
		Args:  cobra.NoArgs,
		RunE: func(*cobra.Command, []string) error {
			return a.read("/v1/map/packs", func(w io.Writer, v any) error {
				m := obj(v)
				if f, ok := m["free_bytes"].(float64); ok {
					fmt.Fprintf(w, "free for map packs: %s\n", mapGB(f))
				} else {
					fmt.Fprintln(w, "free for map packs: - (Offline Maps is not set up on this box)")
				}
				rows := [][]string{}
				for _, p := range list(m["packs"]) {
					pm := obj(p)
					size := "-"
					if f, ok := pm["bytes"].(float64); ok {
						size = fmt.Sprintf("%.0f MB", f/1e6)
					}
					rows = append(rows, []string{str(pm["id"]), sanitize(str(pm["region"])), size, str(pm["installed_at"])})
				}
				return table(w, "PACK\tREGION\tSIZE\tINSTALLED", rows)
			})
		},
	})
	var reason string
	add := &cobra.Command{
		Use:   "add REGION_ID",
		Short: "Request downloading a map region; an owner approves it (POST /v1/actions, map.pack.add)",
		Args:  cobra.ExactArgs(1),
		RunE: func(_ *cobra.Command, args []string) error {
			return a.fileAction("map.pack.add", map[string]any{"region_id": args[0]}, reason, "Map pack download")
		},
	}
	rm := &cobra.Command{
		Use:   "remove PACK_ID",
		Short: "Request deleting an installed pack; an owner approves it (POST /v1/actions, map.pack.remove)",
		Args:  cobra.ExactArgs(1),
		RunE: func(_ *cobra.Command, args []string) error {
			return a.fileAction("map.pack.remove", map[string]any{"pack_id": args[0]}, reason, "Map pack removal")
		},
	}
	for _, c := range []*cobra.Command{add, rm} {
		c.Flags().StringVar(&reason, "reason", "", "why, shown to the owner")
		packs.AddCommand(c)
	}
	var fetchReason string
	var previewOnly bool
	fetch := &cobra.Command{
		Use:   "fetch REGION",
		Short: "Show the signed size and request an offline region download",
		Args:  cobra.ExactArgs(1),
		RunE: func(_ *cobra.Command, args []string) error {
			q := url.Values{"region": {args[0]}}
			c, _, err := a.client()
			if err != nil {
				return err
			}
			var result struct {
				Region struct {
					ID     string `json:"id"`
					Name   string `json:"region"`
					Size   int64  `json:"bytes"`
					Digest string `json:"sha256"`
				} `json:"available_region"`
			}
			if err := c.Do(bg(), http.MethodGet, "/v1/map/packs?"+q.Encode(), nil, &result); err != nil {
				return explainGateway(err)
			}
			region := result.Region
			if region.Size <= 0 || region.ID != args[0] || region.Name == "" || len(region.Digest) != 64 {
				return fmt.Errorf("the hub did not return a verified preview for %q", args[0])
			}
			if previewOnly || (!a.G.JSON && !a.G.Quiet) {
				if err := a.withJSONOrText(region, func(w io.Writer, _ any) error {
					_, err := fmt.Fprintf(w, "%s: %d bytes\n", sanitize(region.Name), region.Size)
					return err
				}); err != nil {
					return err
				}
			}
			if previewOnly {
				return nil
			}
			return a.fileAction("map.pack.add", map[string]any{
				"region_id": region.ID, "expected_bytes": region.Size, "expected_sha256": region.Digest,
			}, fetchReason, "Map pack download")
		},
	}
	fetch.Flags().StringVar(&fetchReason, "reason", "", "why, shown to the owner")
	fetch.Flags().BoolVar(&previewOnly, "preview", false, "show the signed size without requesting the download")
	root.AddCommand(packs, fetch, mapRegionsCmd(a), mapImportCmd(a), mapCatalogueCmd(a), mapRegionCommands(a), takPackageCommand(a),
		takRasterCommand(a))
	root.AddCommand(mapTierCommands(a)...)
	var placesLimit int
	places := &cobra.Command{
		Use:   "places QUERY",
		Short: "Find a town or city on this box, offline (GET /v1/map/places; city centres, no street addresses)",
		Args:  cobra.ExactArgs(1),
		RunE: func(_ *cobra.Command, args []string) error {
			q := url.Values{"q": {args[0]}, "max": {strconv.Itoa(placesLimit)}}
			return a.read("/v1/map/places?"+q.Encode(), func(w io.Writer, v any) error {
				m := obj(v)
				if str(m["state"]) == "not_installed" {
					fmt.Fprintln(w, "This box has no place index installed.")
					return nil
				}
				rows := [][]string{}
				for _, p := range list(m["places"]) {
					pm := obj(p)
					lat, _ := pm["lat"].(float64)
					lon, _ := pm["lon"].(float64)
					rows = append(rows, []string{sanitize(str(pm["label"])), fmt.Sprintf("%.5f, %.5f", lat, lon)})
				}
				if len(rows) == 0 {
					fmt.Fprintln(w, "No town or city by that name on this box.")
					return nil
				}
				if err := table(w, "PLACE\tLAT, LON", rows); err != nil {
					return err
				}
				fmt.Fprintln(w, sanitize(str(m["attribution"])))
				return nil
			})
		},
	}
	places.Flags().IntVar(&placesLimit, "limit", 5, "how many matches (1 to 20)")
	root.AddCommand(places)

	sites := &cobra.Command{Use: "sites", Short: "Map sites: buildings and properties with floors and areas"}
	sites.AddCommand(&cobra.Command{
		Use:   "list",
		Short: "The map sites (GET /v1/sites)",
		Args:  cobra.NoArgs,
		RunE: func(*cobra.Command, []string) error {
			return a.read("/v1/sites", func(w io.Writer, v any) error {
				rows := [][]string{}
				for _, s := range list(v) {
					m := obj(s)
					rows = append(rows, []string{str(m["id"]), sanitize(str(m["name"])), fmt.Sprint(len(list(m["floors"]))), fmt.Sprint(len(list(m["areas"])))})
				}
				return table(w, "ID\tNAME\tFLOORS\tAREAS", rows)
			})
		},
	})
	root.AddCommand(sites)
	root.AddCommand(mapPositionCmd(a))
	root.AddCommand(mapTwinCommands(a))
	return []*cobra.Command{root}
}

// mapRegionsCmd lists the signed catalogue (GET /v1/map/regions). A box with no catalogue says so and how to set one.
func mapRegionsCmd(a *App) *cobra.Command {
	return &cobra.Command{
		Use:   "regions",
		Short: "The regions this box can add from its signed catalogue (GET /v1/map/regions)",
		Args:  cobra.NoArgs,
		RunE: func(*cobra.Command, []string) error {
			return a.read("/v1/map/regions", func(w io.Writer, v any) error {
				m := obj(v)
				switch str(m["state"]) {
				case "not_configured":
					fmt.Fprintln(w, "No map catalogue is set on this box. Set one with: onemind map catalogue set --url URL --public-key-file FILE")
					return nil
				case "unavailable":
					fmt.Fprintf(w, "The installed catalogue does not verify against its key: %s\n", sanitize(str(m["problem"])))
					return nil
				}
				if u := str(m["url"]); u != "" {
					fmt.Fprintf(w, "catalogue: %s (key sha256 %s)\n", sanitize(u), sanitize(str(m["key_sha256"])))
				}
				rows := [][]string{}
				for _, r := range list(m["regions"]) {
					rm := obj(r)
					size, have := "-", "no"
					if f, ok := rm["bytes"].(float64); ok {
						size = mapGB(f)
					}
					if rm["installed"] == true {
						have = "yes"
					}
					rows = append(rows, []string{str(rm["id"]), sanitize(str(rm["region"])), size, have})
				}
				return table(w, "REGION\tNAME\tSIZE\tINSTALLED", rows)
			})
		},
	}
}

// mapImportCmd lists the files waiting in the box's .incoming folder, or requests importing one of them.
func mapImportCmd(a *App) *cobra.Command {
	var id, name, reason string
	c := &cobra.Command{
		Use:   "import [FILE]",
		Short: "List map files in the .incoming folder, or request importing FILE as a pack (map.pack.import)",
		Args:  cobra.MaximumNArgs(1),
		RunE: func(_ *cobra.Command, args []string) error {
			if len(args) == 0 {
				return a.read("/v1/map/imports", func(w io.Writer, v any) error {
					m := obj(v)
					rows := [][]string{}
					for _, f := range list(m["files"]) {
						fm := obj(f)
						size, state := "-", "ok"
						if b, ok := fm["bytes"].(float64); ok {
							size = mapGB(b)
						}
						if fm["ok"] != true {
							state = sanitize(str(fm["problem"]))
						}
						rows = append(rows, []string{sanitize(str(fm["name"])), size, str(fm["format"]), state})
					}
					fmt.Fprintf(w, "Copy a PMTiles file into the %s folder of the map packs volume, then import it by name.\n", sanitize(str(m["folder"])))
					return table(w, "FILE\tSIZE\tFORMAT\tCHECK", rows)
				})
			}
			params := map[string]any{"file": args[0]}
			if id != "" {
				params["id"] = id
			}
			if name != "" {
				params["region"] = name
			}
			return a.fileAction("map.pack.import", params, reason, "Map file import")
		},
	}
	c.Flags().StringVar(&id, "id", "", "pack id (letters, digits, dashes); default from the file name")
	c.Flags().StringVar(&name, "name", "", "name shown on the map; default from the file name")
	c.Flags().StringVar(&reason, "reason", "", "why, shown to the owner")
	return c
}

// mapCatalogueCmd sets or refreshes where the signed region list comes from. The key is read from a file so it is
// never typed into shell history; the request waits for an owner, and the catalogue is stored only if it verifies.
func mapCatalogueCmd(a *App) *cobra.Command {
	root := &cobra.Command{Use: "catalogue", Short: "Where the box gets its signed list of map regions"}
	var catURL, keyFile, reason string
	set := &cobra.Command{
		Use:   "set [--url URL] [--public-key-file FILE]",
		Short: "Request using a catalogue URL and Ed25519 public key; omit both to refresh (map.catalogue.set)",
		Args:  cobra.NoArgs,
		RunE: func(cmd *cobra.Command, _ []string) error {
			params := map[string]any{}
			if catURL != "" {
				params["url"] = catURL
			}
			if keyFile != "" {
				pem, err := os.ReadFile(keyFile)
				if err != nil {
					return usageErr(cmd, "cannot read --public-key-file: "+err.Error())
				}
				params["public_key"] = string(pem)
			}
			return a.fileAction("map.catalogue.set", params, reason, "Map catalogue change")
		},
	}
	set.Flags().StringVar(&catURL, "url", "", "HTTPS address of regions.json (its signature is at the same address plus .sig)")
	set.Flags().StringVar(&keyFile, "public-key-file", "", "PEM file with the Ed25519 public key that signs the catalogue")
	set.Flags().StringVar(&reason, "reason", "", "why, shown to the owner")
	root.AddCommand(set)
	return root
}

func subjectsCommands(a *App) []*cobra.Command {
	root := &cobra.Command{Use: "subjects", Short: "The event subject tree: who may send which messages (read only)"}
	root.AddCommand(&cobra.Command{
		Use:   "list",
		Short: "Every message kind, who may send it, its stream and how long it is kept (GET /v1/subjects)",
		Args:  cobra.NoArgs,
		RunE: func(*cobra.Command, []string) error {
			return a.read("/v1/subjects", func(w io.Writer, v any) error {
				rows := [][]string{}
				for _, k := range list(obj(v)["kinds"]) {
					m := obj(k)
					pubs := map[string]bool{}
					for _, s := range list(m["subjects"]) {
						for _, p := range list(obj(s)["publishers"]) {
							pubs[str(p)] = true
						}
					}
					names := []string{}
					for _, p := range []string{"gateway", "node", "app", "agent"} {
						if pubs[p] {
							names = append(names, p)
						}
					}
					rows = append(rows, []string{sanitize(str(m["kind"])), dash(strings.Join(names, ",")), dash(str(m["stream"])), str(obj(m["retention"])["policy"])})
				}
				return table(w, "KIND\tPUBLISHERS\tSTREAM\tKEPT", rows)
			})
		},
	})
	var publisher, owner string
	check := &cobra.Command{
		Use:   "check SUBJECT [--publisher gateway|node|app|agent] [--owner-id ID]",
		Short: "Would this sender be allowed to publish on SUBJECT? It only answers (GET /v1/subjects/check)",
		Args:  cobra.ExactArgs(1),
		RunE: func(cmd *cobra.Command, args []string) error {
			switch publisher {
			case "gateway", "node", "app", "agent":
			default:
				return usageErr(cmd, "--publisher must be gateway, node, app or agent")
			}
			q := url.Values{"subject": {args[0]}, "publisher": {publisher}}
			if owner != "" {
				q.Set("owner_id", owner)
			}
			return a.read("/v1/subjects/check?"+q.Encode(), func(w io.Writer, v any) error {
				m := obj(v)
				verdict := "not allowed"
				if m["ok"] == true {
					verdict = "allowed"
				}
				return kv(w, [][2]string{{"verdict", verdict}, {"reason", sanitize(str(m["reason"]))}, {"kind", dash(str(m["kind"]))}, {"pattern", dash(str(m["pattern"]))}})
			})
		},
	}
	check.Flags().StringVar(&publisher, "publisher", "app", "who sends: gateway, node, app or agent")
	check.Flags().StringVar(&owner, "owner-id", "", "the sender's own node, app or agent id")
	root.AddCommand(check)
	return []*cobra.Command{root}
}

// mapGB prints bytes as GB with at most two decimals ("20.5 GB").
func mapGB(b float64) string {
	return strings.TrimRight(strings.TrimRight(strconv.FormatFloat(b/1e9, 'f', 2, 64), "0"), ".") + " GB"
}
