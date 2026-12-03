// SPDX-License-Identifier: Apache-2.0

// Package boxclock gives the time in the box's current zone (final review 2, C-07).
//
// Go reads /etc/localtime once per process, into time.Local. onemindd starts at boot, so when the owner sets
// the zone later (first-run setup or Settings, through system.set_timezone) time.Local stays at the old zone
// until the next reboot, and the update window (02:00-05:00) and the backup maintenance hour would keep
// running in UTC. Now reads /etc/localtime again on each call: a zone change applies at the next check.
package boxclock

import (
	"os"
	"time"
)

// Localtime is the file that names the box's zone. On the image it is a symlink to /data/state/localtime,
// which points into /usr/share/zoneinfo (internal/host/timezone.go).
const Localtime = "/etc/localtime"

// Now is time.Now in the zone /etc/localtime names at this moment.
func Now() time.Time { return In(Localtime, time.Now()) }

// In returns t in the zone the tzdata file at path describes. When the file is missing or unreadable, t is
// returned unchanged (in time.Local), so a broken link never stops an update or a backup.
func In(path string, t time.Time) time.Time {
	data, err := os.ReadFile(path)
	if err != nil {
		return t
	}
	loc, err := time.LoadLocationFromTZData("Local", data)
	if err != nil {
		return t
	}
	return t.In(loc)
}
