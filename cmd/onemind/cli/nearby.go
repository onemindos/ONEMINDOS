// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"fmt"
	"io"
	"net/http"

	"github.com/spf13/cobra"
)

func nearbyCommand(a *App) *cobra.Command {
	root := &cobra.Command{Use: "nearby", Short: "Offer a file to a signed-in nearby recipient"}
	root.AddCommand(&cobra.Command{
		Use: "list", Short: "List your nearby file offers and eligible recipients", Args: cobra.NoArgs,
		RunE: func(*cobra.Command, []string) error {
			return a.read("/v1/nearby-share", func(w io.Writer, value any) error {
				m := obj(value)
				if _, err := fmt.Fprintln(w, "Recipients"); err != nil {
					return err
				}
				people := [][]string{}
				for _, row := range list(m["people"]) {
					got := obj(row)
					people = append(people, []string{str(got["id"]), sanitize(str(got["name"]))})
				}
				if err := table(w, "ID\tNAME", people); err != nil {
					return err
				}
				if _, err := fmt.Fprintln(w, "\nFile offers"); err != nil {
					return err
				}
				offers := [][]string{}
				for _, row := range list(m["offers"]) {
					got := obj(row)
					offers = append(offers, []string{str(got["id"]), sanitize(str(got["name"])), str(got["state"])})
				}
				return table(w, "ID\tFILE\tSTATE", offers)
			})
		},
	})
	root.AddCommand(&cobra.Command{
		Use: "offer RECIPIENT ROOT PATH", Short: "Ask a recipient to accept a copy of a Files item",
		Args: cobra.ExactArgs(3),
		RunE: func(_ *cobra.Command, args []string) error {
			to, root, path := args[0], args[1], args[2]
			v, err := a.gwDoKeyed(http.MethodPost, "/v1/nearby-share", idemKey("cli-nearby-", to, root, path),
				map[string]any{"action": "offer", "to": to, "root": root, "path": path})
			if err != nil {
				return err
			}
			return a.withJSONOrText(v, func(w io.Writer, _ any) error {
				_, err := fmt.Fprintln(w, "The recipient can review the offer in Nearby Share.")
				return err
			})
		},
	})
	return root
}
