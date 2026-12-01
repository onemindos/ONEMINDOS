// SPDX-License-Identifier: Apache-2.0

package cli

import "github.com/spf13/cobra"

func boardsCommands(a *App) []*cobra.Command {
	app := &cobra.Command{Use: "boards", Short: "Read Boards drawings and request approved changes"}
	app.AddCommand(builtinRecordsCommand(a, "boards"))
	return []*cobra.Command{app}
}

func init() { groups = append(groups, boardsCommands) }
