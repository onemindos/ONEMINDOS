// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"context"
	"net/http"
	"sort"
	"strings"
	"time"

	"github.com/spf13/cobra"
)

// Lane K2: shell completion that knows the box. `onemind completion bash|zsh|fish` (Cobra's own,
// installed by the image into the vendor completion folders) completes command and flag names;
// this adds values: saved context names for --context, and app ids for `apps info|install|remove`.
// Completion never prompts and never fails loudly: with no box or token it offers nothing.

const completionTimeout = 2 * time.Second

// completeContexts offers the saved context names.
func (a *App) completeContexts(_ *cobra.Command, _ []string, prefix string) ([]string, cobra.ShellCompDirective) {
	cfg, err := loadConfig(a.G.ConfigFile)
	if err != nil {
		return nil, cobra.ShellCompDirectiveNoFileComp
	}
	return filterPrefix(cfg.names(), prefix), cobra.ShellCompDirectiveNoFileComp
}

// completeApps offers app ids from GET /v1/apps. want is "installed", "available" or "" (all).
func (a *App) completeApps(want string) func(*cobra.Command, []string, string) ([]string, cobra.ShellCompDirective) {
	return func(_ *cobra.Command, args []string, prefix string) ([]string, cobra.ShellCompDirective) {
		if len(args) > 0 {
			return nil, cobra.ShellCompDirectiveNoFileComp
		}
		c, _, err := a.client()
		if err != nil {
			return nil, cobra.ShellCompDirectiveNoFileComp
		}
		ctx, cancel := context.WithTimeout(context.Background(), completionTimeout)
		defer cancel()
		var raw []map[string]any
		if err := c.Do(ctx, http.MethodGet, "/v1/apps", nil, &raw); err != nil {
			return nil, cobra.ShellCompDirectiveNoFileComp
		}
		var ids []string
		for _, x := range raw {
			id, _ := x["id"].(string)
			inst, _ := x["installed"].(bool)
			if id == "" || (want == "installed" && !inst) || (want == "available" && inst) {
				continue
			}
			name, _ := x["name"].(string)
			if name != "" {
				id += "\t" + sanitize(name)
			}
			ids = append(ids, id)
		}
		sort.Strings(ids)
		return filterPrefix(ids, prefix), cobra.ShellCompDirectiveNoFileComp
	}
}

func filterPrefix(in []string, prefix string) []string {
	var out []string
	for _, s := range in {
		if strings.HasPrefix(s, prefix) {
			out = append(out, s)
		}
	}
	return out
}

// addDynamicCompletions wires the completers into the finished command tree.
func addDynamicCompletions(root *cobra.Command, a *App) {
	_ = root.RegisterFlagCompletionFunc("context", a.completeContexts)
	if apps, _, err := root.Find([]string{"apps"}); err == nil && apps != nil && apps.Name() == "apps" {
		for name, want := range map[string]string{"info": "", "install": "available", "remove": "installed"} {
			if sub, _, err := apps.Find([]string{name}); err == nil && sub != nil && sub.Name() == name {
				sub.ValidArgsFunction = a.completeApps(want)
			}
		}
	}
}

// commandsCommand is `onemind commands`: the whole command tree as data, so scripts, the
// OneMind shell (K1) and `onemind selftest` (K4) read one list instead of scraping --help.
func commandsCommand(a *App) *cobra.Command {
	return &cobra.Command{
		Use:   "commands",
		Short: "List every command with its one-line help (--json: the tree as data)",
		Args:  cobra.NoArgs,
		RunE: func(cmd *cobra.Command, _ []string) error {
			type entry struct {
				Path  string `json:"path"`
				Short string `json:"short"`
				Leaf  bool   `json:"leaf"`
			}
			var list []entry
			var walk func(c *cobra.Command)
			walk = func(c *cobra.Command) {
				for _, s := range c.Commands() {
					if s.Hidden || s.Name() == "help" || s.Name() == "completion" {
						continue
					}
					list = append(list, entry{strings.TrimPrefix(s.CommandPath(), "onemind "), s.Short, !s.HasSubCommands()})
					walk(s)
				}
			}
			walk(cmd.Root())
			sort.Slice(list, func(i, j int) bool { return list[i].Path < list[j].Path })
			if a.G.JSON {
				return printJSON(a.Stdout, map[string]any{"schema": "onemind.cli.commands/v1", "commands": list})
			}
			rows := make([][]string, 0, len(list))
			for _, e := range list {
				rows = append(rows, []string{e.Path, e.Short})
			}
			return table(a.Stdout, "COMMAND\tWHAT IT DOES", rows)
		},
	}
}
