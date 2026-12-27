// SPDX-License-Identifier: Apache-2.0

package host

import (
	"bytes"
	"context"
	"encoding/csv"
	"errors"
	"fmt"
	"io"
	"math"
	"net/netip"
	"os"
	"os/exec"
	"path/filepath"
	"regexp"
	"strconv"
	"strings"
	"time"
)

// Time zone and clock (P-04). The root is read-only, so systemd-timedated cannot rewrite /etc/localtime.
// The image ships /etc/localtime as a symlink to /data/state/localtime (onemind-data-layout seeds it as
// UTC), and setting the zone swaps that one symlink to the zone file in /usr/share/zoneinfo. The zone
// therefore lives on /data: it survives a reboot and an A/B update. libc readers see a change at once; a Go
// process keeps the time.Local it loaded at start, so onemindd reads the zone again through internal/boxclock
// for the update window and the backup schedule (final review 2, C-07). timedatectl gives the kernel sync
// verdict. chronyc and timesyncd report the selected source.
//
// Programs that want the zone's name read it in one of two ways. Many read /etc/localtime one step and expect a
// path under /usr/share/zoneinfo; ours is a link to a link, so they find no name there. Measured on a Latitude
// (release 0.1.20261225025652, 2026-12-25): `date` was right, the desktop bar (Waybar 0.12.0, which asks the C++
// library) showed UTC, and `timedatectl` said "Time zone: n/a (UTC, +0000)". By their source the C++ library, GLib and Flatpak look in
// /etc/timezone next, so the image ships that as a link to /data/state/timezone: one line with the name. The
// localtime link stays the one truth. Set changes both, onemind-data-layout writes the name again from the link at
// every start, and Current() reads only the link. timedatectl keeps saying "n/a", because systemd accepts only a
// direct link: nothing of ours may ask it for the zone's name.

// TimeSchema names GET /v1/time's shape.
const TimeSchema = "onemind.host.time/v1"

const (
	// DefaultZoneDir is where tzdata puts the zone files.
	DefaultZoneDir = "/usr/share/zoneinfo"
	// DefaultZoneLink is the symlink /etc/localtime points at; it lives on the data partition.
	DefaultZoneLink = "/data/state/localtime"
	// DefaultZoneNameFile is what /etc/timezone points at: one line with the zone's name, for programs that ask for it.
	DefaultZoneNameFile = "/data/state/timezone"
	// DefaultSyncStamp is touched by systemd-timesyncd each time it adjusts the clock.
	DefaultSyncStamp = "/run/systemd/timesync/synchronized"
	// DefaultChronyDir is chrony's run folder. chronyc asks chronyd over the Unix socket there and first makes its own
	// socket (chronyc.<pid>.sock) in the same folder; OneMind's chrony has no UDP command port (cmdport 0).
	DefaultChronyDir = "/run/chrony"
)

var zoneRe = regexp.MustCompile(`^[A-Za-z][A-Za-z0-9_+-]*(/[A-Za-z0-9_+-]+){0,2}$`)

// ZoneName reports whether s looks like an IANA zone name (Europe/Berlin, UTC, Etc/GMT+5). It is a shape
// check only; Timezone.Check looks for the zone file.
func ZoneName(s string) bool {
	if len(s) > 64 || !zoneRe.MatchString(s) {
		return false
	}
	// posix/ and right/ are alternative copies of the database, never what an owner picks.
	if strings.HasPrefix(s, "posix/") || strings.HasPrefix(s, "right/") {
		return false
	}
	// tzdata's own helper entries: localtime links back to /etc/localtime (which is our symlink: a loop),
	// posixrules and Factory are not zones.
	switch s {
	case "localtime", "posixrules", "Factory":
		return false
	}
	return true
}

// Timezone sets and reads the zone and reads the clock. The zero value is the production box.
type Timezone struct {
	ZoneDir   string // default DefaultZoneDir
	Link      string // default DefaultZoneLink
	NameFile  string // default DefaultZoneNameFile
	SyncStamp string // default DefaultSyncStamp
	ChronyDir string // default DefaultChronyDir
	// MayCreateIn reports whether this process may make a file in a folder (default: access(2) with W_OK|X_OK).
	MayCreateIn func(dir string) bool
	// Run runs a command and returns its stdout (default: exec with a 5 s limit).
	Run func(ctx context.Context, name string, args ...string) ([]byte, error)
	Now func() time.Time
}

func (t *Timezone) zoneDir() string {
	if t.ZoneDir != "" {
		return t.ZoneDir
	}
	return DefaultZoneDir
}

func (t *Timezone) link() string {
	if t.Link != "" {
		return t.Link
	}
	return DefaultZoneLink
}

func (t *Timezone) nameFile() string {
	if t.NameFile != "" {
		return t.NameFile
	}
	return DefaultZoneNameFile
}

func (t *Timezone) chronyDir() string {
	if t.ChronyDir != "" {
		return t.ChronyDir
	}
	return DefaultChronyDir
}

