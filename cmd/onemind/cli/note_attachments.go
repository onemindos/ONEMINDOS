// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"encoding/base64"
	"io"
	"net/http"
	"os"
	"path/filepath"

	"github.com/spf13/cobra"
)

func noteAttachmentsCommand(a *App) *cobra.Command {
	group := &cobra.Command{Use: "attachments", Short: "Manage files attached to Notes"}
	group.AddCommand(&cobra.Command{
		Use:   "list NOTE_ID",
		Short: "List a note's attachments",
		Args:  cobra.ExactArgs(1),
		RunE: func(_ *cobra.Command, args []string) error {
			return a.getTable("/v1/builtin-apps/notes/records/"+pathID(args[0])+"/attachments", "ID\tNAME\tBYTES", func(r map[string]any) []string {
				return []string{str(r["id"]), str(r["name"]), jnum(r["size"])}
			})
		},
	})
	group.AddCommand(&cobra.Command{
		Use:   "add NOTE_ID FILE",
		Short: "Attach a file to a note you wrote",
		Args:  cobra.ExactArgs(2),
		RunE: func(cmd *cobra.Command, args []string) error {
			const limit = 180 << 10
			file, err := os.Open(args[1])
			if err != nil {
				return err
			}
			defer file.Close()
			content, err := io.ReadAll(io.LimitReader(file, limit+1))
			if err != nil {
				return err
			}
			if len(content) == 0 || len(content) > limit {
				return usageErr(cmd, "choose a file between 1 byte and 180 KiB")
			}
			body := map[string]string{"name": filepath.Base(args[1]), "content_b64": base64.StdEncoding.EncodeToString(content)}
			value, err := a.gwDoKeyed(http.MethodPost, "/v1/builtin-apps/notes/records/"+pathID(args[0])+"/attachments", freshKey(), body)
			if err != nil {
				return err
			}
			return a.withJSONOrText(value, func(w io.Writer, value any) error {
				r := obj(value)
				return kv(w, [][2]string{{"id", str(r["id"])}, {"name", str(r["name"])}, {"bytes", jnum(r["size"])}})
			})
		},
	})
	return group
}
