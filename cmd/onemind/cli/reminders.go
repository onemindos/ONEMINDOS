// SPDX-License-Identifier: Apache-2.0

package cli

// onemind reminders: the first app on OneMind Sync (D-033, docs/design/SYNC.md). The CLI is one more
// device of the signed-in person: it reads the feed (GET /v1/sync/reminders/changes) to its end and
// sends changes (POST /v1/sync/reminders/push), each with its own idempotency key and the version it
// saw, so a change made elsewhere meanwhile is kept as a conflict copy, never overwritten. Item ids are
// UUIDs made here (D-037). Only a person syncs: an agent token is refused by the gateway (403).

import (
	"crypto/rand"
	"encoding/hex"
	"fmt"
	"io"
	"net/http"
	"net/url"
	"sort"
	"strings"
	"time"

	"github.com/spf13/cobra"
)

const (
	remindersFeed = "/v1/sync/reminders/changes"
	remindersPush = "/v1/sync/reminders/push"
	remindersPage = 500
)

type reminder struct {
	ID         string         `json:"id"`
	Version    int            `json:"version"`
	ConflictOf string         `json:"conflict_of,omitempty"`
	OriginHub  string         `json:"origin_hub"`
	ChangedAt  string         `json:"changed_at"`
	Data       map[string]any `json:"data"`
}

func remindersCommands(a *App) []*cobra.Command {
	root := &cobra.Command{Use: "reminders", Short: "Your own reminders, synced to every device through OneMind Sync"}
	var all bool
	ls := &cobra.Command{
		Use:   "list",
		Short: "Your reminders, read from the sync feed (GET /v1/sync/reminders/changes)",
		Args:  cobra.NoArgs,
		RunE: func(*cobra.Command, []string) error {
			items, err := a.remindersNow()
			if err != nil {
				return err
			}
			shown := []reminder{}
			for _, r := range items {
				if all || r.Data["done"] != true {
					shown = append(shown, r)
				}
			}
			return a.withJSONOrText(shown, func(w io.Writer, _ any) error {
				if len(shown) == 0 {
					_, err := fmt.Fprintln(w, "No reminders. Add one: onemind reminders add \"Buy milk\"")
					return err
				}
				rows := [][]string{}
				for _, r := range shown {
					note := ""
					if r.ConflictOf != "" {
						note = "conflict copy of " + shortID(r.ConflictOf)
					}
					rows = append(rows, []string{shortID(r.ID), doneMark(r.Data["done"]), sanitize(str(r.Data["title"])), dash(sanitize(str(r.Data["due_at"]))), note})
				}
				return table(w, "ID\tDONE\tTITLE\tDUE\tNOTE", rows)
			})
		},
	}
	ls.Flags().BoolVar(&all, "all", false, "include done reminders")

	var due string
	add := &cobra.Command{
		Use:   "add TITLE",
		Short: "Add a reminder (POST /v1/sync/reminders/push)",
		Args:  cobra.ExactArgs(1),
		RunE: func(_ *cobra.Command, args []string) error {
			data := map[string]any{"title": args[0], "done": false}
			if due != "" {
				if _, err := time.Parse(time.RFC3339, due); err != nil {
					return exitWith(ExitUsage, "usage", "--due needs an RFC 3339 time with a time zone, e.g. 2026-12-24T09:00:00-05:00")
				}
				data["due_at"] = due
			}
			id, err := newUUID()
			if err != nil {
				return err
			}
			return a.reminderPush(map[string]any{"item_id": id, "op": "upsert", "base_version": nil, "data": data}, "Added")
		},
	}
	add.Flags().StringVar(&due, "due", "", "when it is due (RFC 3339, with a time zone)")

	setDone := func(use, short string, done bool) *cobra.Command {
		return &cobra.Command{
			Use: use + " ID", Short: short, Args: cobra.ExactArgs(1),
			RunE: func(_ *cobra.Command, args []string) error {
				r, err := a.findReminder(args[0])
				if err != nil {
					return err
				}
				data := map[string]any{"title": r.Data["title"], "done": done}
				if d, ok := r.Data["due_at"]; ok && d != nil {
					data["due_at"] = d
				}
				return a.reminderPush(map[string]any{"item_id": r.ID, "op": "upsert", "base_version": r.Version, "data": data}, "Saved")
			},
		}
	}
	rm := &cobra.Command{
		Use: "remove ID", Short: "Delete a reminder on every device (POST /v1/sync/reminders/push)", Args: cobra.ExactArgs(1),
		RunE: func(_ *cobra.Command, args []string) error {
			r, err := a.findReminder(args[0])
			if err != nil {
				return err
			}
			return a.reminderPush(map[string]any{"item_id": r.ID, "op": "delete", "base_version": r.Version}, "Removed")
		},
	}
	root.AddCommand(ls, add, setDone("done", "Mark a reminder done", true), setDone("undone", "Mark a reminder not done", false), rm)
	return []*cobra.Command{root}
}

