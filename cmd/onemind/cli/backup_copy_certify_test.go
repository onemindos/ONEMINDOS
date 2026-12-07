// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"crypto/ed25519"
	"crypto/x509"
	"encoding/json"
	"encoding/pem"
	"os"
	"path/filepath"
	"testing"
)

func seededKey(start byte) ed25519.PrivateKey {
	seed := make([]byte, ed25519.SeedSize)
	for i := range seed {
		seed[i] = start + byte(i)
	}
	return ed25519.NewKeyFromSeed(seed)
}

// The same keys and box give the same certificate in the gateway (Ed25519 is deterministic):
// core/tests/test_box_bundles.py pins this vector against envelope.certify_export_key.
const bundleCertVector = "33c1043a9a8465b10f7f28b926d17134976ff0990a377b86dc624def3138cd9368b10309ba7bfe1fdc5f5bd8fa2a9514a5d1afa975fdc1224189e78029a17305"

func TestBundleCertificateMatchesTheGatewayFormat(t *testing.T) {
	root, export := seededKey(0), seededKey(32)
	cert, err := bundleCertificate(root, export.Public().(ed25519.PublicKey), "box-1")
	if err != nil {
		t.Fatal(err)
	}
	want := map[string]string{
		"root":               "03a107bff3ce10be1d70dd18e74bc09967e4d6309ba50d5f1ddc8664125531b8",
		"public_key":         "29acbae141bccaf0b22e1a94d34d0bc7361e526d0bfe12c89794bc9322966dd7",
		"kid":                "24f6ed6acbfe1009c030d7ca567c33ca4830911498236b5561a6c82abec5de28",
		"purpose":            "export",
		"source_instance_id": "box-1",
		"signature":          bundleCertVector,
	}
	for k, v := range want {
		if cert[k] != v {
			t.Errorf("%s = %q, want %q", k, cert[k], v)
		}
	}
	if len(cert) != len(want) {
		t.Errorf("unexpected certificate fields: %v", cert)
	}
}

func TestCertifyEmitsBothCertificates(t *testing.T) {
	isolate(t)
	dir := t.TempDir()
	rootDER, err := x509.MarshalPKCS8PrivateKey(seededKey(0))
	if err != nil {
		t.Fatal(err)
	}
	exportDER, err := x509.MarshalPKIXPublicKey(seededKey(32).Public())
	if err != nil {
		t.Fatal(err)
	}
	rootPath, exportPath := filepath.Join(dir, "root.pem"), filepath.Join(dir, "export.pem")
	for path, block := range map[string]*pem.Block{
		rootPath:   {Type: "PRIVATE KEY", Bytes: rootDER},
		exportPath: {Type: "PUBLIC KEY", Bytes: exportDER},
	} {
		if err := os.WriteFile(path, pem.EncodeToMemory(block), 0o600); err != nil {
			t.Fatal(err)
		}
	}
	res := run(t, "", false, "backup", "copy", "certify", "box-1", rootPath, exportPath)
	if res.code != 0 {
		t.Fatalf("certify failed: %s", res.errOut)
	}
	var trust struct {
		Root              []byte            `json:"root"`
		Certificate       map[string]any    `json:"certificate"`
		BundleCertificate map[string]string `json:"bundle_certificate"`
	}
	if err := json.Unmarshal([]byte(res.out), &trust); err != nil {
		t.Fatal(err)
	}
	if len(trust.Root) != ed25519.PublicKeySize || trust.Certificate["signature"] == nil {
		t.Fatal("the sovereign copy certificate is missing")
	}
	if trust.BundleCertificate["signature"] != bundleCertVector {
		t.Fatalf("bundle certificate = %v", trust.BundleCertificate)
	}
}
