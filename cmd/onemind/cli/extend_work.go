// SPDX-License-Identifier: Apache-2.0

package cli

// onemind work capture and work notes section-rename: the two Work writes that had a route and no
// command. Capture files one task from flags (no quick-add line to parse); a retry with the same
// --idempotency-key gives back the same task. Rename changes a section's name only.

import (
	"fmt"
	"net/http"
	"time"

	"github.com/spf13/cobra"
)

func init() {
	extend(workCaptureCommands, "work")
	extend(workSectionRenameCommands, "work", "notes")
}

func workCaptureCommands(a *App) []*cobra.Command {
	var project, section, body, due, status, key string
	var priority int
	var labels []string
	c := &cobra.Command{
		Use:   "capture TITLE",
		Short: "Add one task from flags: a project, section, notes, due time, labels, priority (POST /v1/work/capture)",
		Args:  cobra.MinimumNArgs(1),
		RunE: func(cmd *cobra.Command, args []string) error {
			req := map[string]any{"title": joinArgs(args)}
			f := cmd.Flags()
			if project != "" {
				req["project_id"] = project
			}
			if section != "" {
				req["section_id"] = section
			}
			if f.Changed("body") {
				req["body"] = body
			}
			if f.Changed("priority") {
				if priority < 1 || priority > 4 {
					return usageErr(cmd, "--priority is 1 (most urgent) to 4")
				}
				req["priority"] = priority
			}
			if due != "" {
				t, err := time.Parse(time.RFC3339, due)
				if err != nil {
					return usageErr(cmd, "--due is a time like 2026-12-01T17:00:00Z")
				}
				req["due_at"] = t.UTC().Format(time.RFC3339)
			}
			if status != "" {
				if status != "todo" && status != "in_progress" && status != "done" {
					return usageErr(cmd, "--status is todo, in_progress or done")
				}
				req["status"] = status
			}
			if len(labels) > 0 {
				req["labels"] = labels
			}
			if key == "" {
				key = freshKey()
			}
			v, err := a.gwDoKeyed(http.MethodPost, "/v1/work/capture", key, req)
			if err != nil {
				return err
			}
			t := obj(v)
			return a.printDone(v, "Added %s: %s (project %s)", str(t["id"]), sanitize(str(t["title"])), str(t["project_id"]))
		},
	}
	c.Flags().StringVar(&project, "project", "", "project id (default: your inbox)")
	c.Flags().StringVar(&section, "section", "", "section id inside the project")
	c.Flags().StringVar(&body, "body", "", "notes for the task")
	c.Flags().IntVar(&priority, "priority", 4, "1 (most urgent) to 4")
	c.Flags().StringVar(&due, "due", "", "due time (RFC 3339)")
	c.Flags().StringVar(&status, "status", "", "todo, in_progress or done")
	c.Flags().StringArrayVar(&labels, "label", nil, "a label (repeat for more)")
	c.Flags().StringVar(&key, "idempotency-key", "", "send the same key again to retry without adding a second task")
	return []*cobra.Command{c}
}

func workSectionRenameCommands(a *App) []*cobra.Command {
	return []*cobra.Command{{
		Use:   "section-rename PROJECT_ID SECTION_ID NAME",
		Short: "Rename a section (PATCH /v1/work/projects/ID/sections/ID)",
		Args:  cobra.MinimumNArgs(3),
		RunE: func(_ *cobra.Command, args []string) error {
			v, err := a.gwDo(http.MethodPatch, idPath("/v1/work/projects/{project_id}/sections/{section_id}", args[0], args[1]), map[string]any{"name": joinArgs(args[2:])})
			if err != nil {
				return err
			}
			return a.printDone(v, "Renamed %s to %s", args[1], sanitize(str(obj(v)["name"])))
		},
	}}
}

var _ = fmt.Sprint
