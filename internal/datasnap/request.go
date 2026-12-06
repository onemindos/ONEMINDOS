// SPDX-License-Identifier: Apache-2.0

package datasnap

import (
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"path/filepath"
)

// The update engine runs sandboxed with no CAP_SYS_ADMIN, so it cannot mount
// the btrfs top level or create and delete subvolumes. It asks the
// onemind-data-snapshot.service unit instead: it writes a Request into its
// state directory, starts the unit, and reads the Result the unit wrote.
const (
	RequestName = "local-snapshot-request.json"
	ResultName  = "local-snapshot-result.json"
	// Unit is the oneshot unit that runs `onemindd data-snapshot take`.
	Unit = "onemind-data-snapshot.service"
)

// Request asks for a snapshot before the install of To over From.
type Request struct {
	From string `json:"from"`
	To   string `json:"to"`
	Keep int    `json:"keep"`
}

// Result is what the unit did for a Request.
type Result struct {
	From     string   `json:"from"`
	To       string   `json:"to"`
	Snapshot string   `json:"snapshot,omitempty"`
	Skipped  string   `json:"skipped,omitempty"`
	Pruned   []string `json:"pruned,omitempty"`
	Error    string   `json:"error,omitempty"`
}

// WriteRequest writes the request into dir (and removes an old result).
func WriteRequest(dir string, r Request) error {
	if err := os.Remove(filepath.Join(dir, ResultName)); err != nil && !errors.Is(err, os.ErrNotExist) {
		return err
	}
	return writeJSON(filepath.Join(dir, RequestName), r, 0o600)
}

// ReadRequest reads the request from dir.
func ReadRequest(dir string) (Request, error) {
	var r Request
	b, err := os.ReadFile(filepath.Join(dir, RequestName))
	if err != nil {
		return r, err
	}
	if err := json.Unmarshal(b, &r); err != nil {
		return r, fmt.Errorf("%s: %w", RequestName, err)
	}
	return r, nil
}

// WriteResult writes the result into dir.
func WriteResult(dir string, r Result) error {
	return writeJSON(filepath.Join(dir, ResultName), r, 0o644)
}

// ReadResult reads the result from dir.
func ReadResult(dir string) (Result, error) {
	var r Result
	b, err := os.ReadFile(filepath.Join(dir, ResultName))
	if err != nil {
		return r, err
	}
	if err := json.Unmarshal(b, &r); err != nil {
		return r, fmt.Errorf("%s: %w", ResultName, err)
	}
	return r, nil
}

// ReadNote reads the note a restore left in the update state directory dir.
// ok is false when there is none.
func ReadNote(dir string) (Note, bool) {
	var n Note
	b, err := os.ReadFile(filepath.Join(dir, NoteName))
	if err != nil || json.Unmarshal(b, &n) != nil || n.To == "" {
		return n, false
	}
	return n, true
}
