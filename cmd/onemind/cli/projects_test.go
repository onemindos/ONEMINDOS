// SPDX-License-Identifier: Apache-2.0

package cli

import "testing"

func TestProjectsCLIUsesWorkForPlaceLinks(t *testing.T) {
	const projects = "/v1/work/projects"
	g := newRouteGW(t, map[string]func(map[string]any) (int, any){
		"POST " + projects: func(body map[string]any) (int, any) {
			return 201, map[string]any{"id": "prj_1", "name": body["name"], "place_id": body["place_id"]}
		},
		"PATCH " + projects + "/prj_1": func(body map[string]any) (int, any) {
			return 200, map[string]any{"id": "prj_1", "name": "Workshop", "place_id": body["place_id"]}
		},
	})
	r := run(t, "", false, "projects", "project-create", "Workshop", "--place", "yard")
	if r.code != 0 {
		t.Fatalf("project create: %+v", r)
	}
	sent := g.sent("POST", projects)
	if len(sent) != 1 || sent[0].idem == "" || sent[0].body["name"] != "Workshop" || sent[0].body["place_id"] != "yard" {
		t.Fatalf("project create calls: %+v", sent)
	}
	r = run(t, "", false, "work", "project-edit", "prj_1", "--place", "")
	if r.code != 0 {
		t.Fatalf("project edit: %+v", r)
	}
	edits := g.sent("PATCH", projects+"/prj_1")
	if len(edits) != 1 {
		t.Fatalf("project edit calls: %+v", edits)
	}
	if place, ok := edits[0].body["place_id"]; !ok || place != nil {
		t.Fatalf("project place was not cleared: %+v", edits)
	}
}
