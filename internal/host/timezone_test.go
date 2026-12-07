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
	"time"
)

// zoneBox is a zone directory with two real-looking zone files (TZif magic), one junk file and the symlink
// the image points /etc/localtime at.
func zoneBox(t *testing.T) *Timezone {
	t.Helper()
	root := t.TempDir()
	dir := filepath.Join(root, "zoneinfo")
	for name, body := range map[string]string{"UTC": "TZif2", "Europe/Berlin": "TZif2", "Pacific/Auckland": "TZif2", "zone.tab": "# not a zone"} {
		p := filepath.Join(dir, name)
		if err := os.MkdirAll(filepath.Dir(p), 0o755); err != nil {
			t.Fatal(err)
		}
		if err := os.WriteFile(p, []byte(body), 0o644); err != nil {
			t.Fatal(err)
		}
	}
	if err := os.Symlink("../Europe/Berlin", filepath.Join(dir, "Posix_Link")); err != nil {
		t.Fatal(err)
	}
	link := filepath.Join(root, "localtime")
	if err := os.Symlink(filepath.Join(dir, "UTC"), link); err != nil {
		t.Fatal(err)
	}
	// ChronyDir: a folder this test may write, as chrony's run folder is for a process that can reach chronyd.
	return &Timezone{ZoneDir: dir, Link: link, SyncStamp: filepath.Join(root, "synchronized"), ChronyDir: root}
}

func TestZoneNameIsAShapeCheck(t *testing.T) {
	for _, ok := range []string{"UTC", "Europe/Berlin", "America/Argentina/Buenos_Aires", "Etc/GMT+5"} {
		if !ZoneName(ok) {
			t.Errorf("%q refused", ok)
		}
	}
	for _, bad := range []string{"", "../etc/passwd", "/etc/passwd", "Europe/../../x", "posix/Europe/Berlin", "right/UTC", "a b", "Europe//Berlin", "A/B/C/D", "-UTC", "localtime", "posixrules", "Factory"} {
		if ZoneName(bad) {
			t.Errorf("%q accepted", bad)
		}
	}
}

func TestSetSwapsTheSymlinkAndCheckRefusesUnknownZones(t *testing.T) {
	z := zoneBox(t)
	if got := z.Current(); got != "UTC" {
		t.Fatalf("seed zone %q", got)
	}
	for _, bad := range []string{"Mars/Olympus", "zone.tab", "UTC/../zone.tab", "../zoneinfo/UTC"} {
		if err := z.Check(bad); err == nil {
			t.Errorf("%q passed Check", bad)
		}
		if err := z.Set(context.Background(), bad); err == nil {
			t.Errorf("%q was set", bad)
		}
	}
	if got := z.Current(); got != "UTC" {
		t.Fatalf("a refused zone changed the box: %q", got)
	}
	if err := z.Set(context.Background(), "Pacific/Auckland"); err != nil {
		t.Fatal(err)
	}
	if got := z.Current(); got != "Pacific/Auckland" {
		t.Fatalf("zone %q", got)
	}
	// What a process sees through the link is the zone file itself.
	if b, err := os.ReadFile(z.Link); err != nil || string(b) != "TZif2" {
		t.Fatalf("link does not resolve: %q %v", b, err)
	}
	if _, err := os.Lstat(z.Link + ".new"); !os.IsNotExist(err) {
		t.Fatal("temporary link left behind")
	}
}

