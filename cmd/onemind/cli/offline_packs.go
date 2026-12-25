// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"fmt"
	"net/http"
	"net/url"
	"strconv"

	"github.com/spf13/cobra"
)

// offlinePacksCommand is `onemind storage packs [FOLDER]`: the signed offline packs on the box's data disk (models,
// books, maps, app images) and whether each is genuine (GET /v1/packs). With a folder it runs the full check, which
// hashes every file (GET /v1/packs/{folder}). Owner only, read only: it never adopts or moves a pack.
func offlinePacksCommand(a *App) *cobra.Command {
	return &cobra.Command{
		Use:   "packs [FOLDER]",
		Short: "Offline packs on this box and whether each is genuine; name one to check every file (owner)",
		Args:  cobra.MaximumNArgs(1),
		RunE: func(_ *cobra.Command, args []string) error {
			c, _, err := a.client()
			if err != nil {
				return err
			}
			if len(args) == 1 {
				var p map[string]any
				if err := c.Do(bg(), http.MethodGet, "/v1/packs/"+url.PathEscape(args[0]), nil, &p); err != nil {
					return err
				}
				if a.G.JSON {
					return printJSON(a.Stdout, p)
				}
				fmt.Fprintf(a.Stdout, "%s: %s\n", sanitize(careStr(p["folder"])), packLine(p))
				files, _ := p["files"].([]any)
				rows := [][]string{}
				for _, x := range files {
					f, _ := x.(map[string]any)
					n, _ := f["size"].(float64)
					rows = append(rows, []string{sanitize(careStr(f["path"])), strconv.FormatFloat(n, 'f', 0, 64), sanitize(careStr(f["spdx"])), sanitize(careStr(f["state"]))})
				}
				if len(rows) == 0 {
					return nil
				}
				return table(a.Stdout, "FILE\tBYTES\tLICENCE\tSTATE", rows)
			}
			var v map[string]any
			if err := c.Do(bg(), http.MethodGet, "/v1/packs", nil, &v); err != nil {
				return err
			}
			if a.G.JSON {
				return printJSON(a.Stdout, v)
			}
			keys, _ := v["trusted_keys"].(float64)
			fmt.Fprintf(a.Stdout, "Packs folder: %s (pack-signing keys trusted by this OS: %d)\n", sanitize(careStr(v["dir"])), int(keys))
			if m := careStr(v["message"]); m != "" {
				fmt.Fprintln(a.Stdout, sanitize(m))
			}
			packs, _ := v["packs"].([]any)
			if len(packs) == 0 {
				return nil
			}
			rows := [][]string{}
			for _, x := range packs {
				p, _ := x.(map[string]any)
				n, _ := p["total_bytes"].(float64)
				size := ""
				if n > 0 {
					size = strconv.FormatFloat(n/1e9, 'f', 2, 64) + " GB"
				}
				rows = append(rows, []string{sanitize(careStr(p["folder"])), sanitize(careStr(p["kind"])), size, packLine(p)})
			}
			return table(a.Stdout, "FOLDER\tKIND\tSIZE\tSTATE", rows)
		},
	}
}

func packLine(p map[string]any) string {
	return sanitize(careStr(p["state"])) + " - " + sanitize(careStr(p["message"]))
}
