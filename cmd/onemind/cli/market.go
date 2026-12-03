// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"fmt"
	"io"
	"net/http"
	"strings"

	"github.com/spf13/cobra"
)

// marketCommands is `onemind market catalogue|updates` (Market 2.0 task 6): the signed catalogue as upstream image
// references, and the app updates the box proposes from it. Proposing only files app.update requests; an owner
// approves each one in Approvals (or a standing rule they made covers it).
func marketCommands(a *App) []*cobra.Command {
	m := &cobra.Command{Use: "market", Short: "The signed Market catalogue and the app updates the box proposes"}
	m.AddCommand(&cobra.Command{
		Use:   "catalogue",
		Short: "Apps the signed OS image or catalog channel offers, with each image's reference, tag and digest",
		Args:  cobra.NoArgs,
		RunE: func(*cobra.Command, []string) error {
			return a.getTable("/v1/market/catalogue", "APP\tVERSION\tSIGNED BY\tIMAGES", func(r map[string]any) []string {
				var images []string
				for _, i := range list(r["images"]) {
					img := obj(i)
					images = append(images, sanitize(str(img["ref"]))+":"+sanitize(str(img["tag"]))+"@"+shortDigest(str(img["digest"])))
				}
				return []string{sanitize(str(r["id"])), dash(sanitize(str(r["version"]))), str(r["signed_by"]), strings.Join(images, " ")}
			})
		},
	})
	var propose bool
	updates := &cobra.Command{
		Use:   "updates [--propose]",
		Short: "Installed apps the signed catalogue has an update for; --propose files the requests now (owner)",
		Args:  cobra.NoArgs,
		RunE: func(*cobra.Command, []string) error {
			if propose {
				v, err := a.gwDo(http.MethodPost, "/v1/market/updates/propose", map[string]any{})
				if err != nil {
					return err
				}
				return a.withJSONOrText(v, func(w io.Writer, v any) error {
					res := obj(v)
					for _, f := range list(res["filed"]) {
						fmt.Fprintf(w, "Requested the update of %s (%s); an owner approves it in Approvals.\n", sanitize(str(obj(f)["app_id"])), str(obj(f)["action_id"]))
					}
					for _, s := range list(res["skipped"]) {
						fmt.Fprintf(w, "Not requested: %s (%s)\n", sanitize(str(obj(s)["app_id"])), sanitize(str(obj(s)["reason"])))
					}
					if len(list(res["filed"]))+len(list(res["skipped"])) == 0 {
						fmt.Fprintln(w, "Every installed app runs what the signed catalogue offers.")
					}
					return nil
				})
			}
			return a.getTable("/v1/market/updates", "APP\tFROM\tTO\tVERDICT\tREQUEST", func(r map[string]any) []string {
				verdict := str(r["verdict"])
				if r["reason"] != nil {
					verdict += ": " + sanitize(str(r["reason"]))
				}
				return []string{sanitize(str(r["app_id"])), dash(sanitize(str(r["from_version"]))), dash(sanitize(str(r["to_version"]))), verdict, dash(str(r["action_id"]))}
			})
		},
	}
	updates.Flags().BoolVar(&propose, "propose", false, "file the app.update requests now instead of at the next check")
	m.AddCommand(updates)
	return []*cobra.Command{m}
}

func shortDigest(d string) string {
	d = strings.TrimPrefix(d, "sha256:")
	if len(d) > 12 {
		return d[:12]
	}
	return dash(d)
}

func init() { groups = append(groups, marketCommands) }
