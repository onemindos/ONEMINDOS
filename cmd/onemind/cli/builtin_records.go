// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"io"
	"net/http"
	"strconv"
	"strings"

	"github.com/spf13/cobra"
)

const builtinRegistryPath = "/v1/builtin-apps"

func builtinRegistryCommand(a *App) *cobra.Command {
	var all bool
	cmd := &cobra.Command{
		Use:   "registry [--all]",
		Short: "List the box's built-in apps and their record commands; --all adds every installed app (Market, custom, desktop)",
		Args:  cobra.NoArgs,
		RunE: func(*cobra.Command, []string) error {
			if all {
				// Market 2.0 task 9: one registry for every app, however it was installed.
				return a.read("/v1/app-registry", func(w io.Writer, value any) error {
					rows := make([][]string, 0, len(list(value)))
					for _, entry := range list(value) {
						app := obj(entry)
						open := obj(app["open"])
						target := str(open["route"])
						if target == "" {
							target = "flatpak " + str(open["flatpak"])
						}
						rows = append(rows, []string{sanitize(str(app["id"])), sanitize(str(app["name"])), str(app["kind"]), sanitize(target), dash(sanitize(str(app["cli"])))})
					}
					return table(w, "ID\tNAME\tKIND\tOPENS\tONEMIND COMMAND", rows)
				})
			}
			return a.read(builtinRegistryPath, func(w io.Writer, value any) error {
				rows := make([][]string, 0, len(list(value)))
				for _, entry := range list(value) {
					app := obj(entry)
					command := str(app["cli_group"])
					if app["state"] == "records" {
						command = "apps records list " + str(app["id"])
					}
					rows = append(rows, []string{str(app["id"]), str(app["name"]), str(app["state"]), dash(command)})
				}
				return table(w, "ID\tNAME\tSTATE\tONEMIND COMMAND", rows)
			})
		},
	}
	cmd.Flags().BoolVar(&all, "all", false, "every app on the box: built-in, Market, custom (Git, Compose, Helm) and desktop")
	return cmd
}

// The generic apps records group discovers every app. These named entry points are
// conveniences for the apps that ship with the box and require no network for --help.
func addBuiltinAppCommands(root *cobra.Command, a *App) {
	groups := make(map[string]*cobra.Command)
	for _, group := range root.Commands() {
		groups[group.Name()] = group
	}
	for _, id := range []string{"notes", "calendar", "contacts", "photos", "wellness",
		"feed", "health", "cameras", "tak", "studio", "legacy", "clock"} {
		group := groups[id]
		if group == nil {
			group = &cobra.Command{Use: id, Short: "Built-in app: " + id}
			root.AddCommand(group)
		}
		if id == "feed" {
			group.AddCommand(feedList(a))
			continue
		}
		if id == "health" {
			group.AddCommand(healthNodes(a))
			continue
		}
		if id == "tak" {
			group.AddCommand(takStatus(a), takBridge(a), takMarkers(a))
			continue
		}
		group.AddCommand(builtinRecordsCommand(a, id))
		if id == "calendar" {
			group.AddCommand(calendarAgenda(a))
		}
		if id == "notes" {
			group.AddCommand(noteAttachmentsCommand(a))
		}
	}
}

