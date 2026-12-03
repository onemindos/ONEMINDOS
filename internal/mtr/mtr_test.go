// SPDX-License-Identifier: Apache-2.0

package mtr

import (
	"context"
	"errors"
	"strings"
	"testing"
)

// recorded is the shape `mtr --report --json -n -c 10 1.1.1.1` printed on the research box (mtr 0.95).
const recorded = `{"report":{"mtr":{"src":"box","dst":"1.1.1.1","tos":"0x0","tests":"10","psize":"64","bitpattern":"0x00"},
"hubs":[{"count":"1","host":"192.168.1.1","Loss%":0.0,"Snt":10,"Last":0.9,"Avg":1.1,"Best":0.8,"Wrst":2.0,"StDev":0.3},
{"count":"2","host":"???","Loss%":100.0,"Snt":10,"Last":0.0,"Avg":0.0,"Best":0.0,"Wrst":0.0,"StDev":0.0},
{"count":3,"host":"1.1.1.1","Loss%":10.0,"Snt":10,"Last":9.5,"Avg":9.9,"Best":9.1,"Wrst":12.4,"StDev":1.0}]}}`

type fake struct {
	out, errOut string
	err         error
	args        []string
}

func (f *fake) Run(_ context.Context, name string, args ...string) ([]byte, []byte, error) {
	f.args = append([]string{name}, args...)
	return []byte(f.out), []byte(f.errOut), f.err
}

func TestParsesARecordedReport(t *testing.T) {
	f := &fake{out: recorded}
	r, err := Check(context.Background(), f, "1.1.1.1")
	if err != nil || !r.OK || len(r.Hops) != 3 {
		t.Fatalf("report = %+v err=%v", r, err)
	}
	if r.Hops[0].Host != "192.168.1.1" || r.Hops[2].N != 3 || r.Hops[2].LossPc != 10 || *r.Hops[2].AvgMs != 9.9 {
		t.Fatalf("hops = %+v", r.Hops)
	}
	if got := strings.Join(f.args, " "); got != "mtr --report --json -n -c 10 1.1.1.1" {
		t.Fatalf("command = %q", got)
	}
}

func TestNoNetworkIsAnAnswer(t *testing.T) {
	f := &fake{errOut: "mtr: Network is unreachable\n", err: errors.New("exit status 1")}
	r, err := Check(context.Background(), f, "1.1.1.1")
	if err != nil || r.OK || r.Problem != "no_network" || len(r.Hops) != 0 || r.Message == "" {
		t.Fatalf("report = %+v err=%v", r, err)
	}
}

func TestOtherFailures(t *testing.T) {
	for stderr, want := range map[string]string{
		"mtr: Failed to resolve host: x.invalid: Name or service not known": "name_not_found",
		"boom": "failed",
	} {
		r, _ := Check(context.Background(), &fake{errOut: stderr, err: errors.New("exit status 1")}, "x.invalid")
		if r.Problem != want {
			t.Errorf("%q -> %q, want %q", stderr, r.Problem, want)
		}
	}
	r, _ := Check(context.Background(), &fake{err: errors.New(`exec: "mtr": executable file not found in $PATH`)}, "1.1.1.1")
	if r.Problem != "no_probe" {
		t.Errorf("missing binary -> %q", r.Problem)
	}
}

func TestTargetIsCheckedBeforeAnythingRuns(t *testing.T) {
	for _, bad := range []string{"", "-c1", "a b", "x;rm", "fe80::1%eth0", "a..b", "-", strings.Repeat("a", 300), "host\n"} {
		f := &fake{out: recorded}
		if _, err := Check(context.Background(), f, bad); err == nil || f.args != nil {
			t.Errorf("%q accepted (ran %v)", bad, f.args)
		}
	}
	for _, ok := range []string{"1.1.1.1", "2606:4700::1111", "example.com", "box.local", "example.com."} {
		if ValidTarget(ok) != nil {
			t.Errorf("%q refused", ok)
		}
	}
}

func TestHostileHostFieldIsReplaced(t *testing.T) {
	hops, err := Parse([]byte(`{"report":{"hubs":[{"count":"1","host":"a\nb","Loss%":0,"Snt":1}]}}`))
	if err != nil || hops[0].Host != "???" {
		t.Fatalf("%+v %v", hops, err)
	}
}

func TestSandboxGivesOnlyRawSockets(t *testing.T) {
	a := strings.Join(SandboxArgs("mtr", "--report", "1.1.1.1"), " ")
	for _, want := range []string{"DynamicUser=yes", "CapabilityBoundingSet=CAP_NET_RAW", "AmbientCapabilities=CAP_NET_RAW",
		"NoNewPrivileges=yes", "ProtectSystem=strict", "RuntimeMaxSec=60", "-- mtr --report 1.1.1.1"} {
		if !strings.Contains(a, want) {
			t.Errorf("sandbox lacks %q: %s", want, a)
		}
	}
}
