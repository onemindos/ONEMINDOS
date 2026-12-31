// SPDX-License-Identifier: Apache-2.0

package host

import (
	"context"
	"errors"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestOSOnlyRollbackRefusesWhenPriorDataRequestCannotBeCleared(t *testing.T) {
	box := newRollbackBox(t, "1.2.0")
	marker := filepath.Join(box.conf.GateDir, DataRestoreRequested)
	// A nonempty directory makes removal fail even for a root test runner.
	if err := os.Mkdir(marker, 0o700); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(filepath.Join(marker, "unexpected"), []byte("obstruction"), 0o600); err != nil {
		t.Fatal(err)
	}

	err := box.r.Prepare(context.Background(), "1.1.0", false)
	if err == nil || !strings.Contains(err.Error(), "could not clear the previous data restore request") {
		t.Errorf("Prepare error = %v, want a refusal to proceed with the stale marker", err)
	}
	for _, call := range box.calls {
		if strings.Contains(call, "mark-active") {
			t.Errorf("prepare changed the active slot with the marker still present: %s", call)
		}
	}
	for _, name := range []string{"bad-releases", RollbackRequested} {
		if _, err := os.Stat(filepath.Join(box.conf.GateDir, name)); !errors.Is(err, os.ErrNotExist) {
			t.Errorf("prepare touched %s despite failing to clear the data restore request: %v", name, err)
		}
	}
}