func TestSetTimezoneIsAnApprovedJournaledAction(t *testing.T) {
	s, p := newService(t, t.TempDir(), "boot-1")
	if why := s.Unavailable(KindSetTimezone); why == "" {
		t.Fatal("no Zones: set-timezone must be unavailable")
	}
	z := zoneBox(t)
	s.Zones = z
	for _, bad := range []Request{
		{ActionID: "a", Kind: KindSetTimezone},                                               // no zone
		{ActionID: "a", Kind: KindRestart, Zone: "UTC"},                                      // zone on another kind
		{ActionID: "a", Kind: KindSetTimezone, Zone: "../../etc/passwd"},                     // not a zone name
		{ActionID: "a", Kind: KindSetTimezone, Zone: "UTC", Unit: "onemind-gateway.service"}, // extra field
	} {
		if err := bad.Validate(); err == nil {
			t.Errorf("%+v was valid", bad)
		}
	}
	var ref *Refusal
	if _, _, err := s.Submit(context.Background(), Request{ActionID: "act-bad", Kind: KindSetTimezone, Zone: "Mars/Olympus"}); !errors.As(err, &ref) || ref.Reason != "unknown_zone" {
		t.Fatalf("unknown zone: %v", err)
	}
	op, created, err := s.Submit(context.Background(), Request{ActionID: "act-tz", Kind: KindSetTimezone, Zone: "Europe/Berlin"})
	if err != nil || !created || op.Zone != "Europe/Berlin" {
		t.Fatalf("%+v %v %v", op, created, err)
	}
	s.Wait()
	got, _ := s.Store.Get("act-tz")
	if got.State != StateSucceeded || z.Current() != "Europe/Berlin" || p.reboots != 0 {
		t.Fatalf("journal %+v zone %q reboots %d", got, z.Current(), p.reboots)
	}
	if _, _, err := s.Submit(context.Background(), Request{ActionID: "act-tz", Kind: KindSetTimezone, Zone: "UTC"}); !errors.As(err, &ref) || ref.Reason != "action_id_reused" {
		t.Fatalf("reused id: %v", err)
	}
	// A box that cannot write the link reports the action failed, not succeeded.
	z.Link = filepath.Join(t.TempDir(), "missing-dir", "localtime")
	if _, _, err := s.Submit(context.Background(), Request{ActionID: "act-fail", Kind: KindSetTimezone, Zone: "UTC"}); err != nil {
		t.Fatal(err)
	}
	s.Wait()
	if got, _ := s.Store.Get("act-fail"); got.State != StateFailed || got.Reason != "host_error" {
		t.Fatalf("a failed set is reported failed: %+v", got)
	}
}

const showOut = "NTP=yes\nNTPSynchronized=yes\n"
const timesyncOut = "SystemNTPServers=\nServerName=0.debian.pool.ntp.org\nServerAddress=192.0.2.7\n" +
	"NTPMessage={ Leap=0, Version=4, Mode=4, Stratum=2, Precision=-24, RootDelay=1ms, Reference=C0000201 }\n"

func TestStatusReadsTheClock(t *testing.T) {
	z := zoneBox(t)
	stamp := time.Date(2026, 11, 25, 12, 0, 0, 0, time.UTC)
	if err := os.WriteFile(z.SyncStamp, nil, 0o644); err != nil {
		t.Fatal(err)
	}
	if err := os.Chtimes(z.SyncStamp, stamp, stamp); err != nil {
		t.Fatal(err)
	}
	z.Run = func(_ context.Context, name string, args ...string) ([]byte, error) {
		if name == "chronyc" {
			return nil, errors.New("chrony is unavailable on this image")
		}
		if name != "timedatectl" {
			t.Fatalf("ran %s", name)
		}
		if args[0] == "show-timesync" {
			return []byte(timesyncOut), nil
		}
		return []byte(showOut), nil
	}
	st := z.Status(context.Background())
	if st.Zone == nil || *st.Zone != "UTC" || st.NTPSynchronized == nil || !*st.NTPSynchronized || st.NTPEnabled == nil || !*st.NTPEnabled {
		t.Fatalf("%+v", st)
	}
	if st.Server == nil || *st.Server != "0.debian.pool.ntp.org" || st.Stratum == nil || *st.Stratum != 2 || st.LastSyncAt == nil || !st.LastSyncAt.Equal(stamp) || st.Problem != nil {
		t.Fatalf("%+v", st)
	}
}

