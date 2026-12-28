// SPDX-License-Identifier: Apache-2.0

package relay

// Keeping the hub's link to the relay up (`onemindd relay link check`, run by onemind-relay-link-check.timer).
//
// WireGuard keeps a dialing link alive by itself (PersistentKeepalive=25), with one gap: it resolves the
// relay's name once, when the link is created. A relay on a home connection or a rented server whose address
// changes would then be dialed at the old address forever. The check looks at the last handshake; when it is
// stale it brings the link up again, which makes networkd or NetworkManager resolve the name afresh.
//
// It must never hammer a relay that is down: each failed try doubles the wait (1, 2, 4 ... minutes, at most
// 30), kept in a small state file, so however often the timer fires, a down relay is retried at most twice an
// hour once the backoff is full. A fresh handshake resets it.

import (
	"encoding/json"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"time"
)

const (
	DefaultCheckState = "/run/onemind-relay/check.json"
	BackoffFirst      = time.Minute
	BackoffMax        = 30 * time.Minute
)

// CheckState is what the check remembers between runs (tmpfs: a reboot starts again at the first step).
type CheckState struct {
	Failures int       `json:"failures"`
	NextTry  time.Time `json:"next_try"`
	// LastHandshake is the kernel's last handshake as the check saw it (zero: never). The host service reads it
	// here: asking the kernel itself needs CAP_NET_ADMIN, which only this check holds.
	LastHandshake time.Time `json:"last_handshake"`
	CheckedAt     time.Time `json:"checked_at"`
}

// Backoff is the wait after the n-th failed try in a row (n >= 1): 1, 2, 4, 8, 16, 30, 30 ... minutes.
func Backoff(n int) time.Duration {
	if n < 1 {
		return 0
	}
	d := BackoffFirst
	for i := 1; i < n && d < BackoffMax; i++ {
		d *= 2
	}
	if d > BackoffMax {
		d = BackoffMax
	}
	return d
}

func loadCheckState(path string) CheckState {
	var s CheckState
	if b, err := os.ReadFile(path); err == nil {
		_ = json.Unmarshal(b, &s)
	}
	if s.Failures < 0 {
		s = CheckState{}
	}
	return s
}

func saveCheckState(path string, s CheckState) error {
	if err := os.MkdirAll(filepath.Dir(path), 0o700); err != nil {
		return err
	}
	b, _ := json.Marshal(s)
	return writeAtomic(path, append(b, '\n'), 0o600)
}

// checkLink is one run of the check. It returns what it did, in plain words.
func checkLink(now time.Time, linkPath, statePath string, nm bool, out io.Writer) error {
	l, err := LoadLink(linkPath)
	if os.IsNotExist(err) {
		fmt.Fprintln(out, "No relay link saved; nothing to check.")
		return nil
	}
	if err != nil {
		return err
	}
	if l.Endpoint == "" {
		fmt.Fprintln(out, "This side listens (the relay); the hub dials it. Nothing to check here.")
		return nil
	}
	st := loadCheckState(statePath)
	hs, _ := runCmd("wg", "show", LinkInterface, "latest-handshakes")
	var last time.Time
	for _, p := range ParseWG(hs, "", "") {
		if p.PublicKey == l.PeerKey {
			last = p.Handshake
		}
	}
	if !last.IsZero() && now.Sub(last) <= FreshHandshake {
		if st.Failures != 0 {
			fmt.Fprintf(out, "Relay link is back (handshake %s ago) after %d tries.\n", now.Sub(last).Round(time.Second), st.Failures)
		} else {
			fmt.Fprintf(out, "Relay link is up (handshake %s ago).\n", now.Sub(last).Round(time.Second))
		}
		return saveCheckState(statePath, CheckState{LastHandshake: last, CheckedAt: now})
	}
	st.LastHandshake, st.CheckedAt = last, now
	if now.Before(st.NextTry) {
		fmt.Fprintf(out, "Relay link is down; next try in %s (try %d failed).\n", st.NextTry.Sub(now).Round(time.Second), st.Failures)
		return saveCheckState(statePath, st)
	}
	if nm {
		_, err = nmcli("connection", "up", LinkInterface)
	} else {
		_, _ = runCmd("networkctl", "delete", LinkInterface)
		_, err = runCmd("networkctl", "reload")
	}
	st.Failures++
	st.NextTry = now.Add(Backoff(st.Failures))
	if serr := saveCheckState(statePath, st); serr != nil {
		return serr
	}
	what := "brought the link up again to look up the relay's address afresh"
	if err != nil {
		what = "could not bring the link up (" + err.Error() + ")"
	}
	fmt.Fprintf(out, "Relay link is down (no handshake for over %s); %s. Next try in %s at the earliest.\n",
		FreshHandshake, what, Backoff(st.Failures))
	return nil
}
