// SPDX-License-Identifier: Apache-2.0

package cli

// Commands that belong inside a group another file builds (`work notes`, `backup copy`, `users`,
// `notify channel`, ...). An extension names the group by its path of command names and builds the
// subcommands; applyExtensions hangs them on after every group exists. A group that is not there
// (a build without it) just gets nothing, never a panic.

import "github.com/spf13/cobra"

type extension struct {
	path  []string
	build func(a *App) []*cobra.Command
}

var extensions []extension

func extend(build func(a *App) []*cobra.Command, path ...string) {
	extensions = append(extensions, extension{path: path, build: build})
}

func applyExtensions(root *cobra.Command, a *App) {
	for _, e := range extensions {
		parent := root
		for _, name := range e.path {
			var next *cobra.Command
			for _, c := range parent.Commands() {
				if c.Name() == name {
					next = c
					break
				}
			}
			if next == nil {
				parent = nil
				break
			}
			parent = next
		}
		if parent != nil {
			parent.AddCommand(e.build(a)...)
		}
	}
}
