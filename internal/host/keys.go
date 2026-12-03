// SPDX-License-Identifier: Apache-2.0

package host

import (
	"context"
	"encoding/json"
	"os"
	"path/filepath"
	"regexp"
	"strings"
	"time"
)

// Keys and TPM (I27). The Security screen shows what the box's own hardware says: the TPM's PCR 7 (the Secure
// Boot state the encrypted /data unlock is bound to), the FIDO2 security keys plugged in, and whether each NVMe
// drive can sanitize (the fast wipe's hardware path). Everything is read-only.
//
// The TPM is read through /dev/tpmrm0, the kernel's resource manager: raw /dev/tpm0 access leaked handles in
// the swtpm test (research/DEBIAN-PACKAGES.md row 18). Every field is parsed strictly; what does not parse is
// left out, never guessed.

// KeysSchema names GET /v1/keys's shape.
const KeysSchema = "onemind.host.keys/v1"

// DefaultTPMDevice is the kernel resource manager's node.
const DefaultTPMDevice = "/dev/tpmrm0"

// KeysStatus is GET /v1/keys.
type KeysStatus struct {
	Schema string     `json:"schema"`
	At     time.Time  `json:"at"`
	TPM    TPMStatus  `json:"tpm"`
	FIDO   FIDOStatus `json:"fido"`
	NVMe   NVMeStatus `json:"nvme"`
}

// TPMStatus is the TPM part. PCR7 is the sha256 bank's value as lower-case hex, empty when unreadable.
type TPMStatus struct {
	Present bool   `json:"present"`
	PCR7    string `json:"pcr7_sha256,omitempty"`
	Problem string `json:"problem,omitempty"`
}

// FIDOKey is one security key fido2-token lists. Path is not a secret but is not shown either.
type FIDOKey struct {
	Vendor  string `json:"vendor_id"`
	Product string `json:"product_id"`
	Name    string `json:"name,omitempty"`
}

// FIDOStatus is the security-key part; Available is false when fido2-token could not run.
type FIDOStatus struct {
	Available bool      `json:"available"`
	Keys      []FIDOKey `json:"keys"`
}

// NVMeDrive is one NVMe controller and the sanitize actions it reports (nvme id-ctrl SANICAP).
type NVMeDrive struct {
	Device      string `json:"device"`
	Model       string `json:"model,omitempty"`
	CryptoErase bool   `json:"crypto_erase"`
	BlockErase  bool   `json:"block_erase"`
	Overwrite   bool   `json:"overwrite"`
}

// Sanitize reports whether any sanitize action is offered.
func (d NVMeDrive) Sanitize() bool { return d.CryptoErase || d.BlockErase || d.Overwrite }

// NVMeStatus is the drive part; Available is false when nvme could not run.
type NVMeStatus struct {
	Available bool        `json:"available"`
	Drives    []NVMeDrive `json:"drives"`
}

// Keys reads the three. The zero value is the production box.
type Keys struct {
	TPMDevice string // default DefaultTPMDevice
	// Run runs a command and returns its stdout (default: exec with a 5 s limit).
	Run func(ctx context.Context, name string, args ...string) ([]byte, error)
	Now func() time.Time
}

var (
	pcrLine   = regexp.MustCompile(`(?m)^\s*7\s*:\s*0x([0-9A-Fa-f]{64})\s*$`)
	fidoLine  = regexp.MustCompile(`^(/dev/[A-Za-z0-9/_-]{1,40}): vendor=0x([0-9a-fA-F]{1,4}), product=0x([0-9a-fA-F]{1,4})(?: \(([^)]{1,80})\))?$`)
	nvmeCtrl  = regexp.MustCompile(`^(/dev/nvme[0-9]{1,3})(?:n[0-9]{1,3})?$`)
	safeLabel = regexp.MustCompile(`[^\x20-\x7e]`)
)

// ParsePCR7 reads `tpm2_pcrread sha256:7` output ("  sha256:\n    7 : 0x…"); "" when PCR 7 is absent.
func ParsePCR7(out []byte) string {
	m := pcrLine.FindSubmatch(out)
	if m == nil {
		return ""
	}
	return strings.ToLower(string(m[1]))
}

