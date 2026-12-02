// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"testing"
	"time"
)

func TestCalendarAgendaIncludesEventsOverlappingRange(t *testing.T) {
	from := time.Date(2026, 12, 9, 0, 0, 0, 0, time.UTC)
	records := []any{
		map[string]any{"id": "ends-on-boundary", "body": `{"schema_version":"onemind.calendar-event/v1","starts_at":"2026-12-08T08:00:00Z","ends_at":"2026-12-09T00:00:00Z"}`},
		map[string]any{"id": "scheduled", "body": `{"schema_version":"onemind.calendar-event/v1","starts_at":"2026-12-09T08:00:00Z","ends_at":"2026-12-09T10:00:00Z"}`},
		map[string]any{"id": "overnight", "body": `{"schema_version":"onemind.calendar-event/v1","starts_at":"2026-12-08T08:00:00Z","ends_at":"2026-12-09T02:00:00Z"}`},
		map[string]any{"id": "undated", "body": "Older record"},
	}
	got := calendarBetween(records, from, from.AddDate(0, 0, 1))
	if len(got) != 2 || got[0].ID != "overnight" || got[1].ID != "scheduled" {
		t.Fatalf("agenda: %+v", got)
	}
}
