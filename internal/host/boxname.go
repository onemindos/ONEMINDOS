// SPDX-License-Identifier: Apache-2.0

package host

import (
	"crypto/sha256"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"regexp"
	"strings"
)

// Every box's own default name (#1719). The image ships the name "onemind", so two boxes on one LAN both claimed
// onemind.local: the second box's avahi fell back to onemind-2.local while its certificate and join QR still named
// onemind.local, which answers from the first box, and a phone refused the pairing (wrong CA fingerprint). Now the
// first boot gives each box onemind-<6 characters> from its own machine id and saves it where the owner's name lives
// (DefaultHostnameFile), so it is applied before avahi on every boot, never changes after that, and a rename by the
// owner simply overwrites it.

const (
	// DefaultKeptMachineID is the machine id onemind-machine-id.service keeps per box on /data.
	DefaultKeptMachineID = "/data/state/machine-id"
	// DefaultSetupState is first boot's "configured" mark: a box that has it was set up under its current name.
	DefaultSetupState = "/data/onemind/firstboot/state.json"
	// DefaultK3sServerDir exists once k3s ran, whose node is named after the host name.
	DefaultK3sServerDir = "/data/k3s/server"
	boxNamePrefix       = "onemind-"
	boxNameChars        = 6
	// Crockford's base32 in lower case: no i, l, o or u, so a name read aloud or typed is not misread.
	boxNameAlphabet = "0123456789abcdefghjkmnpqrstvwxyz"
)

var machineIDRe = regexp.MustCompile(`^[0-9a-f]{32}$`)

// DefaultBoxName is onemind-<6 characters> for a machine id (32 hex digits, systemd's machine-id(5) format). The
// characters are the first 30 bits of sha256 over a fixed label and the id, so the name does not reveal the id and
// the same id always gives the same name. About one in a billion chance that two boxes share one.
func DefaultBoxName(machineID string) (string, error) {
	id := strings.ToLower(strings.TrimSpace(machineID))
	if !machineIDRe.MatchString(id) || strings.Trim(id, "0") == "" {
		return "", errors.New("no usable machine id")
	}
	sum := sha256.Sum256([]byte("onemind-box-name\x00" + id))
	v := uint64(sum[0])<<32 | uint64(sum[1])<<24 | uint64(sum[2])<<16 | uint64(sum[3])<<8 | uint64(sum[4])
	var b strings.Builder
	b.WriteString(boxNamePrefix)
	for i := 0; i < boxNameChars; i++ {
		b.WriteByte(boxNameAlphabet[(v>>(35-5*i))&31])
	}
	return b.String(), nil
}

// SeedHostname saves the box's default name in file when the box has no saved name yet and was not set up before
// (none of setupMarks exists). machineIDFiles are tried in order (the id kept on /data first). It returns the name
// it saved, or "" when it left things alone. An error means no name was saved: the image's name stays for this boot.
func SeedHostname(file string, machineIDFiles, setupMarks []string) (string, error) {
	if file == "" {
		file = DefaultHostnameFile
	}
	if _, err := os.Lstat(file); err == nil || !os.IsNotExist(err) {
		return "", nil // a saved name (the owner's, or one seeded earlier) always stays
	}
	for _, m := range setupMarks {
		if _, err := os.Lstat(m); err == nil {
			return "", nil // set up under the image's name: renaming it now would strand its clients and k3s node
		}
	}
	var name string
	for _, f := range machineIDFiles {
		b, err := os.ReadFile(f)
		if err != nil {
			continue
		}
		if n, err := DefaultBoxName(string(b)); err == nil {
			name = n
			break
		}
	}
	if name == "" {
		return "", fmt.Errorf("no machine id in %s: the image's name is kept", strings.Join(machineIDFiles, ", "))
	}
	if err := WriteFileAtomic(file, []byte(name+"\n"), 0o644); err != nil {
		return "", fmt.Errorf("saving the box's name: %w", err)
	}
	// The rename is durable only once the directory entry is on the disk (a power cut in the first minute must not
	// leave a box that comes back with a different name).
	if d, err := os.Open(filepath.Dir(file)); err == nil {
		_ = d.Sync()
		_ = d.Close()
	}
	return name, nil
}
