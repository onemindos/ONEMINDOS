// SPDX-License-Identifier: Apache-2.0

package host

import (
	"context"
	"encoding/json"
	"errors"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

// Recorded outputs: tpm2_pcrread 5.7 against swtpm, fido2-token 1.15, nvme-cli 2.13 JSON.
const pcrOut = "  sha256:\n    7 : 0x3D458CFE55CC03EA1F443F1562BEEC8DF51C75E14A9FCF9A7234A13F198E7969\n"
const fidoOut = "/dev/hidraw3: vendor=0x1050, product=0x0407 (Yubico YubiKey OTP+FIDO+CCID)\nnoise line\n/dev/hidraw4: vendor=0x1050, product=0x0120\n"
const nvmeList = `{"Devices":[{"DevicePath":"/dev/nvme0n1","ModelNumber":"Samsung SSD 980 ","SerialNumber":"S6XX"},` +
	`{"DevicePath":"/dev/nvme0n2","ModelNumber":"Samsung SSD 980"},{"DevicePath":"/dev/sda","ModelNumber":"x"}]}`

func TestParsePCR7(t *testing.T) {
	if got := ParsePCR7([]byte(pcrOut)); got != strings.ToLower("3D458CFE55CC03EA1F443F1562BEEC8DF51C75E14A9FCF9A7234A13F198E7969") {
		t.Fatalf("PCR 7 = %q", got)
	}
	for _, bad := range []string{"", "  sha256:\n    8 : 0x" + strings.Repeat("a", 64), "  sha256:\n    7 : 0xzz\n", "    7 : 0x" + strings.Repeat("a", 63)} {
		if got := ParsePCR7([]byte(bad)); got != "" {
			t.Errorf("%q parsed as %q", bad, got)
		}
	}
}

func TestParseFIDO(t *testing.T) {
	keys := ParseFIDO([]byte(fidoOut))
	if len(keys) != 2 || keys[0].Vendor != "1050" || keys[0].Product != "0407" || keys[0].Name != "Yubico YubiKey OTP+FIDO+CCID" || keys[1].Name != "" {
		t.Fatalf("keys = %+v", keys)
	}
	if got := ParseFIDO(nil); got == nil || len(got) != 0 {
		t.Fatalf("no keys must be an empty list, got %#v", got)
	}
}

func TestParseNVMe(t *testing.T) {
	drives := ParseNVMeList([]byte(nvmeList))
	if len(drives) != 1 || drives[0].Device != "/dev/nvme0" || drives[0].Model != "Samsung SSD 980" {
		t.Fatalf("drives = %+v", drives)
	}
	if got := ParseNVMeList([]byte("not json")); len(got) != 0 {
		t.Fatalf("garbage parsed as %+v", got)
	}
	var d NVMeDrive
	if !ParseSanicap([]byte(`{"sanicap":3}`), &d) || !d.CryptoErase || !d.BlockErase || d.Overwrite || !d.Sanitize() {
		t.Fatalf("sanicap 3 = %+v", d)
	}
	d = NVMeDrive{}
	if ParseSanicap([]byte(`{"mn":"x"}`), &d) || d.Sanitize() {
		t.Fatal("a missing sanicap must not claim sanitize")
	}
}

func fakeRun(fail map[string]bool) func(context.Context, string, ...string) ([]byte, error) {
	return func(_ context.Context, name string, args ...string) ([]byte, error) {
		if fail[name] {
			return nil, errors.New("exec failed")
		}
		switch name {
		case "tpm2_pcrread":
			if len(args) != 2 || !strings.HasPrefix(args[0], "--tcti=device:") || !strings.HasSuffix(args[0], "tpmrm0") {
				return nil, errors.New("must use the resource manager, got " + strings.Join(args, " "))
			}
			return []byte(pcrOut), nil
		case "fido2-token":
			return []byte(fidoOut), nil
		case "nvme":
			if args[0] == "list" {
				return []byte(nvmeList), nil
			}
			return []byte(`{"sanicap":2}`), nil
		}
		return nil, errors.New("unexpected " + name)
	}
}

func TestKeysStatus(t *testing.T) {
	dev := filepath.Join(t.TempDir(), "tpmrm0")
	if err := os.WriteFile(dev, nil, 0o600); err != nil {
		t.Fatal(err)
	}
	st := (&Keys{TPMDevice: dev, Run: fakeRun(nil)}).Status(context.Background())
	if !st.TPM.Present || len(st.TPM.PCR7) != 64 || st.TPM.Problem != "" {
		t.Fatalf("tpm = %+v", st.TPM)
	}
	if !st.FIDO.Available || len(st.FIDO.Keys) != 2 || !st.NVMe.Available || len(st.NVMe.Drives) != 1 || !st.NVMe.Drives[0].BlockErase || st.NVMe.Drives[0].CryptoErase {
		t.Fatalf("status = %+v", st)
	}
}

func TestKeysStatusSaysWhatFailed(t *testing.T) {
	st := (&Keys{TPMDevice: filepath.Join(t.TempDir(), "missing"), Run: fakeRun(map[string]bool{"fido2-token": true, "nvme": true})}).Status(context.Background())
	if st.TPM.Present || st.TPM.Problem == "" || st.FIDO.Available || st.NVMe.Available || st.FIDO.Keys == nil || st.NVMe.Drives == nil {
		t.Fatalf("status = %+v", st)
	}
	dev := filepath.Join(t.TempDir(), "tpmrm0")
	_ = os.WriteFile(dev, nil, 0o600)
	st = (&Keys{TPMDevice: dev, Run: fakeRun(map[string]bool{"tpm2_pcrread": true})}).Status(context.Background())
	if !st.TPM.Present || st.TPM.PCR7 != "" || st.TPM.Problem == "" {
		t.Fatalf("a failing tpm2_pcrread must give a problem and no value: %+v", st.TPM)
	}
}

func TestKeysRoute(t *testing.T) {
	s := &Server{S: &Service{}, Keys: func(ctx context.Context) (any, error) {
		return (&Keys{TPMDevice: "/nonexistent", Run: fakeRun(nil)}).Status(ctx), nil
	}}
	rec := httptest.NewRecorder()
	s.Handler().ServeHTTP(rec, httptest.NewRequest(http.MethodGet, "/v1/keys", nil))
	var got map[string]any
	if rec.Code != 200 || json.Unmarshal(rec.Body.Bytes(), &got) != nil || got["schema"] != KeysSchema {
		t.Fatalf("%d %s", rec.Code, rec.Body)
	}
	rec = httptest.NewRecorder()
	(&Server{S: &Service{}}).Handler().ServeHTTP(rec, httptest.NewRequest(http.MethodGet, "/v1/keys", nil))
	if rec.Code != 404 {
		t.Fatalf("without Keys the route is off, got %d", rec.Code)
	}
}