func builtinRecordsCommand(a *App, appID string) *cobra.Command {
	group := &cobra.Command{Use: "records", Short: "Read built-in app records or request changes"}
	for _, spec := range []struct {
		name, args, short string
		count             int
	}{
		{"list", "", "List records", 0},
		{"search", " WORDS...", "Search records", 1},
		{"get", " RECORD_ID", "Read one record", 1},
		{"history", " RECORD_ID", "Read a record's saved versions", 1},
	} {
		use, count := spec.name, spec.count
		if appID == "" {
			use += " APP_ID"
			count++
		}
		argsCheck := cobra.ExactArgs(count)
		if spec.name == "search" {
			argsCheck = cobra.MinimumNArgs(count)
		}
		var limit int
		var cursor, place, tag string
		cmd := &cobra.Command{
			Use:   use + spec.args,
			Short: spec.short,
			Args:  argsCheck,
			RunE: func(cmd *cobra.Command, args []string) error {
				id, args := builtinAppArgs(appID, args)
				path := builtinRegistryPath + "/" + pathID(id) + "/records"
				var words string
				switch spec.name {
				case "search":
					words = strings.TrimSpace(strings.Join(args, " "))
					if words == "" {
						return usageErr(cmd, "give words to search for")
					}
				case "get":
					return a.read(path+"/"+pathID(args[0]), printBuiltinRecord)
				case "history":
					path += "/" + pathID(args[0]) + "/history"
				}
				path += query("q", words, "limit", strconv.Itoa(limit), "cursor", cursor, "place_id", place, "tag", tag)
				return a.getTable(path, "ID\tKIND\tTITLE\tVERSION\tUPDATED", func(r map[string]any) []string {
					return []string{str(r["id"]), str(r["kind"]), str(r["title"]), jnum(r["version"]), str(r["updated_at"])}
				})
			},
		}
		if spec.name != "get" {
			cmd.Flags().IntVar(&limit, "limit", 50, "records per page; every page is fetched")
			cmd.Flags().StringVar(&cursor, "cursor", "", "cursor of the first page to fetch")
		}
		if spec.name == "list" || spec.name == "search" {
			cmd.Flags().StringVar(&place, "place", "", "filter by exact place ID")
			cmd.Flags().StringVar(&tag, "tag", "", "filter by exact tag, ignoring case")
		}
		group.AddCommand(cmd)
	}
	for _, name := range []string{"create", "update", "delete"} {
		group.AddCommand(builtinRecordChangeCommand(a, appID, name))
	}
	return group
}

func builtinAppArgs(appID string, args []string) (string, []string) {
	if appID == "" {
		return args[0], args[1:]
	}
	return appID, args
}

func builtinRecordChangeCommand(a *App, appID, change string) *cobra.Command {
	use, count := change, 0
	if appID == "" {
		use += " APP_ID"
		count++
	}
	if change != "create" {
		use += " RECORD_ID"
		count++
	}
	var file string
	var version int
	cmd := &cobra.Command{
		Use:   use,
		Short: "Request an owner-approved record " + change,
		Args:  cobra.ExactArgs(count),
		RunE: func(cmd *cobra.Command, args []string) error {
			id, args := builtinAppArgs(appID, args)
			body := map[string]any{"change": change}
			if len(args) != 0 {
				body["record_id"] = args[0]
			}
			if change == "delete" {
				if version < 1 {
					return usageErr(cmd, "give the current record version with --version")
				}
				body["version"] = version
			} else {
				if file == "-" && a.G.TokenStdin {
					return usageErr(cmd, "--file - cannot share stdin with --token-stdin")
				}
				record, err := a.readJSONInput(cmd, file)
				if err != nil {
					return err
				}
				body["record"] = record
			}
			v, err := a.gwDoKeyed(http.MethodPost, "/v1/builtin-apps/"+pathID(id)+"/record-requests", freshKey(), body)
			if err != nil {
				return err
			}
			return a.printRequested("record "+change, v)
		},
	}
	if change == "delete" {
		cmd.Flags().IntVar(&version, "version", 0, "current record version (required)")
	} else {
		cmd.Flags().StringVar(&file, "file", "", "record JSON file, or - for standard input (required)")
	}
	return cmd
}

func printBuiltinRecord(w io.Writer, value any) error {
	r := obj(value)
	if err := kv(w, [][2]string{{"id", str(r["id"])}, {"title", str(r["title"])}, {"kind", str(r["kind"])},
		{"version", jnum(r["version"])}, {"updated", str(r["updated_at"])}, {"author", str(r["author"])},
		{"place", dash(str(r["place_id"]))}, {"node", dash(str(r["node_id"]))}, {"tags", joinStrs(r["tags"], 0)}}); err != nil {
		return err
	}
	untrustedBlock(w, "Record body", str(r["body"]))
	return nil
}
