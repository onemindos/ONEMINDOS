// SPDX-License-Identifier: Apache-2.0

package backup

import (
	"context"
	"encoding/json"
	"errors"
	"os"
	"path/filepath"
	"testing"
)

func TestPrepareRecoveryKeepsStagingOnlyAfterJournalPublication(t *testing.T) {
	for _, tc := range []struct {
		name      string
		failWrite bool
	}{
		{name: "journal rename failed", failWrite: true},
		{name: "published journal sync failed"},
	} {
		t.Run(tc.name, func(t *testing.T) {
			dir, err := filepath.EvalSymlinks(t.TempDir())
			if err != nil {
				t.Fatal(err)
			}
			state := filepath.Join(dir, "state")
			if err := os.Mkdir(state, 0o700); err != nil {
				t.Fatal(err)
			}
			marker := filepath.Join(state, "restore-journal")
			live := filepath.Join(dir, "database-wal")
			if err := os.WriteFile(live, []byte("original"), 0o600); err != nil {
				t.Fatal(err)
			}

			flush := syncRecoveryFS
			t.Cleanup(func() { syncRecoveryFS = flush })
			syncErr := errors.New("journal directory sync failed")
			syncRecoveryFS = func(_ context.Context, p string) error {
				if p == state {
					return syncErr
				}
				if tc.failWrite {
					// Occupy the journal path after staging, before the atomic rename.
					return os.Mkdir(marker, 0o700)
				}
				return nil
			}

			tx, err := prepareRecoveryTransaction(t.Context(), marker, []recoveryReplacement{{Dest: live}})
			if err == nil || len(tx.Swaps) != 1 {
				t.Fatalf("prepare = %+v, %v; want one staged swap and a journal failure", tx, err)
			}
			got, err := os.ReadFile(live)
			if err != nil || string(got) != "original" {
				t.Fatalf("live bytes = %q, %v; want original data", got, err)
			}
			_, stageErr := os.Stat(tx.Swaps[0].Work)
			if tc.failWrite {
				if !errors.Is(stageErr, os.ErrNotExist) {
					t.Fatalf("staging survived a failed journal rename: %v", stageErr)
				}
				return
			}
			if stageErr != nil {
				t.Fatalf("published journal lost its staging: %v", stageErr)
			}
			body, err := os.ReadFile(marker)
			var saved recoveryTransaction
			if err != nil || json.Unmarshal(body, &saved) != nil || len(saved.Swaps) != 1 || saved.Swaps[0] != tx.Swaps[0] {
				t.Fatalf("journal does not identify the retained swap: %s (%v)", body, err)
			}
		})
	}
}