func TestStatusNeverInventsWhatTheClockDidNotSay(t *testing.T) {
	z := zoneBox(t)
	z.Run = func(context.Context, string, ...string) ([]byte, error) { return nil, errors.New("exit status 1") }
	st := z.Status(context.Background())
	if st.NTPSynchronized != nil || st.NTPEnabled != nil || st.Server != nil || st.LastSyncAt != nil || st.Problem == nil || st.Zone == nil {
		t.Fatalf("%+v", st)
	}
	// Before timesyncd reaches a server: synchronised no, and no server named.
	z.Run = func(_ context.Context, name string, args ...string) ([]byte, error) {
		if name == "chronyc" {
			return nil, errors.New("chrony is unavailable on this image")
		}
		if args[0] == "show-timesync" {
			return []byte("ServerName=\nNTPMessage=\n"), nil
		}
		return []byte("NTP=yes\nNTPSynchronized=no\n"), nil
	}
	st = z.Status(context.Background())
	if st.NTPSynchronized == nil || *st.NTPSynchronized || st.Server != nil || st.Stratum != nil {
		t.Fatalf("%+v", st)
	}
}

func TestStatusReadsChronyReferenceAndKernelVerdict(t *testing.T) {
	z := zoneBox(t)
	const tracking = "CB00710F,203.0.113.15,3,1485510557.25,0.000006523,-0.000006747,0.000035822,3.225,0.000,0.129,0.013639022,0.001100737,64.2,Normal\n"
	z.Run = func(_ context.Context, name string, args ...string) ([]byte, error) {
		switch name {
		case "timedatectl":
			if args[0] == "show" {
				return []byte(showOut), nil
			}
		case "chronyc":
			if strings.Join(args, " ") == "-n -c tracking" {
				return []byte(tracking), nil
			}
		}
		t.Fatalf("unexpected command %s %v", name, args)
		return nil, nil
	}
	st := z.Status(context.Background())
	if st.Server == nil || *st.Server != "203.0.113.15" || st.Stratum == nil || *st.Stratum != 3 ||
		st.LastSyncAt == nil || !st.LastSyncAt.Equal(time.Unix(1485510557, 250000000)) ||
		st.NTPSynchronized == nil || !*st.NTPSynchronized {
		t.Fatalf("%+v", st)
	}
	// Offline time (CRITERIA-FIRSTBOOT.md section 54): chrony locked to the GPS refclock names it by its refid.
	var gps TimeStatus
	readChronyTracking([]byte("47505300,GPS,1,1765117200.5,0.000006523,-0.000006747,0.000035822,3.225,0.000,0.129,0.25,0.001100737,8.0,Normal\n"), &gps)
	if gps.Server == nil || *gps.Server != "GPS" || gps.Stratum == nil || *gps.Stratum != 1 || gps.LastSyncAt == nil {
		t.Fatalf("GPS reference clock not reported: %+v", gps)
	}
	for _, bad := range []string{
		"47505300,PPS,1,1765117200.5,0,0,0,0,0,0,0,0,8.0,Normal\n",    // name does not match the hex reference ID
		"47505300,gps rx,1,1765117200.5,0,0,0,0,0,0,0,0,8.0,Normal\n", // not a refid shape
		"4750,GPS,1,1765117200.5,0,0,0,0,0,0,0,0,8.0,Normal\n",        // a short reference ID
	} {
		var st TimeStatus
		if readChronyTracking([]byte(bad), &st); st.Server != nil || st.Stratum != nil {
			t.Fatalf("accepted %q: %+v", bad, st)
		}
	}
	var cold TimeStatus
	readChronyTracking([]byte("00000000,0.0.0.0,0,0,0,0,0,0,0,0,0,0,0,Not synchronised\n"), &cold)
	if cold.Server != nil || cold.Stratum != nil || cold.LastSyncAt != nil {
		t.Fatalf("invented an NTP sample: %+v", cold)
	}
}

