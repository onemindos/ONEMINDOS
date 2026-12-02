// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"encoding/json"
	"io"
	"sort"
	"time"

	"github.com/spf13/cobra"
)

type agendaEvent struct {
	ID     string    `json:"id"`
	Title  string    `json:"title"`
	Starts time.Time `json:"starts_at"`
	Ends   time.Time `json:"ends_at"`
}

func calendarAgenda(a *App) *cobra.Command {
	var date string
	var days int
	cmd := &cobra.Command{
		Use:   "agenda",
		Short: "List scheduled Calendar events in a date range",
		Args:  cobra.NoArgs,
		RunE: func(cmd *cobra.Command, _ []string) error {
			if days < 1 || days > 31 {
				return usageErr(cmd, "--days must be between 1 and 31")
			}
			if date == "" {
				date = time.Now().Format(time.DateOnly)
			}
			from, err := time.ParseInLocation(time.DateOnly, date, time.Local)
			if err != nil {
				return usageErr(cmd, "--date must use YYYY-MM-DD")
			}
			raw, err := a.getAll("/v1/builtin-apps/calendar/records")
			if err != nil {
				return err
			}
			events := calendarBetween(list(raw), from, from.AddDate(0, 0, days))
			return a.withJSONOrText(events, func(w io.Writer, _ any) error {
				rows := make([][]string, 0, len(events))
				for _, row := range events {
					rows = append(rows, []string{row.Starts.Local().Format(time.RFC3339),
						row.Ends.Local().Format(time.RFC3339), sanitize(row.Title), row.ID})
				}
				return table(w, "STARTS\tENDS\tTITLE\tID", rows)
			})
		},
	}
	cmd.Flags().StringVar(&date, "date", "", "first date, YYYY-MM-DD in local time (today by default)")
	cmd.Flags().IntVar(&days, "days", 7, "days to include")
	return cmd
}

func calendarBetween(records []any, from, until time.Time) []agendaEvent {
	events := make([]agendaEvent, 0)
	for _, record := range records {
		row := obj(record)
		var body struct {
			Version string    `json:"schema_version"`
			Starts  time.Time `json:"starts_at"`
			Ends    time.Time `json:"ends_at"`
		}
		if json.Unmarshal([]byte(str(row["body"])), &body) != nil || body.Version != "onemind.calendar-event/v1" {
			continue
		}
		if body.Ends.After(body.Starts) && body.Starts.Before(until) && body.Ends.After(from) {
			events = append(events, agendaEvent{ID: str(row["id"]), Title: str(row["title"]), Starts: body.Starts, Ends: body.Ends})
		}
	}
	sort.SliceStable(events, func(i, j int) bool { return events[i].Starts.Before(events[j].Starts) })
	return events
}
