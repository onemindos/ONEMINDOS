// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"net/http"
	"strconv"

	"github.com/spf13/cobra"
)

func feedList(a *App) *cobra.Command {
	var event, place, node string
	var limit int
	cmd := &cobra.Command{
		Use:   "list",
		Short: "Read recent box events from the audit log",
		Args:  cobra.NoArgs,
		RunE: func(cmd *cobra.Command, _ []string) error {
			if limit < 1 || limit > 500 {
				return usageErr(cmd, "--limit must be between 1 and 500")
			}
			check, err := a.gwDo(http.MethodGet, "/v1/audit/verify", nil)
			if err != nil {
				return err
			}
			seq, _ := obj(obj(check)["head"])["seq"].(float64)
			filter := query("after_seq", strconv.Itoa(max(0, int(seq)-limit)), "limit", strconv.Itoa(limit),
				"event", event, "place_id", place, "node_id", node)
			return a.getTable("/v1/audit/events"+filter, "SEQ\tWHEN\tKIND", func(row map[string]any) []string {
				return []string{jnum(row["seq"]), str(row["ts"]), sanitize(str(row["event"]))}
			})
		},
	}
	cmd.Flags().StringVar(&event, "kind", "", "event name or glob")
	cmd.Flags().StringVar(&place, "place-id", "", "place ID on the event")
	cmd.Flags().StringVar(&node, "node-id", "", "node ID on the event")
	cmd.Flags().IntVar(&limit, "limit", 200, "number of recent audit entries to inspect")
	return cmd
}
