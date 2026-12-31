// SPDX-License-Identifier: Apache-2.0

package netview

import (
	"context"
	"strings"
)

// Zone and Doors values (WO-122).
const (
	ZoneHome    = "home"
	ZoneAway    = "away"
	DoorsOpen   = "open"
	DoorsClosed = "closed"
)

// maxMarks caps how many connections are asked for their mark in one answer.
const maxMarks = 16

// Mark is what NetworkManager says about the connection on one card.
type Mark struct {
	Zone string // home or away
	// Unread: the mark could not be read, or is a word this image does not know. The card then counts as away.
	Unread bool
}

// Marks asks NetworkManager for the home mark (connection.zone) of every connected card: "away" is not home, "home"
// or no mark is home. It reads the same way as /usr/lib/onemind/onemind-away, which opens and closes the doors.
// nil means NetworkManager does not answer (a networkd image, or it is stopped).
func Marks(ctx context.Context, run func(ctx context.Context, name string, args ...string) ([]byte, error)) map[string]Mark {
	raw, err := run(ctx, "nmcli", "-t", "-f", "DEVICE,STATE,CON-UUID", "device", "status")
	if err != nil {
		return nil
	}
	out := map[string]Mark{}
	for _, line := range strings.Split(string(raw), "\n") {
		f := strings.SplitN(strings.TrimSpace(line), ":", 3)
		// "connected (externally)" is a card somebody set up by hand: there is no connection that could have a mark.
		if len(f) != 3 || f[1] != "connected" || f[2] == "" || len(out) == maxMarks {
			continue
		}
		zone, err := run(ctx, "nmcli", "-g", "connection.zone", "connection", "show", "uuid", f[2])
		m := Mark{Zone: ZoneAway, Unread: true}
		if err == nil {
			switch strings.TrimSpace(string(zone)) {
			case "", ZoneHome:
				m = Mark{Zone: ZoneHome}
			case ZoneAway:
				m = Mark{Zone: ZoneAway}
			}
		}
		out[f[0]] = m
	}
	return out
}

// SetHome fills in Zone and Doors. open is the firewall's list of open cards; closes is false when the firewall was
// not read or has no such list (a networkd image, recovery mode), and then nothing is said about doors.
func (v *View) SetHome(marks map[string]Mark, open []string, closes bool) {
	listed := map[string]bool{}
	for _, n := range open {
		listed[n] = true
	}
	for n := range v.Interfaces {
		i := &v.Interfaces[n]
		m, connected := marks[i.Name]
		if connected && i.Kind != "loopback" {
			i.Zone, i.ZoneUnread = m.Zone, m.Unread
		}
		if closes && (i.Zone != "" || i.Kind == "ethernet" || i.Kind == "wifi") {
			i.Doors = DoorsClosed
			if listed[i.Name] {
				i.Doors = DoorsOpen
			}
		}
	}
}