// chronyReachable reports whether chronyc can talk to chronyd from this process. The host helper (onemind-host.service)
// runs as root with only CAP_DAC_READ_SEARCH, and chrony's run folder is 0700 _chrony, so chronyc cannot make its
// socket there: run anyway, it only failed and left an AppArmor denial for /run/chrony/chronyc.<pid>.sock in the
// kernel log (alpha live review E3, CRITERIA-FIRSTBOOT.md section 40, F43). Then the kernel's verdict is reported alone.
func (t *Timezone) chronyReachable() bool {
	may := t.MayCreateIn
	if may == nil {
		may = mayCreateIn
	}
	return may(t.chronyDir())
}

func (t *Timezone) stamp() string {
	if t.SyncStamp != "" {
		return t.SyncStamp
	}
	return DefaultSyncStamp
}

// Check refuses a name this box has no zone file for (a TZif file inside the zone directory).
func (t *Timezone) Check(zone string) error {
	if !ZoneName(zone) {
		return errors.New("that is not a time zone name")
	}
	dir, err := filepath.EvalSymlinks(t.zoneDir())
	if err != nil {
		return errors.New("this box has no time zone database")
	}
	path, err := filepath.EvalSymlinks(filepath.Join(dir, zone))
	if err != nil || !strings.HasPrefix(path, dir+string(filepath.Separator)) {
		return fmt.Errorf("this box does not know the time zone %q", zone)
	}
	// Every link on the way must stay inside the zone directory, even when the end lands back inside it
	// (zoneinfo/localtime -> /etc/localtime -> /data/state/localtime -> ... would loop once we swap the link).
	if leavesDir(dir, zone) {
		return fmt.Errorf("this box does not know the time zone %q", zone)
	}
	f, err := os.Open(path)
	if err != nil {
		return fmt.Errorf("this box does not know the time zone %q", zone)
	}
	defer f.Close()
	magic := make([]byte, 4)
	if _, err := io.ReadFull(f, magic); err != nil || string(magic) != "TZif" {
		return fmt.Errorf("%q is not a time zone", zone)
	}
	return nil
}

// leavesDir reports whether resolving zone under dir, one symlink step at a time, ever points outside dir.
func leavesDir(dir, zone string) bool {
	cur := filepath.Join(dir, zone)
	for range 16 {
		fi, err := os.Lstat(cur)
		if err != nil {
			return true
		}
		if fi.Mode()&os.ModeSymlink == 0 {
			return false
		}
		target, err := os.Readlink(cur)
		if err != nil {
			return true
		}
		if !filepath.IsAbs(target) {
			target = filepath.Join(filepath.Dir(cur), target)
		}
		target = filepath.Clean(target)
		if !strings.HasPrefix(target, dir+string(filepath.Separator)) {
			return true
		}
		cur = target
	}
	return true
}

// Set makes zone the box's zone: the name in the name file and the symlink on /data, both or neither. Everything
// that can run out of room is written beside its place first, so the change itself, and taking it back, is renames.
// The link goes last because it is the truth: a power cut between the two leaves the old zone, and the next start
// writes the name from the link again.
func (t *Timezone) Set(_ context.Context, zone string) error {
	if err := t.Check(zone); err != nil {
		return err
	}
	link, name := t.link(), t.nameFile()
	newLink, newName, oldName := link+".new", name+".new", name+".old"
	cleanup := func() {
		for _, p := range []string{newLink, newName, oldName} {
			_ = os.Remove(p)
		}
	}
	cleanup()
	defer cleanup()
	if err := os.Symlink(filepath.Join(t.zoneDir(), zone), newLink); err != nil {
		return err
	}
	if err := writeZoneName(newName, []byte(zone+"\n")); err != nil {
		return err
	}
	old, err := os.ReadFile(name)
	had := err == nil
	if had {
		if err := writeZoneName(oldName, old); err != nil {
			return err
		}
	} else if !errors.Is(err, os.ErrNotExist) {
		return err
	}
	if err := os.Rename(newName, name); err != nil {
		return err
	}
	if err := os.Rename(newLink, link); err != nil {
		if had {
			return errors.Join(err, os.Rename(oldName, name))
		}
		return errors.Join(err, os.Remove(name))
	}
	return nil
}

// writeZoneName writes a file every program on the box may read, whatever this process's umask is.
func writeZoneName(path string, body []byte) error {
	if err := os.WriteFile(path, body, 0o644); err != nil {
		return err
	}
	return os.Chmod(path, 0o644)
}

// Current is the zone the symlink names, or "" when it names nothing in the zone directory.
func (t *Timezone) Current() string {
	target, err := os.Readlink(t.link())
	if err != nil {
		return ""
	}
	zone, ok := strings.CutPrefix(target, t.zoneDir()+"/")
	if !ok || !ZoneName(zone) {
		return ""
	}
	return zone
}