// ParseFIDO reads `fido2-token -L` lines such as
// "/dev/hidraw3: vendor=0x1050, product=0x0407 (Yubico YubiKey OTP+FIDO+CCID)". Other lines are skipped.
func ParseFIDO(out []byte) []FIDOKey {
	keys := []FIDOKey{}
	for _, line := range strings.Split(string(out), "\n") {
		m := fidoLine.FindStringSubmatch(strings.TrimSpace(line))
		if m == nil {
			continue
		}
		keys = append(keys, FIDOKey{Vendor: strings.ToLower(m[2]), Product: strings.ToLower(m[3]), Name: safeLabel.ReplaceAllString(m[4], "")})
	}
	return keys
}

// ParseNVMeList reads `nvme list -o json` into the controllers' device paths and models.
func ParseNVMeList(out []byte) []NVMeDrive {
	var doc struct {
		Devices []struct {
			DevicePath string `json:"DevicePath"`
			Model      string `json:"ModelNumber"`
		} `json:"Devices"`
	}
	drives := []NVMeDrive{}
	if json.Unmarshal(out, &doc) != nil {
		return drives
	}
	seen := map[string]bool{}
	for _, d := range doc.Devices {
		m := nvmeCtrl.FindStringSubmatch(d.DevicePath)
		if m == nil || seen[m[1]] {
			continue
		}
		seen[m[1]] = true
		drives = append(drives, NVMeDrive{Device: m[1], Model: safeLabel.ReplaceAllString(strings.TrimSpace(d.Model), "")})
	}
	return drives
}

// ParseSanicap sets the sanitize flags from `nvme id-ctrl -o json` (SANICAP: bit 0 crypto erase, 1 block
// erase, 2 overwrite). It reports false when the field is missing.
func ParseSanicap(out []byte, d *NVMeDrive) bool {
	var doc struct {
		Sanicap *uint32 `json:"sanicap"`
	}
	if json.Unmarshal(out, &doc) != nil || doc.Sanicap == nil {
		return false
	}
	d.CryptoErase, d.BlockErase, d.Overwrite = *doc.Sanicap&1 != 0, *doc.Sanicap&2 != 0, *doc.Sanicap&4 != 0
	return true
}

// Status reads the TPM, the security keys and the NVMe drives.
func (k *Keys) Status(ctx context.Context) KeysStatus {
	now := time.Now
	if k.Now != nil {
		now = k.Now
	}
	run := k.Run
	if run == nil {
		run = execOutput
	}
	dev := k.TPMDevice
	if dev == "" {
		dev = DefaultTPMDevice
	}
	st := KeysStatus{Schema: KeysSchema, At: now().UTC(), FIDO: FIDOStatus{Keys: []FIDOKey{}}, NVMe: NVMeStatus{Drives: []NVMeDrive{}}}
	if _, err := os.Stat(dev); err != nil {
		st.TPM.Problem = "no TPM 2.0 resource manager (" + filepath.Base(dev) + ") on this box"
	} else {
		st.TPM.Present = true
		out, err := run(ctx, "tpm2_pcrread", "--tcti=device:"+dev, "sha256:7")
		if st.TPM.PCR7 = ParsePCR7(out); err != nil || st.TPM.PCR7 == "" {
			st.TPM.PCR7, st.TPM.Problem = "", "the TPM did not return PCR 7"
		}
	}
	if out, err := run(ctx, "fido2-token", "-L"); err == nil {
		st.FIDO.Available, st.FIDO.Keys = true, ParseFIDO(out)
	}
	if out, err := run(ctx, "nvme", "list", "-o", "json"); err == nil {
		st.NVMe.Available = true
		for _, d := range ParseNVMeList(out) {
			if idc, err := run(ctx, "nvme", "id-ctrl", d.Device, "-o", "json"); err == nil {
				ParseSanicap(idc, &d)
			}
			st.NVMe.Drives = append(st.NVMe.Drives, d)
		}
	}
	return st
}
