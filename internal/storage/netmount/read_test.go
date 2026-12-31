// SPDX-License-Identifier: Apache-2.0

package netmount

import (
	"context"
	"io/fs"
	"os"
	"strings"
	"sync/atomic"
	"testing"
	"time"
)

// stuck plays a NAS that went away: every look at the marker waits until the test ends.
func stuck(t *testing.T, m *Manager) *atomic.Int32 {
	t.Helper()
	gate, calls := make(chan struct{}), &atomic.Int32{}
	t.Cleanup(func() { close(gate) })
	m.ReadTimeout = 20 * time.Millisecond
	m.Lstat = func(string) (os.FileInfo, error) {
		calls.Add(1)
		<-gate
		return nil, fs.ErrNotExist
	}
	return calls
}

func TestAStuckMarkerReadIsBoundedAndStartedOnce(t *testing.T) {
	m, _, _ := newManager(t)
	if _, err := m.mount(context.Background(), "nas1", smbSpec()); err != nil {
		t.Fatal(err)
	}
	calls := stuck(t, m)
	for i := 0; i < 5; i++ {
		answered := make(chan Status, 1)
		go func() { st, _ := m.Check(context.Background(), "nas1"); answered <- st }()
		select {
		case st := <-answered:
			if st.State != StateFailing || st.Reason != "unreachable" {
				t.Fatalf("read %d: %+v", i, st)
			}
		case <-time.After(5 * time.Second):
			t.Fatal("the marker read has no time limit")
		}
	}
	if n := calls.Load(); n != 1 {
		t.Fatalf("%d reads wait for one dead mount, want 1", n)
	}
}

func TestReadsThatNeverReturnHaveACeiling(t *testing.T) {
	m, _, _ := newManager(t)
	calls := stuck(t, m)
	limited := 0
	for i := 0; i < maxReads+3; i++ {
		if err := m.probe(context.Background(), "/m/"+strings.Repeat("x", i+1)); err == errReadLimit {
			limited++
		}
	}
	if n := calls.Load(); n != maxReads || limited != 3 {
		t.Fatalf("%d reads started and %d refused, want %d and 3", n, limited, maxReads)
	}
}

func TestANewMountIsNeverJudgedByAnOldRead(t *testing.T) {
	m, _, _ := newManager(t)
	dir := m.dir("nas1")
	started, release := make(chan struct{}), make(chan struct{})
	defer close(release)
	var calls atomic.Int32
	m.Lstat = func(string) (os.FileInfo, error) {
		if calls.Add(1) == 1 {
			close(started)
			<-release // The old read stays blocked across detach and the next probe.
			return nil, fs.ErrPermission
		}
		return nil, fs.ErrNotExist
	}
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()
	oldAnswer := make(chan error, 1)
	go func() { oldAnswer <- m.probe(ctx, dir) }()
	select {
	case <-started:
	case err := <-oldAnswer:
		t.Fatalf("the old probe answered before the read started: %v", err)
	}
	cancel()
	if err := <-oldAnswer; err != context.Canceled {
		t.Fatalf("the old probe did not leave its blocked read: %v", err)
	}
	m.umount(context.Background(), dir, true)
	if err := m.probe(context.Background(), dir); err != nil {
		t.Fatalf("the read after the detach joined the old one: %v", err)
	}
	if n := calls.Load(); n != 2 {
		t.Fatalf("got %d reads, want one old read and one fresh read", n)
	}
}

func TestAShareTheBoxMayNotReadIsNotCalledUnreachable(t *testing.T) {
	m, _, _ := newManager(t)
	if _, err := m.mount(context.Background(), "nas1", smbSpec()); err != nil {
		t.Fatal(err)
	}
	m.Probe = func(context.Context, string) error {
		return &fs.PathError{Op: "open", Path: "x", Err: fs.ErrPermission}
	}
	if st, _ := m.Check(context.Background(), "nas1"); st.State != StateFailing || st.Reason != "read_refused" {
		t.Fatalf("%+v", st)
	}
}

func TestADeadMountFromBeforeARestartIsNotCalledUnmounted(t *testing.T) {
	m, f, _ := newManager(t)
	f.mounted[m.dir("old")] = true // in place, but this service never made it since it started
	m.Probe = func(context.Context, string) error { return context.DeadlineExceeded }
	st, err := m.Check(context.Background(), "old")
	if err != nil || st.State != StateFailing || st.Reason != "unreachable" || len(m.List()) != 0 {
		t.Fatalf("%+v %v", st, err)
	}
}

func TestTheJournalNeverHoldsWhatTheMountProgramPrinted(t *testing.T) {
	m, f, logs := newManager(t)
	s := smbSpec()
	s.User = `WORK\alex`
	f.fail = "mount error(111): could not connect to 192.0.2.10 //NAS.EXAMPLE/Family for alex"
	if _, err := m.mount(context.Background(), "nas1", s); reason(err) != "unreachable" {
		t.Fatal(err)
	}
	for _, v := range []string{"192.0.2.10", "NAS.EXAMPLE", "Family", "alex", secret} {
		if strings.Contains(logs.String(), v) {
			t.Errorf("the journal shows %q: %s", v, logs)
		}
	}
	if !strings.Contains(logs.String(), "unreachable") {
		t.Errorf("the journal does not say why: %s", logs)
	}
}
