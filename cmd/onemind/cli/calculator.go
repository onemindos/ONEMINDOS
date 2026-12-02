// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"fmt"
	"io"
	"strings"

	"github.com/spf13/cobra"
)

func calculatorCommands(a *App) []*cobra.Command {
	group := &cobra.Command{Use: "calculator", Short: "Calculate on your box"}
	group.AddCommand(&cobra.Command{
		Use: "eval EXPRESSION", Short: "Evaluate decimal arithmetic", Args: cobra.MinimumNArgs(1),
		RunE: func(_ *cobra.Command, args []string) error {
			return a.read("/v1/calculator"+query("expression", strings.Join(args, " ")), func(w io.Writer, data any) error {
				_, err := fmt.Fprintln(w, str(obj(data)["result"]))
				return err
			})
		},
	})
	return []*cobra.Command{group}
}