// remindersNow reads the whole feed and keeps each item's newest change: what a device holds after syncing.
func (a *App) remindersNow() ([]reminder, error) {
	latest := map[string]reminder{}
	gone := map[string]bool{}
	cursor := ""
	for {
		q := url.Values{"limit": {fmt.Sprint(remindersPage)}}
		if cursor != "" {
			q.Set("cursor", cursor)
		}
		v, err := a.gwDo(http.MethodGet, remindersFeed+"?"+q.Encode(), nil)
		if err != nil {
			return nil, err
		}
		page := list(v)
		for _, c := range page {
			m := obj(c)
			id := str(m["item_id"])
			cursor = str(m["cursor"])
			if m["deleted"] == true {
				gone[id] = true
				delete(latest, id)
				continue
			}
			delete(gone, id)
			ver, _ := m["version"].(float64)
			latest[id] = reminder{ID: id, Version: int(ver), ConflictOf: str(m["conflict_of"]), OriginHub: str(m["origin_hub"]),
				ChangedAt: str(m["changed_at"]), Data: obj(m["data"])}
		}
		if len(page) < remindersPage {
			break
		}
	}
	out := make([]reminder, 0, len(latest))
	for _, r := range latest {
		out = append(out, r)
	}
	sort.Slice(out, func(i, j int) bool {
		di, dj := str(out[i].Data["due_at"]), str(out[j].Data["due_at"])
		if (di == "") != (dj == "") {
			return di != "" // reminders with a due time first
		}
		if di != dj {
			return di < dj
		}
		return out[i].ID < out[j].ID
	})
	return out, nil
}

// findReminder accepts a full id or a unique start of one (the 8 characters `list` shows).
func (a *App) findReminder(id string) (reminder, error) {
	id = strings.ToLower(strings.TrimSpace(id))
	items, err := a.remindersNow()
	if err != nil {
		return reminder{}, err
	}
	var hit []reminder
	for _, r := range items {
		if r.ID == id || shortID(r.ID) == id {
			return r, nil
		}
		if id != "" && strings.HasPrefix(r.ID, id) {
			hit = append(hit, r)
		}
	}
	switch len(hit) {
	case 1:
		return hit[0], nil
	case 0:
		return reminder{}, exitWith(ExitNotFound, "not_found", "no reminder with id "+sanitize(id)+": see onemind reminders list --all")
	default:
		return reminder{}, exitWith(ExitUsage, "usage", fmt.Sprintf("%d reminders start with %s: give more of the id", len(hit), sanitize(id)))
	}
}

// reminderPush sends one change with a fresh idempotency key and says what the box did with it.
func (a *App) reminderPush(op map[string]any, done string) error {
	key := make([]byte, 12)
	if _, err := rand.Read(key); err != nil {
		return err
	}
	op["key"] = "cli-" + hex.EncodeToString(key)
	v, err := a.gwDo(http.MethodPost, remindersPush, map[string]any{"ops": []any{op}})
	if err != nil {
		return err
	}
	results := list(obj(v)["results"])
	if a.G.JSON {
		return printJSON(a.Stdout, v)
	}
	if len(results) != 1 {
		return fmt.Errorf("the box answered %d results for one change", len(results))
	}
	res := obj(results[0])
	if str(res["status"]) == "conflict" {
		if str(res["conflict_of"]) != "" {
			fmt.Fprintf(a.Stdout, "Kept both: another device changed it first, so your change is saved as %s.\n", shortID(str(res["item_id"])))
		} else {
			fmt.Fprintln(a.Stdout, "Not removed: another device changed it first, so the newer version stays.")
		}
		return nil
	}
	fmt.Fprintf(a.Stdout, "%s %s.\n", done, shortID(str(res["item_id"])))
	return nil
}

// newUUID makes a random (version 4) UUID in lower case: the item id D-037 asks every device to make.
func newUUID() (string, error) {
	b := make([]byte, 16)
	if _, err := rand.Read(b); err != nil {
		return "", err
	}
	b[6] = b[6]&0x0f | 0x40
	b[8] = b[8]&0x3f | 0x80
	h := hex.EncodeToString(b)
	return h[0:8] + "-" + h[8:12] + "-" + h[12:16] + "-" + h[16:20] + "-" + h[20:], nil
}

// shortID is how list shows an id: its first 8 characters, plus the copy's own suffix for a conflict copy
// (whose first 8 are its original's). findReminder accepts this form back.
func shortID(id string) string {
	if i := strings.Index(id, "-conflict-"); i >= 0 && len(id) > 8 {
		return id[:8] + id[i:]
	}
	if len(id) > 8 {
		return id[:8]
	}
	return id
}

func doneMark(v any) string {
	if v == true {
		return "yes"
	}
	return "-"
}
