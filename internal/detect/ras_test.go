// SPDX-License-Identifier: Apache-2.0

package detect

import (
	"bytes"
	"context"
	"os"
	"os/exec"
	"path/filepath"
	"testing"
	"time"
)

func TestRASCountsWithReadOnlySQLite(t *testing.T) {
	sqlite, err := exec.LookPath("sqlite3")
	if err != nil {
		t.Skip("sqlite3 is not installed")
	}
	root := t.TempDir()
	c := NewFixture(root, "amd64")
	c.Now = func() time.Time { return time.Date(2026, 11, 23, 16, 0, 0, 0, time.UTC) }
	c.Run, c.LookPath = execRunner, exec.LookPath
	path := c.path(rasDatabase)
	if err := os.MkdirAll(filepath.Dir(path), 0o700); err != nil {
		t.Fatal(err)
	}
	schema, err := os.ReadFile("testdata/hardware/rasdaemon.sql")
	if err != nil {
		t.Fatal(err)
	}
	execute := func(sql []byte) {
		t.Helper()
		cmd := exec.Command(sqlite, "-batch", "-bail", "-init", "/dev/null", path)
		cmd.Stdin = bytes.NewReader(sql)
		if output, err := cmd.CombinedOutput(); err != nil {
			t.Fatalf("sqlite setup: %s: %v", output, err)
		}
	}
	execute(schema)
	before, err := os.ReadFile(path)
	if err != nil {
		t.Fatal(err)
	}
	pcie, mce := c.rasCounts(context.Background())
	if pcie == nil || *pcie != 2 || mce == nil || *mce != 1 {
		t.Fatalf("expected two PCIe and one machine-check records, got %v %v", pcie, mce)
	}
	after, err := os.ReadFile(path)
	if err != nil || !bytes.Equal(before, after) {
		t.Fatalf("the rasdaemon database changed: %v", err)
	}
	execute([]byte(`DELETE FROM mce_record;
WITH RECURSIVE rows(x) AS (VALUES(1) UNION ALL SELECT x+1 FROM rows WHERE x<4100)
INSERT INTO aer_event(timestamp) SELECT '2026-11-23 12:00:00 +0000' FROM rows;`))
	pcie, mce = c.rasCounts(context.Background())
	if pcie == nil || *pcie != rasRows || mce != nil {
		t.Fatalf("bounded PCIe count with unavailable machine checks: %v %v", pcie, mce)
	}
	write(t, root, "sys/kernel/tracing/instances/rasdaemon/events/mce/mce_record/enable", "1\n")
	_, mce = c.rasCounts(context.Background())
	if mce == nil || *mce != 0 {
		t.Fatalf("empty active recorder should return zero, got %v", mce)
	}
	execute([]byte("DROP TABLE mce_record;"))
	_, mce = c.rasCounts(context.Background())
	if mce != nil {
		t.Fatal("missing recorder table must be unavailable")
	}
}
