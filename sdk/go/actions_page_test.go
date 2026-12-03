// SPDX-License-Identifier: Apache-2.0

package onemind

import (
	"context"
	"net/http"
	"testing"
)

// The gateway pages GET /v1/actions: ListAll must follow Link rel="next" cursors and pass the state filter.
func TestActionsListAllFollowsCursors(t *testing.T) {
	var queries []string
	c := newTest(t, func(w http.ResponseWriter, r *http.Request) {
		queries = append(queries, r.URL.RawQuery)
		w.Header().Set("Content-Type", "application/json")
		switch r.URL.Query().Get("cursor") {
		case "":
			w.Header().Set("Link", `</v1/actions?limit=2&state=awaiting_approval&cursor=c1>; rel="next"`)
			_, _ = w.Write([]byte(`[{"id":"a3"},{"id":"a2"}]`))
		default:
			_, _ = w.Write([]byte(`[{"id":"a1"}]`))
		}
	})
	got, err := c.Actions.ListAll(context.Background(), ActionsQuery{State: "awaiting_approval", Limit: 2}, 0)
	if err != nil {
		t.Fatal(err)
	}
	if len(got) != 3 || got[0].Id != "a3" || got[2].Id != "a1" {
		t.Fatalf("got %+v", got)
	}
	if len(queries) != 2 || queries[0] != "limit=2&state=awaiting_approval" || queries[1] != "cursor=c1&limit=2&state=awaiting_approval" {
		t.Fatalf("queries %v", queries)
	}
	capped, err := c.Actions.ListAll(context.Background(), ActionsQuery{Limit: 2}, 1)
	if err != nil || len(capped) != 1 {
		t.Fatalf("max not applied: %v %v", capped, err)
	}
}
