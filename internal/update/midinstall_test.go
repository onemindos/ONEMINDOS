// SPDX-License-Identifier: Apache-2.0

package update

import (
	"context"
	"errors"
	"strings"
	"testing"
	"time"

	"github.com/onemindos/onemindos/internal/heartbeat"
)

// insideWindow is 03:00 box time, inside the shipped 02:00-05:00 window.
func insideWindow() time.Time { return time.Date(2026, 12, 13, 3, 0, 0, 0, time.Local) }

// RAUC's pre-install handler writes the trial marker before the copy. A `rauc install`
// not made by the engine (CI's F4, a manual or USB/hub install) that runs inside the
// window must not be cut by the daemon's reboot (seen on PR #2367's image runs).
func TestNoRebootWhileRAUCInstalling(t *testing.T) {
	for _, conf := range []string{"window = 02:00-05:00\npolicy = notify\n", "window = 02:00-05:00\npolicy = auto\n"} {
		f := newFixture(t, "security", conf)
		f.add("vm", "0.1.1", true)
		f.publish(0)
		f.eng.Now = insideWindow
		f.eng.RAUCOperation = func(context.Context) (string, error) { return "installing", nil }
		f.write("gate/pending", "B 0.1.1\n") // written by pre-install; the copy is still running
		for _, m := range []Mode{ModeScheduled, ModeApply} {
			res, err := f.run(m)
			if err != nil {
				t.Fatal(err)
			}
			if res.Rebooted {
				t.Fatalf("%q mode %d: rebooted while RAUC was installing", conf, m)
			}
		}
		wantCalls(t, f.calls)
		st := f.status()
		if st.State != heartbeat.UpdatePendingReboot || st.TargetVersion != "0.1.1" || !strings.Contains(st.LastResult, "RAUC is still installing") {
			t.Fatalf("status %+v", st)
		}
	}
}

// Even the engine's own pending reboot waits while some other install is running.
func TestOwnPendingRebootWaitsWhileRAUCInstalling(t *testing.T) {
	f := newFixture(t, "security", "window = any\n")
	f.add("vm", "0.1.1", true)
	f.publish(0)
	if _, err := f.eng.Run(context.Background(), ModeScheduled, true); err != nil { // installs and reboots (the fake reboot leaves the marker)
		t.Fatal(err)
	}
	f.calls.log = nil
	f.eng.RAUCOperation = func(context.Context) (string, error) { return "installing", nil }
	if res, err := f.run(ModeScheduled); err != nil || res.Rebooted {
		t.Fatalf("rebooted %v err %v", res != nil && res.Rebooted, err)
	}
	wantCalls(t, f.calls)
	f.eng.RAUCOperation = func(context.Context) (string, error) { return "idle", nil }
	if res, err := f.run(ModeScheduled); err != nil || !res.Rebooted {
		t.Fatalf("own install not rebooted once RAUC is idle: err %v", err)
	}
	wantCalls(t, f.calls, "reboot")
}

// A finished install the engine did not make: the daemon never reboots for it on its
// schedule; the owner's `onemind update apply` does, once RAUC is idle.
func TestForeignInstallRebootWaitsForOwner(t *testing.T) {
	f := newFixture(t, "security", "window = 02:00-05:00\npolicy = auto\n")
	f.add("vm", "0.1.1", true)
	f.publish(0)
	f.eng.Now = insideWindow
	f.eng.RAUCOperation = func(context.Context) (string, error) { return "idle", nil }
	f.write("gate/pending", "B 0.1.1\n")
	res, err := f.run(ModeScheduled)
	if err != nil {
		t.Fatal(err)
	}
	if res.Rebooted {
		t.Fatal("daemon rebooted for an install it did not make")
	}
	wantCalls(t, f.calls)
	if st := f.status(); !strings.Contains(st.LastResult, "outside the update service") {
		t.Fatalf("status %+v", st)
	}
	if res, err = f.run(ModeApply); err != nil || !res.Rebooted {
		t.Fatalf("owner apply did not reboot: err %v", err)
	}
	wantCalls(t, f.calls, "reboot")
}

// When RAUC cannot be asked, an install the engine did not make is treated as still running.
func TestForeignInstallRAUCUnknownNoReboot(t *testing.T) {
	f := newFixture(t, "security", "window = any\n")
	f.add("vm", "0.1.1", true)
	f.publish(0)
	f.eng.RAUCOperation = func(context.Context) (string, error) { return "", errors.New("no bus") }
	f.write("gate/pending", "B 0.1.1\n")
	if res, err := f.run(ModeApply); err != nil || res.Rebooted {
		t.Fatalf("rebooted with RAUC state unknown: err %v", err)
	}
	wantCalls(t, f.calls)
}

func TestParseBusctlString(t *testing.T) {
	for in, want := range map[string]string{"s \"idle\"\n": "idle", "s \"installing\"": "installing"} {
		if got, err := parseBusctlString([]byte(in)); err != nil || got != want {
			t.Fatalf("%q: %q %v", in, got, err)
		}
	}
	for _, in := range []string{"", "idle", "u 3", "s \"x"} {
		if _, err := parseBusctlString([]byte(in)); err == nil {
			t.Fatalf("%q accepted", in)
		}
	}
}
