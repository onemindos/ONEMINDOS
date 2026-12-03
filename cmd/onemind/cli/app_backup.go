// SPDX-License-Identifier: Apache-2.0

package cli

// onemind apps backup APP_ID: where one app is backed up from (the hub, or the worker machine it runs on) and
// what that machine last reported (GET /v1/backups/apps/{app_id}; Market 3.0 task 10). A read; it changes nothing.

import (
	"io"
	"net/url"

	"github.com/spf13/cobra"
)

func appBackupCommand(a *App) *cobra.Command {
	return &cobra.Command{
		Use:   "backup APP_ID",
		Short: "Where the app is backed up from and what that machine last reported (GET /v1/backups/apps/{app_id})",
		Args:  cobra.ExactArgs(1),
		RunE: func(_ *cobra.Command, args []string) error {
			return a.read("/v1/backups/apps/"+url.PathEscape(args[0]), func(w io.Writer, v any) error {
				m := obj(v)
				facts := [][2]string{{"App", str(m["app_id"])}, {"State", str(m["state"])}}
				if str(m["where"]) == "machine" {
					facts = append(facts, [2]string{"Machine", dash(str(m["node_id"]))},
						[2]string{"Its last run", dash(str(m["last_run_at"]))}, [2]string{"Result", dash(str(m["last_result"]))},
						[2]string{"Hub last asked it", dash(str(m["last_job_sent_at"]))})
				} else {
					facts = append(facts, [2]string{"Machine", "the hub"})
				}
				if reason := str(m["reason"]); reason != "" {
					facts = append(facts, [2]string{"Note", reason})
				}
				return kv(w, facts)
			})
		},
	}
}
