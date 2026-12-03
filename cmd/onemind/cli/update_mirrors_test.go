// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"bytes"
	"strings"
	"testing"

	"github.com/onemindos/onemindos/internal/update"
)

func TestUpdateStatusShowsMirrorsAndLastMirror(t *testing.T) {
	c, err := update.ParseConfig([]byte("channel = security\nurl = https://example.org/s\nstate_dir = " + t.TempDir() +
		"\nmirrors = https://a.example/s, /media/usb/onemind\n"))
	if err != nil {
		t.Fatal(err)
	}
	st, err := update.LoadStatus(c)
	if err != nil {
		t.Fatal(err)
	}
	st.Mirror = "/media/usb/onemind"
	if err := st.Save(c); err != nil {
		t.Fatal(err)
	}
	var out bytes.Buffer
	if err := printStatus(c, false, &out); err != nil {
		t.Fatal(err)
	}
	for _, want := range []string{"mirrors", "https://a.example/s, /media/usb/onemind", "last mirror", "/media/usb/onemind"} {
		if !strings.Contains(out.String(), want) {
			t.Errorf("status output lacks %q:\n%s", want, out.String())
		}
	}
}
