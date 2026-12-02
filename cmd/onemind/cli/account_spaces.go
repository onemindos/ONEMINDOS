// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"fmt"
	"net/http"

	onemind "github.com/onemindos/onemindos/sdk/go"
	"github.com/spf13/cobra"
)

func accountSpacesCmd(a *App) *cobra.Command {
	group := &cobra.Command{Use: "spaces", Short: "Read or replace your saved Spaces"}
	var printETag bool
	show := &cobra.Command{
		Use:   "show",
		Short: "Show your saved Spaces and active space",
		Args:  cobra.NoArgs,
		RunE: func(cmd *cobra.Command, _ []string) error {
			client, err := a.selectedAccountClient(false)
			if err != nil {
				return err
			}
			var doc onemind.SpacesDocument
			headers, err := client.DoWithHeaders(cmd.Context(), http.MethodGet, "/v1/me/spaces", nil, nil, &doc)
			if err != nil {
				return err
			}
			if printETag {
				fmt.Fprintln(a.Stderr, headers.Get("ETag"))
			}
			return a.printDone(doc, "%d spaces. Active space: %s.", len(doc.Spaces), doc.ActiveSpaceId)
		},
	}
	show.Flags().BoolVar(&printETag, "etag", false, "print the revision to stderr alongside the document")
	var file, match string
	save := &cobra.Command{
		Use:   "save --file spaces.json --if-match ETAG",
		Short: "Replace your Spaces using a revision from show --json --etag",
		Args:  cobra.NoArgs,
		RunE: func(cmd *cobra.Command, _ []string) error {
			doc, err := a.readJSONInput(cmd, file)
			if err != nil {
				return err
			}
			if match == "" {
				return usageErr(cmd, "pass the ETag from show --etag with --if-match")
			}
			client, err := a.selectedAccountClient(false)
			if err != nil {
				return err
			}
			var saved onemind.SpacesDocument
			_, err = client.DoWithHeaders(cmd.Context(), http.MethodPut, "/v1/me/spaces", map[string]string{"If-Match": match}, doc, &saved)
			if err != nil {
				return err
			}
			return a.printDone(saved, "Saved your Spaces.")
		},
	}
	save.Flags().StringVar(&file, "file", "", "the Spaces document, or - for standard input")
	save.Flags().StringVar(&match, "if-match", "", "ETag printed by show --etag")
	editPin := func(remove bool) *cobra.Command {
		cmd := &cobra.Command{Use: "pin DISPLAY_ID SPACE_ID", Short: "Pin one of your Spaces to a display", Args: cobra.ExactArgs(2)}
		if remove {
			cmd.Use, cmd.Short, cmd.Args = "unpin DISPLAY_ID", "Remove a display pin", cobra.ExactArgs(1)
		}
		cmd.RunE = func(cmd *cobra.Command, args []string) error {
			client, err := a.selectedAccountClient(false)
			if err != nil {
				return err
			}
			var doc onemind.SpacesDocument
			headers, err := client.DoWithHeaders(cmd.Context(), http.MethodGet, "/v1/me/spaces", nil, nil, &doc)
			if err != nil {
				return err
			}
			if doc.DisplayPins == nil {
				pins := map[string]any{}
				doc.DisplayPins = &pins
			}
			if remove {
				delete(*doc.DisplayPins, args[0])
			} else {
				(*doc.DisplayPins)[args[0]] = args[1]
			}
			var saved onemind.SpacesDocument
			_, err = client.DoWithHeaders(cmd.Context(), http.MethodPut, "/v1/me/spaces", map[string]string{"If-Match": headers.Get("ETag")}, doc, &saved)
			if err != nil {
				return err
			}
			return a.printDone(saved, "Saved pin settings for %s.", sanitize(args[0]))
		}
		return cmd
	}
	group.AddCommand(show, save, editPin(false), editPin(true))
	return group
}
