// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"encoding/base64"
	"fmt"
	"strings"
	"testing"
)

func TestVaultCLIListsMetadataAndFilesSealedChanges(t *testing.T) {
	const path = "/v1/vault/credentials"
	g := newRouteGW(t, map[string]func(map[string]any) (int, any){
		"GET " + path: func(map[string]any) (int, any) {
			return 200, []any{map[string]any{"name": "fixture", "version": 1}}
		},
		"POST " + path: func(map[string]any) (int, any) {
			return 202, map[string]any{"id": "act_fixture", "state": "awaiting_approval"}
		},
	})
	if r := run(t, "", false, "vault", "list"); r.code != 0 || !strings.Contains(r.out, "fixture") {
		t.Fatalf("list: %+v", r)
	}
	if r := run(t, `{"value":"fixture input only"}`, false, "vault", "add", "fixture", "--sealed-file", "-"); r.code != ExitUsage {
		t.Fatalf("unsealed input: %+v", r)
	}
	sealed := fmt.Sprintf(`{"alg":"X25519-AES256GCM","epk":"%s","ct":"%s"}`, base64.RawURLEncoding.EncodeToString(make([]byte, 32)),
		base64.RawURLEncoding.EncodeToString(make([]byte, 28)))
	for _, args := range [][]string{{"vault", "add", "fixture"}, {"vault", "rotate", "fixture", "1"}} {
		if r := run(t, sealed, false, append(args, "--sealed-file", "-")...); r.code != 0 || !strings.Contains(r.out, "Waiting for an owner") {
			t.Fatalf("file sealed change: %+v", r)
		}
	}
	sent := g.sent("POST", path)
	if len(sent) != 2 || sent[0].body["expected_version"] != float64(0) ||
		sent[1].body["expected_version"] != float64(1) || sent[0].idem == "" || sent[1].idem == "" {
		t.Fatalf("approval requests: %+v", sent)
	}
	g.neverApproved(t)
}
