// SPDX-License-Identifier: Apache-2.0

package update

import (
	"bytes"
	"crypto/sha256"
	"encoding/binary"
	"encoding/json"
	"fmt"
	"os"
	"strings"
	"time"
)

// Staged rollout (founder, 2026-12-06): a published bundle reaches a small share of boxes first, can be
// paused, and widens over time. The publisher writes the parameters into the bundle target's custom
// metadata in the channel's signed targets.json (os/update/CHANNEL.md §5.1):
//
//	"rollout": {"percent": 10, "start": "2026-12-07T14:00:00Z", "paused": false}
//
// Because they sit inside signed TUF metadata, nobody can widen, unpause or replay an older, narrower
// rollout without the online targets key, and TUF's own rollback and freeze checks cover them.
//
// Each box works out by itself whether it is in the current wave. It hashes its own identity (the
// machine id) together with the release version into a bucket 0..99 and takes the bundle when
// bucket < percent, the rollout is not paused and its start has passed. Nothing is sent anywhere:
// no phone-home, no server deciding, and the bucket never leaves the box. The version is part of the
// hash so a box is not always among the first.
//
// The owner always decides last: an explicit "update now" (`onemind update apply`, or an approved
// os.update.install for that version) installs a held release anyway. Missing fields mean 100%: a
// target without "rollout", or a "rollout" without "percent", is open to every box.

// RolloutHashDomain separates this hash from any other use of the machine id.
const RolloutHashDomain = "onemind-rollout/v1"

// Rollout is a bundle's signed rollout parameters, after defaults.
type Rollout struct {
	Percent int       // 0..100 of boxes that take it automatically
	Start   time.Time // zero = already started
	Paused  bool
}

// Raw fields distinguish missing fields from explicit null values.
type rolloutWire struct {
	Percent json.RawMessage `json:"percent"`
	Start   json.RawMessage `json:"start"`
	Paused  json.RawMessage `json:"paused"`
}

// ParseRollout reads a target's "rollout" custom field. Absent or null = open to every box (100%).
// A value the box cannot read is an error; the caller then holds the release (fail safe: the owner
// can still install it explicitly) rather than spreading it on a guess.
func ParseRollout(raw json.RawMessage) (Rollout, error) {
	r := Rollout{Percent: 100}
	if len(bytes.TrimSpace(raw)) == 0 || bytes.Equal(bytes.TrimSpace(raw), []byte("null")) {
		return r, nil
	}
	var w rolloutWire
	if err := json.Unmarshal(raw, &w); err != nil {
		return r, fmt.Errorf("rollout: %w", err)
	}
	if err := decodeRolloutField(w.Percent, "percent", &r.Percent); err != nil {
		return r, err
	}
	if r.Percent < 0 || r.Percent > 100 {
		return r, fmt.Errorf("rollout: percent %d is outside 0..100", r.Percent)
	}
	if err := decodeRolloutField(w.Paused, "paused", &r.Paused); err != nil {
		return r, err
	}
	var start string
	if err := decodeRolloutField(w.Start, "start", &start); err != nil {
		return r, err
	}
	if start != "" {
		t, err := time.Parse(time.RFC3339, start)
		if err != nil {
			return r, fmt.Errorf("rollout: start: %w", err)
		}
		r.Start = t
	}
	return r, nil
}

func decodeRolloutField(raw json.RawMessage, name string, dst any) error {
	if raw == nil {
		return nil
	}
	if bytes.Equal(raw, []byte("null")) {
		return fmt.Errorf("rollout: %s cannot be null", name)
	}
	if err := json.Unmarshal(raw, dst); err != nil {
		return fmt.Errorf("rollout: %s: %w", name, err)
	}
	return nil
}

// RolloutBucket is the box's place in line for one release: 0..99, stable for the same identity and
// version, and spread evenly over boxes (the first 8 bytes of a sha256, reduced mod 100; the bias of
// 2^64 mod 100 is negligible). An empty identity is the last bucket (99): a box that cannot read its
// machine id waits for the full rollout unless its owner updates now.
func RolloutBucket(identity, version string) int {
	if identity == "" {
		return 99
	}
	h := sha256.Sum256([]byte(RolloutHashDomain + "\x00" + identity + "\x00" + version))
	return int(binary.BigEndian.Uint64(h[:8]) % 100)
}

// RolloutVerdict is what the rollout says for one box and one release.
type RolloutVerdict struct {
	Released bool
	Rollout  Rollout
	Bucket   int
	Why      string // why it is held, for the status and the log; empty when released
}

// CheckRollout decides whether a target is in this box's wave at now.
func CheckRollout(t *Target, identity string, now time.Time) RolloutVerdict {
	v := RolloutVerdict{Bucket: RolloutBucket(identity, t.Meta.Version)}
	r, err := ParseRollout(t.Meta.Rollout)
	v.Rollout = r
	switch {
	case err != nil:
		v.Rollout.Percent = 0
		v.Why = "the signed rollout metadata is unreadable (" + err.Error() + "), so it is held"
	case r.Paused:
		v.Why = "the rollout is paused by the publisher"
	case !r.Start.IsZero() && now.Before(r.Start):
		v.Why = "the rollout starts at " + r.Start.UTC().Format(time.RFC3339)
	case v.Bucket >= r.Percent:
		v.Why = fmt.Sprintf("rolling out in stages: %d%% of boxes so far, and this box is in a later wave", r.Percent)
	default:
		v.Released = true
	}
	return v
}

// Identity is this box's rollout identity: its machine id (systemd machine-id(5), kept per box on
// /data). It is only hashed, here, and never reported. Empty when it cannot be read.
func (c *Config) Identity() string {
	if c.MachineIDFile == "" {
		return ""
	}
	b, err := os.ReadFile(c.MachineIDFile)
	if err != nil {
		return ""
	}
	id := strings.TrimSpace(string(b))
	if id == "uninitialized" { // machine-id(5): first boot has not committed an id yet
		return ""
	}
	return id
}