// TimeStatus is GET /v1/time. Fields the clock did not report are null, never guessed.
type TimeStatus struct {
	Schema string `json:"schema"`
	// Zone is the box's zone name; null when /etc/localtime names none (the image's default is UTC).
	Zone *string `json:"zone"`
	// NTPEnabled is timedatectl's NTP: whether the box is asked to keep its clock from the network.
	NTPEnabled *bool `json:"ntp_enabled"`
	// NTPSynchronized is timedatectl's NTPSynchronized: the clock is currently set from a time server.
	NTPSynchronized *bool `json:"ntp_synchronized"`
	// Server is the selected time source when the active provider can report it.
	Server  *string `json:"server"`
	Stratum *int    `json:"stratum"`
	// LastSyncAt is the provider's time of the last synchronisation or reference sample.
	LastSyncAt *time.Time `json:"last_sync_at"`
	At         time.Time  `json:"at"`
	// Problem says why the clock state could not be read (timedatectl failed); the zone is still given.
	Problem *string `json:"problem"`
}

var stratumRe = regexp.MustCompile(`Stratum=(\d{1,2})\b`)

// parseProps reads `systemctl show` style Key=Value lines.
func parseProps(out []byte) map[string]string {
	m := map[string]string{}
	for _, line := range strings.Split(string(out), "\n") {
		if k, v, ok := strings.Cut(line, "="); ok && k != "" {
			m[k] = strings.TrimSpace(v)
		}
	}
	return m
}

func yesNo(v string) *bool {
	switch v {
	case "yes":
		t := true
		return &t
	case "no":
		f := false
		return &f
	}
	return nil
}

// Status reads the zone and the clock. It never fails: what cannot be read is null, and Problem says why.
func (t *Timezone) Status(ctx context.Context) TimeStatus {
	now := time.Now
	if t.Now != nil {
		now = t.Now
	}
	st := TimeStatus{Schema: TimeSchema, At: now().UTC()}
	if z := t.Current(); z != "" {
		st.Zone = &z
	}
	run := t.Run
	if run == nil {
		run = execOutput
	}
	out, err := run(ctx, "timedatectl", "show", "-p", "NTP", "-p", "NTPSynchronized")
	if err != nil {
		p := "the clock could not be read from systemd-timedated"
		st.Problem = &p
		return st
	}
	props := parseProps(out)
	st.NTPEnabled, st.NTPSynchronized = yesNo(props["NTP"]), yesNo(props["NTPSynchronized"])
	if t.chronyReachable() {
		if out, err := run(ctx, "chronyc", "-n", "-c", "tracking"); err == nil {
			readChronyTracking(out, &st)
			return st
		}
	}
	// Ubuntu and older installed hubs may still use timesyncd.
	if out, err := run(ctx, "timedatectl", "show-timesync"); err == nil {
		ts := parseProps(out)
		if name := ts["ServerName"]; name != "" && len(name) <= 253 && !strings.ContainsAny(name, " \t\x00") {
			st.Server = &name
		}
		if m := stratumRe.FindStringSubmatch(ts["NTPMessage"]); m != nil {
			n, _ := strconv.Atoi(m[1])
			st.Stratum = &n
		}
	}
	if fi, err := os.Stat(t.stamp()); err == nil {
		at := fi.ModTime().UTC()
		st.LastSyncAt = &at
	}
	return st
}

// chronyc -c prints the reference ID, numerical address, stratum and reference sample time.
func readChronyTracking(out []byte, status *TimeStatus) {
	fields, err := csv.NewReader(bytes.NewReader(out)).Read()
	if err != nil || len(fields) != 14 || fields[13] == "Not synchronised" {
		return
	}
	addr, err := netip.ParseAddr(fields[1])
	stratum, stratumErr := strconv.Atoi(fields[2])
	seconds, timeErr := strconv.ParseFloat(fields[3], 64)
	if err != nil || addr.IsUnspecified() || stratumErr != nil || stratum < 1 || stratum > 15 {
		return
	}
	server := addr.String()
	status.Server, status.Stratum = &server, &stratum
	if timeErr == nil && seconds > 0 && seconds < 253402300800 {
		whole, fraction := math.Modf(seconds)
		at := time.Unix(int64(whole), int64(fraction*1e9)).UTC()
		status.LastSyncAt = &at
	}
}

func execOutput(ctx context.Context, name string, args ...string) ([]byte, error) {
	ctx, cancel := context.WithTimeout(ctx, 5*time.Second)
	defer cancel()
	var out bytes.Buffer
	cmd := exec.CommandContext(ctx, name, args...)
	cmd.Stdout = &limitWriter{w: &out, n: 1 << 16}
	return out.Bytes(), cmd.Run()
}

// limitWriter drops what is written past n bytes.
type limitWriter struct {
	w io.Writer
	n int
}

func (l *limitWriter) Write(p []byte) (int, error) {
	if l.n > 0 {
		k := min(len(p), l.n)
		_, _ = l.w.Write(p[:k])
		l.n -= k
	}
	return len(p), nil
}