// Alpha live review E3: the host helper (root with only CAP_DAC_READ_SEARCH) cannot make chronyc's socket in chrony's
// 0700 _chrony run folder, so it must not run chronyc there: the call only failed and left an AppArmor denial.
func TestStatusDoesNotRunChronycWhereItCannotMakeItsSocket(t *testing.T) {
	z := zoneBox(t)
	asked := ""
	z.MayCreateIn = func(dir string) bool { asked = dir; return false }
	z.Run = func(_ context.Context, name string, args ...string) ([]byte, error) {
		switch {
		case name == "chronyc":
			t.Fatalf("ran chronyc %v where it cannot make its socket", args)
		case name == "timedatectl" && args[0] == "show":
			return []byte(showOut), nil
		}
		return nil, errors.New("exit status 1")
	}
	st := z.Status(context.Background())
	if asked != z.ChronyDir {
		t.Fatalf("asked about %q, want chrony's run folder %q", asked, z.ChronyDir)
	}
	if st.NTPSynchronized == nil || !*st.NTPSynchronized || st.Problem != nil || st.Server != nil {
		t.Fatalf("the kernel's verdict must still be reported alone: %+v", st)
	}
	if (&Timezone{}).chronyDir() != "/run/chrony" {
		t.Fatal("chrony's run folder on the box is /run/chrony")
	}
}

func TestMayCreateInAsksTheKernel(t *testing.T) {
	dir := t.TempDir()
	if !mayCreateIn(dir) {
		t.Fatal("a folder this test owns must be writable")
	}
	if os.Geteuid() == 0 {
		t.Skip("root passes the mode bits; the refusal below needs an ordinary user")
	}
	locked := filepath.Join(dir, "locked")
	if err := os.Mkdir(locked, 0o500); err != nil {
		t.Fatal(err)
	}
	if mayCreateIn(locked) || mayCreateIn(filepath.Join(dir, "missing")) {
		t.Fatal("a read-only or missing folder must not count as writable")
	}
}

func TestTimeRoute(t *testing.T) {
	get := func(srv *Server) *httptest.ResponseRecorder {
		rec := httptest.NewRecorder()
		srv.Handler().ServeHTTP(rec, httptest.NewRequest("GET", "/v1/time", nil))
		return rec
	}
	if rec := get(&Server{}); rec.Code != http.StatusNotFound {
		t.Fatalf("no Time: the route is off, got %d", rec.Code)
	}
	z := zoneBox(t)
	z.Run = func(context.Context, string, ...string) ([]byte, error) { return []byte(showOut), nil }
	rec := get(&Server{Time: func(ctx context.Context) (any, error) { return z.Status(ctx), nil }})
	var body map[string]any
	if rec.Code != 200 || json.Unmarshal(rec.Body.Bytes(), &body) != nil || body["schema"] != TimeSchema || body["zone"] != "UTC" || body["ntp_synchronized"] != true {
		t.Fatalf("%d %s", rec.Code, rec.Body)
	}
}

// Debian's tzdata ships zoneinfo/localtime -> /etc/localtime. Whatever that ends at, a zone that steps out of
// the zone directory must be refused: setting it would point the box's link back at itself.
func TestCheckRefusesZonesWhoseLinksLeaveTheZoneDirectory(t *testing.T) {
	z := zoneBox(t)
	dir := z.ZoneDir
	outside := filepath.Join(filepath.Dir(dir), "etc-localtime")
	if err := os.Symlink(filepath.Join(dir, "UTC"), outside); err != nil {
		t.Fatal(err)
	}
	if err := os.Symlink(outside, filepath.Join(dir, "Loopy")); err != nil {
		t.Fatal(err)
	}
	if err := z.Check("Loopy"); err == nil {
		t.Fatal("a zone whose link goes through a path outside the zone directory was accepted")
	}
	if err := z.Check("UTC"); err != nil {
		t.Fatal(err)
	}
}
