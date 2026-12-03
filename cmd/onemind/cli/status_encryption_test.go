// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"errors"
	"strings"
	"testing"

	onemind "github.com/onemindos/onemindos/sdk/go"
)

// rv7 OS-05: `onemind status` says what the encryption protects, and a failed read never reads as protected.
func TestEncryptionLineIsHonest(t *testing.T) {
	if _, ok := encryptionLine(nil, nil); ok {
		t.Fatal("a box that reported nothing must not get an Encryption line")
	}
	l, ok := encryptionLine(nil, errors.New("timeout"))
	if !ok || !strings.HasPrefix(l[1], "unknown:") {
		t.Fatalf("failed read: %q", l)
	}
	l, _ = encryptionLine(&onemind.DiskEncryption{Summary: "Encrypted, Secure Boot on."}, nil)
	if l != [2]string{"Encryption", "Encrypted, Secure Boot on."} {
		t.Fatalf("summary line: %q", l)
	}
}
