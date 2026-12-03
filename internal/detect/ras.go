// SPDX-License-Identifier: Apache-2.0

package detect

import (
	"context"
	"fmt"
	"os"
	"strconv"
	"strings"
	"time"
)

const (
	rasDatabase = "var/lib/rasdaemon/ras-mc_event.db"
	rasRows     = 4096
	rasPeriod   = 24 * time.Hour
)

// rasCounts reads only totals from Debian rasdaemon's SQLite recorder. The daemon owns
// the database and its trace instance, and this agent opens both only for reading.
func (c *Collector) rasCounts(ctx context.Context) (pcie, machineChecks *uint64) {
	path := c.path(rasDatabase)
	fi, err := os.Lstat(path)
	if err != nil || !fi.Mode().IsRegular() || !c.has("sqlite3") {
		return nil, nil
	}
	now := time.Now()
	if c.Now != nil {
		now = c.Now()
	}
	ctx, cancel := context.WithTimeout(ctx, time.Second)
	defer cancel()
	return c.rasCount(ctx, path, "aer_event", "ras/aer_event", now),
		c.rasCount(ctx, path, "mce_record", "mce/mce_record", now)
}

func (c *Collector) rasCount(ctx context.Context, path, table, trace string, now time.Time) *uint64 {
	// Both upstream tables have an integer primary key and use timestamps of the form
	// YYYY-MM-DD HH:MM:SS +HHMM. Read only the latest rows and insert the offset's colon for SQLite.
	sql := fmt.Sprintf(`SELECT count(*) FROM (SELECT timestamp FROM %s ORDER BY id DESC LIMIT %d)
WHERE unixepoch(substr(timestamp,1,19)||substr(timestamp,21,3)||':'||substr(timestamp,24,2))
BETWEEN %d AND %d;`, table, rasRows, now.Add(-rasPeriod).Unix(), now.Unix())
	out, err := c.Run(ctx, "sqlite3", "-batch", "-bail", "-readonly", "-init", "/dev/null", "-noheader", "-list", path, sql)
	if err != nil {
		return nil
	}
	count, err := strconv.ParseUint(strings.TrimSpace(string(out)), 10, 64)
	if err != nil || count > rasRows {
		return nil
	}
	// An old record is valid even with the recorder stopped. An empty query on a
	// machine without that enabled tracepoint cannot establish a current clean reading.
	if count == 0 {
		rel := "/instances/rasdaemon/events/" + trace + "/enable"
		if c.readTrim("sys/kernel/tracing"+rel) != "1" && c.readTrim("sys/kernel/debug/tracing"+rel) != "1" {
			return nil
		}
	}
	return &count
}
