// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"strings"
	"testing"
)

func TestKitsInstallFilesOneRequestAndShowsTheCard(t *testing.T) {
	action := map[string]any{"id": "act_kit1", "type": "kit.install", "state": "awaiting_approval", "plan": map[string]any{
		"summary": "Install 2 apps from Home kit under one approval: Kiwix, Notes.",
		"apps": []any{
			map[string]any{"order": 1, "app_id": "kiwix", "version": "3.7", "action": "install", "licence_class": "L1",
				"risk": map[string]any{"level": "amber"}, "images": []any{"ghcr.io/kiwix@sha256:aa"}},
			map[string]any{"order": 2, "app_id": "wiki", "action": "already_installed"},
		},
		"risks":    []any{map[string]any{"app_id": "kiwix", "level": "amber", "text": "2 HIGH vulnerabilities with a fix available."}},
		"warnings": []any{"Apps are installed one at a time in this order."},
	}}
	g := newRouteGW(t, map[string]func(map[string]any) (int, any){
		"POST /v1/kits/home-kit/install": func(map[string]any) (int, any) { return 202, action },
	})
	r := run(t, "", false, "kits", "install", "home-kit", "--app", "kiwix,wiki")
	if r.code != 0 {
		t.Fatalf("%+v", r)
	}
	for _, want := range []string{"Install 2 apps", "kiwix", "already installed, left alone", "risk amber, kiwix: 2 HIGH",
		"onemind actions approve act_kit1"} {
		if !strings.Contains(r.out, want) {
			t.Fatalf("missing %q in:\n%s", want, r.out)
		}
	}
	sent := g.sent("POST", "/v1/kits/home-kit/install")
	if len(sent) != 1 {
		t.Fatalf("sent %d kit requests", len(sent))
	}
	if apps, _ := sent[0].body["apps"].([]any); len(apps) != 2 || apps[0] != "kiwix" || apps[1] != "wiki" {
		t.Fatalf("body %v", sent[0].body)
	}
	if sent[0].idem == "" {
		t.Fatal("no Idempotency-Key: a repeat would file a second kit request")
	}
	if n := len(g.sent("POST", "/v1/actions/act_kit1/approve")); n != 0 {
		t.Fatalf("the CLI approved the kit itself (%d calls)", n)
	}
}

func TestKitsListsLikeAppsKits(t *testing.T) {
	kit := map[string]any{"id": "home-kit", "name": "Home kit", "apps": []any{
		map[string]any{"id": "kiwix", "optional": false, "status": "not_installed", "risk": "green", "in_catalog": true}}}
	newRouteGW(t, map[string]func(map[string]any) (int, any){
		"GET /v1/kits": func(map[string]any) (int, any) { return 200, []any{kit} },
	})
	r := run(t, "", false, "kits")
	if r.code != 0 || !strings.Contains(r.out, "kiwix") || !strings.Contains(r.out, "green") {
		t.Fatalf("%+v", r)
	}
}
