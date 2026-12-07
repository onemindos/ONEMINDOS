// SPDX-License-Identifier: Apache-2.0

// Package datasnap keeps a local, read-only btrfs snapshot of the box's data
// subvolume before every OS update and puts it back on the boot after an
// automatic rollback (founder learning note 20, section 4, gaps 1 and 2).
//
// The data disk is btrfs with two subvolumes (os/rootfs/layers/base/usr/lib/onemind/data_encrypt.py):
// "@", the default, mounted at /data (the gateway's databases, k3s, app state, the
// update and gate files), and "@storage", the owner's files, which snapper already
// snapshots. Only "@" holds state that a newer version can change in a way an
// older one cannot read, so only "@" is snapshotted and restored.
//
// The snapshots live in a plain directory of the btrfs top level (subvolid 5),
// next to "@" and "@storage" and never inside them, so a restore can swap "@"
// with a copy of the snapshot without moving the snapshots themselves:
//
//	<top>/@                                   /data
//	<top>/@storage                            /data/storage
//	<top>/onemind-update-snapshots/state.json the record (phase machine below)
//	<top>/onemind-update-snapshots/<time>_pre-update_<from>_to_<to>
//	<top>/onemind-update-snapshots/<time>_post-update_<from>_to_<to>
//
// Phases of the record: armed (snapshot taken, the new version has not run)
// -> trial (the new version booted, early, before its services) -> committed
// (it booted again with no trial marker: the gate committed it) or, on a boot
// of the old version, restored (the gate turned the new version away) or kept
// (the owner went back after a commit: the data stays, unless the owner asked for
// it back, RestoreRequestName, which restores as above; the gateway's own copy
// of its database from before the upgrade, core/onemind_core/store.py C-02,
// and the additive-only rule for database steps cover that case). A crash in
// the middle of a restore leaves the phase "restoring", and the next boot
// finishes it.
package datasnap

import (
	"bufio"
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"log/slog"
	"os"
	"os/exec"
	"path/filepath"
	"regexp"
	"sort"
	"strings"
	"time"
)

// Paths and names. The data partition answers to its partition label whether
// it is plain btrfs or an unlocked LUKS2 volume (70-onemind-data-crypt.rules).
const (
	DefaultDevice = "/dev/disk/by-partlabel/onemind-data"
	DataSubvol    = "@"
	Dir           = "onemind-update-snapshots"
	stateFile     = "state.json"
	restoreTmp    = "@.restore"
	// NoteName is written into the restored data's update state directory
	// (/data/onemind/update) so the update engine can report the restore.
	NoteName = "data-rollback.json"
	noteDir  = "onemind/update"

	KindPre  = "pre-update"
	KindPost = "post-update"
)

// Phases of the record.
const (
	PhaseArmed         = "armed"
	PhaseTrial         = "trial"
	PhaseCommitted     = "committed"
	PhaseRestoring     = "restoring"
	PhaseRestored      = "restored"
	PhaseKept          = "kept"
	PhaseRestoreFailed = "restore-failed"
)

// Boot actions (what Boot did).
const (
	ActionSkipped   = "skipped"
	ActionNone      = "none"
	ActionTrial     = "trial"
	ActionCommitted = "committed"
	ActionKept      = "kept"
	ActionRestored  = "restored"
)

// CarryOver lists the paths inside "@" that a restore copies from the data the
// new version left into the restored data: the health gate's own files (its
// verdict must survive, or the engine would offer the bad release again), the
// update engine's state (status, history, the TUF cache that protects against
// replayed metadata) and RAUC's slot status. Everything else comes back as it
// was before the update.
var CarryOver = []string{
	"onemind/update",
	"onemind/pending",
	"onemind/bad-releases",
	"onemind/gate.log",
	"onemind/data-failures.log",
	"rauc/central.raucs",
}

// versionRE is what an OS version may look like in a snapshot name
// (CHANNEL.md section 5: dot-separated numbers, maybe a -dev or -rc suffix).
var versionRE = regexp.MustCompile(`^[0-9A-Za-z][0-9A-Za-z.+~-]{0,63}$`)

// Record is <top>/onemind-update-snapshots/state.json.
type Record struct {
	Phase    string `json:"phase"`
	Snapshot string `json:"snapshot"` // the pre-update snapshot (a name in Dir)
	From     string `json:"from"`     // the version that ran when it was taken
	To       string `json:"to"`       // the version being installed
	TakenAt  string `json:"taken_at"`
	// GateVerdicts is how many gate verdicts against To bad-releases held when
	// the snapshot was taken. A boot of From that finds more knows the gate
	// turned To away after this snapshot (clock-independent).
	GateVerdicts int    `json:"gate_verdicts"`
	Post         string `json:"post,omitempty"` // the post-update snapshot a restore kept
	Reason       string `json:"reason,omitempty"`
	UpdatedAt    string `json:"updated_at"`
}

// Note is what a restore leaves in /data/onemind/update/data-rollback.json.
type Note struct {
	From         string `json:"from"` // the version the box went back to
	To           string `json:"to"`   // the version the gate turned away
	RestoredFrom string `json:"restored_from"`
	KeptAs       string `json:"kept_as"`
	At           string `json:"at"`
	Reason       string `json:"reason"`
}

// Runner runs a system command (blkid, mount, umount, btrfs).
type Runner interface {
	Run(ctx context.Context, name string, args ...string) ([]byte, error)
}

// ExecRunner runs the real commands.
type ExecRunner struct{}

// Run implements Runner.
func (ExecRunner) Run(ctx context.Context, name string, args ...string) ([]byte, error) {
	out, err := exec.CommandContext(ctx, name, args...).CombinedOutput()
	if err != nil {
		return out, fmt.Errorf("%s %s: %w: %s", name, strings.Join(args, " "), err, lastLine(out))
	}
	return out, nil
}

// Manager takes, prunes and restores the snapshots.
type Manager struct {
	Device string // the data partition
	Top    string // where the btrfs top level is mounted while working
	Run    Runner
	Log    *slog.Logger
	Now    func() time.Time
	// Wait is how long to wait for Device to appear (early boot).
	Wait time.Duration
}

// New returns a Manager for the real box.
func New(top string, log *slog.Logger) *Manager {
	return &Manager{Device: DefaultDevice, Top: top, Run: ExecRunner{}, Log: log, Now: time.Now, Wait: 30 * time.Second}
}

// TakeResult is what Take did.
type TakeResult struct {
	Snapshot string   // the new snapshot's name; empty when skipped
	Skipped  string   // why none was taken (not an error: the update goes on and says so)
	Pruned   []string // older snapshots deleted
}

// BootResult is what Boot did.
type BootResult struct {
	Action string
	Detail string
}

func (m *Manager) now() time.Time {
	if m.Now == nil {
		return time.Now()
	}
	return m.Now()
}

// probe returns why this box keeps no local snapshot, or "" for a btrfs data disk.
func (m *Manager) probe(ctx context.Context) (string, error) {
	end := time.Now().Add(m.Wait)
	for {
		if _, err := os.Stat(m.Device); err == nil {
			break
		}
		if !time.Now().Before(end) {
			return "no OneMind data partition (" + m.Device + " is missing): a compose or developer install keeps no local snapshot", nil
		}
		time.Sleep(time.Second)
	}
	out, err := m.Run.Run(ctx, "blkid", "-o", "value", "-s", "TYPE", m.Device)
	t := strings.TrimSpace(string(out))
	if i := strings.IndexByte(t, '\n'); i >= 0 {
		t = t[:i]
	}
	switch {
	case t == "btrfs":
		return "", nil
	case t == "crypto_LUKS":
		return "the data disk is encrypted and still locked: there is no data to snapshot", nil
	case err != nil || t == "":
		return "the data partition shows no filesystem (" + errText(err) + ")", nil
	}
	return "the data disk is " + t + ", not btrfs: local snapshots need the btrfs layout (boxes installed before #152 keep ext4)", nil
}

func errText(err error) string {
	if err == nil {
		return "blkid printed nothing"
	}
	return err.Error()
}

// mountTop mounts the btrfs top level at m.Top and returns the unmount.
func (m *Manager) mountTop(ctx context.Context) (func(), error) {
	if err := os.MkdirAll(m.Top, 0o700); err != nil {
		return nil, err
	}
	if _, err := m.Run.Run(ctx, "mount", "-t", "btrfs", "-o", "subvolid=5", m.Device, m.Top); err != nil {
		return nil, fmt.Errorf("mount the btrfs top level: %w", err)
	}
	return func() {
		if _, err := m.Run.Run(context.WithoutCancel(ctx), "umount", m.Top); err != nil {
			m.Log.Warn("cannot unmount the btrfs top level", "dir", m.Top, "err", err)
		}
	}, nil
}

func (m *Manager) dir() string             { return filepath.Join(m.Top, Dir) }
func (m *Manager) data() string            { return filepath.Join(m.Top, DataSubvol) }
func (m *Manager) snap(name string) string { return filepath.Join(m.dir(), name) }

// Take snapshots "@" read-only before the install of to over from, records it
// as armed, and keeps the newest keep snapshots of each kind (the one the
// record names is never deleted). Taking it again for the same update (the
// engine refreshes it right before the reboot) replaces the earlier one.
func (m *Manager) Take(ctx context.Context, from, to string, keep int) (TakeResult, error) {
	if !versionRE.MatchString(from) || !versionRE.MatchString(to) {
		return TakeResult{}, fmt.Errorf("invalid versions %q -> %q", from, to)
	}
	if keep < 1 {
		keep = 1
	}
	skip, err := m.probe(ctx)
	if err != nil || skip != "" {
		return TakeResult{Skipped: skip}, err
	}
	umount, err := m.mountTop(ctx)
	if err != nil {
		return TakeResult{}, err
	}
	defer umount()
	if !isDir(m.data()) {
		return TakeResult{Skipped: "the btrfs data disk has no @ subvolume (an older layout): no local snapshot"}, nil
	}
	if err := os.MkdirAll(m.dir(), 0o700); err != nil {
		return TakeResult{}, err
	}
	prev, err := m.load()
	if err != nil {
		m.Log.Warn("unreadable snapshot record; starting a new one", "err", err)
		prev = nil
	}
	if prev != nil && prev.Phase == PhaseRestoring {
		// A new record would forget the half-done restore and the snapshot it is putting back.
		return TakeResult{}, fmt.Errorf("the data restore after the rollback from %s has not finished (%s); reboot to let it finish", prev.To, prev.Reason)
	}
	now := m.now().UTC()
	name := m.unique(snapName(now, KindPre, from, to))
	if _, err := m.Run.Run(ctx, "btrfs", "subvolume", "snapshot", "-r", m.data(), m.snap(name)); err != nil {
		return TakeResult{}, fmt.Errorf("snapshot the data subvolume: %w", err)
	}
	rec := Record{Phase: PhaseArmed, Snapshot: name, From: from, To: to, TakenAt: now.Format(time.RFC3339),
		GateVerdicts: gateVerdicts(m.data(), to)}
	if err := m.save(&rec); err != nil {
		// A snapshot no record names would never be restored: do not keep it.
		if _, derr := m.Run.Run(ctx, "btrfs", "subvolume", "delete", m.snap(name)); derr != nil {
			m.Log.Warn("cannot delete the unrecorded snapshot", "name", name, "err", derr)
		}
		return TakeResult{}, fmt.Errorf("record the snapshot: %w", err)
	}
	res := TakeResult{Snapshot: name}
	if prev != nil && prev.Phase == PhaseArmed && prev.From == from && prev.To == to && prev.Snapshot != name && isDir(m.snap(prev.Snapshot)) {
		if _, err := m.Run.Run(ctx, "btrfs", "subvolume", "delete", m.snap(prev.Snapshot)); err != nil {
			m.Log.Warn("cannot delete the snapshot this one replaces", "name", prev.Snapshot, "err", err)
		} else {
			res.Pruned = append(res.Pruned, prev.Snapshot)
		}
	}
	res.Pruned = append(res.Pruned, m.prune(ctx, keep, &rec)...)
	return res, nil
}

// prune keeps the newest keep snapshots of each kind; the ones rec names are
// kept on top of that.
func (m *Manager) prune(ctx context.Context, keep int, rec *Record) []string {
	entries, err := os.ReadDir(m.dir())
	if err != nil {
		m.Log.Warn("cannot list the snapshots", "err", err)
		return nil
	}
	byKind := map[string][]string{}
	for _, e := range entries {
		if k := kindOf(e.Name()); k != "" && e.IsDir() {
			byKind[k] = append(byKind[k], e.Name())
		}
	}
	var pruned []string
	for _, kind := range []string{KindPre, KindPost} {
		names := byKind[kind]
		sort.Sort(sort.Reverse(sort.StringSlice(names))) // names start with the UTC time: newest first
		n := 0
		for _, name := range names {
			if name == rec.Snapshot || name == rec.Post || n < keep {
				n++
				continue
			}
			if _, err := m.Run.Run(ctx, "btrfs", "subvolume", "delete", m.snap(name)); err != nil {
				m.Log.Warn("cannot prune an old snapshot", "name", name, "err", err)
				continue
			}
			pruned = append(pruned, name)
		}
	}
	return pruned
}

// Boot runs early on every boot, before /data is mounted. It moves the record
// along and, on the boot of the old version after the gate turned the new one
// away, puts the pre-update data back (see the package comment).
func (m *Manager) Boot(ctx context.Context, booted string) (BootResult, error) {
	skip, err := m.probe(ctx)
	if err != nil || skip != "" {
		return BootResult{Action: ActionSkipped, Detail: skip}, err
	}
	umount, err := m.mountTop(ctx)
	if err != nil {
		return BootResult{Action: ActionSkipped}, err
	}
	defer umount()
	rec, err := m.load()
	if err != nil {
		return BootResult{Action: ActionNone}, fmt.Errorf("snapshot record: %w", err)
	}
	if rec == nil {
		return BootResult{Action: ActionNone, Detail: "no pre-update snapshot recorded"}, nil
	}
	switch rec.Phase {
	case PhaseRestoring:
		return m.restore(ctx, rec, rec.Reason)
	case PhaseArmed:
		if booted == rec.To {
			rec.Phase = PhaseTrial
			if err := m.save(rec); err != nil {
				return BootResult{Action: ActionNone}, err
			}
			return BootResult{Action: ActionTrial, Detail: rec.To + " is on trial; the data from before it is in " + rec.Snapshot}, nil
		}
	case PhaseCommitted:
		// The owner went back after the commit and asked for the data from before the update too (worklist 59).
		if booted == rec.From && restoreRequested(m.data(), rec) {
			return m.restore(ctx, rec, ownerRestoreReason(rec))
		}
	case PhaseTrial:
		switch booted {
		case rec.To:
			if _, err := os.Stat(filepath.Join(m.data(), "onemind", "pending")); errors.Is(err, os.ErrNotExist) {
				rec.Phase = PhaseCommitted
				if err := m.save(rec); err != nil {
					return BootResult{Action: ActionNone}, err
				}
				return BootResult{Action: ActionCommitted, Detail: rec.To + " was committed; the data stays as it is"}, nil
			}
		case rec.From:
			return m.backOnOld(ctx, rec)
		}
	}
	return BootResult{Action: ActionNone, Detail: "phase " + rec.Phase + ", booted " + booted}, nil
}

// backOnOld decides, on a boot of the old version after the new one ran, whether
// the pre-update data comes back. The rule: always, when the health gate turned
// the new version away (its trial marker still names it: the trial crashed
// before a verdict; or bad-releases holds a new verdict against it). Why always:
// the trial lasts minutes (the gate's deadline is 300 s), so little real data is
// at stake, and a new version may have migrated anything in "@" (the gateway's
// tables, k3s's datastore, app state); what it wrote is kept read-only, never
// deleted. Never when the owner went back after a commit (verdict
// owner-rollback) or when the new version was committed earlier: that can be
// weeks of the owner's data, which stays; the old version then relies on the
// gateway's pre-upgrade database copy (store.py C-02) and additive-only steps.
func (m *Manager) backOnOld(ctx context.Context, rec *Record) (BootResult, error) {
	why := ""
	switch {
	case lastVerdict(m.data(), rec.To) == "owner-rollback" && restoreRequested(m.data(), rec):
		why = ownerRestoreReason(rec)
	case lastVerdict(m.data(), rec.To) == "owner-rollback":
		rec.Phase, rec.Reason = PhaseKept, "the owner went back from "+rec.To+" after it was committed: the data stays"
	case markerVersion(m.data()) == rec.To:
		why = "the trial of " + rec.To + " ended without a verdict (crash, hang or power cut); the gate's fell-back check rejects it"
	case gateVerdicts(m.data(), rec.To) > rec.GateVerdicts:
		why = "the health gate turned " + rec.To + " away (" + lastVerdict(m.data(), rec.To) + ")"
	default:
		rec.Phase, rec.Reason = PhaseKept, "back on "+rec.From+" with no gate verdict against "+rec.To+" (it was committed): the data stays"
	}
	if why != "" {
		return m.restore(ctx, rec, why)
	}
	if err := m.save(rec); err != nil {
		return BootResult{Action: ActionNone}, err
	}
	return BootResult{Action: ActionKept, Detail: rec.Reason}, nil
}

// restore swaps "@" for a writable copy of the pre-update snapshot. Every step
// can be repeated, so a power cut at any point is finished by the next boot,
// and at every point the default subvolume still mounts a complete "@" (the
// default is kept by subvolume id until set-default moves it):
//
//  1. record phase restoring and the post-update snapshot's name;
//  2. snapshot the pre-update snapshot to <top>/@.restore (writable);
//  3. copy CarryOver from the current "@" into it, and write the note;
//  4. rename "@" to the post-update snapshot's name (nothing is deleted);
//  5. rename "@.restore" to "@" and make it the default subvolume;
//  6. make the post-update snapshot read-only; record phase restored.
func (m *Manager) restore(ctx context.Context, rec *Record, why string) (BootResult, error) {
	now := m.now().UTC()
	if rec.Phase != PhaseRestoring || rec.Post == "" {
		rec.Phase, rec.Reason = PhaseRestoring, why
		if rec.Post == "" {
			rec.Post = m.unique(snapName(now, KindPost, rec.From, rec.To))
		}
		if err := m.save(rec); err != nil {
			return BootResult{Action: ActionNone}, err
		}
	}
	at, tmp, post, pre := m.data(), filepath.Join(m.Top, restoreTmp), m.snap(rec.Post), m.snap(rec.Snapshot)
	fail := func(err error) (BootResult, error) {
		// The phase stays "restoring": the next boot tries again from where this stopped.
		return BootResult{Action: ActionNone, Detail: "restore stopped: " + err.Error()}, err
	}
	if !exists(post) {
		if !isDir(pre) {
			rec.Phase, rec.Reason = PhaseRestoreFailed, "the pre-update snapshot "+rec.Snapshot+" is gone: the data stays as "+rec.To+" left it"
			if err := m.save(rec); err != nil {
				return BootResult{Action: ActionNone}, err
			}
			return BootResult{Action: ActionNone, Detail: rec.Reason}, errors.New(rec.Reason)
		}
		if exists(tmp) {
			if _, err := m.Run.Run(ctx, "btrfs", "subvolume", "delete", tmp); err != nil {
				return fail(err)
			}
		}
		if _, err := m.Run.Run(ctx, "btrfs", "subvolume", "snapshot", pre, tmp); err != nil {
			return fail(err)
		}
		if err := carryOver(at, tmp, m.Log); err != nil {
			return fail(fmt.Errorf("carry the gate and update state over: %w", err))
		}
		note := Note{From: rec.From, To: rec.To, RestoredFrom: rec.Snapshot, KeptAs: rec.Post, At: now.Format(time.RFC3339), Reason: rec.Reason}
		if err := writeJSON(filepath.Join(tmp, noteDir, NoteName), note, 0o644); err != nil {
			return fail(fmt.Errorf("write the restore note: %w", err))
		}
		if exists(at) {
			if err := os.Rename(at, post); err != nil {
				return fail(err)
			}
		}
	}
	if exists(tmp) {
		if exists(at) {
			return fail(errors.New("both @ and @.restore exist; leaving both for a person to look at"))
		}
		if err := os.Rename(tmp, at); err != nil {
			return fail(err)
		}
	}
	if !isDir(at) {
		return fail(errors.New("no @ subvolume after the swap"))
	}
	if _, err := m.Run.Run(ctx, "btrfs", "subvolume", "set-default", at); err != nil {
		return fail(err)
	}
	if exists(post) {
		if _, err := m.Run.Run(ctx, "btrfs", "property", "set", "-ts", post, "ro", "true"); err != nil {
			return fail(err)
		}
	}
	rec.Phase = PhaseRestored
	if err := m.save(rec); err != nil {
		return BootResult{Action: ActionNone}, err
	}
	syncAll()
	return BootResult{Action: ActionRestored, Detail: fmt.Sprintf("data from before %s put back from %s (%s); what %s wrote is kept read-only as %s",
		rec.To, rec.Snapshot, rec.Reason, rec.To, rec.Post)}, nil
}

// --- the record ------------------------------------------------------------

func (m *Manager) load() (*Record, error) {
	b, err := os.ReadFile(filepath.Join(m.dir(), stateFile))
	if errors.Is(err, os.ErrNotExist) {
		return nil, nil
	} else if err != nil {
		return nil, err
	}
	var r Record
	if err := json.Unmarshal(b, &r); err != nil {
		return nil, err
	}
	return &r, nil
}

func (m *Manager) save(r *Record) error {
	r.UpdatedAt = m.now().UTC().Format(time.RFC3339)
	return writeJSON(filepath.Join(m.dir(), stateFile), r, 0o600)
}

// writeJSON writes durably: a temporary file, fsync, rename, fsync of the directory.
func writeJSON(path string, v any, mode os.FileMode) error {
	b, err := json.MarshalIndent(v, "", "  ")
	if err != nil {
		return err
	}
	if err := os.MkdirAll(filepath.Dir(path), 0o755); err != nil {
		return err
	}
	tmp := path + ".tmp"
	f, err := os.OpenFile(tmp, os.O_CREATE|os.O_TRUNC|os.O_WRONLY, mode)
	if err != nil {
		return err
	}
	_, werr := f.Write(append(b, '\n'))
	serr := f.Sync()
	cerr := f.Close()
	if err := errors.Join(werr, serr, cerr); err != nil {
		os.Remove(tmp)
		return err
	}
	if err := os.Rename(tmp, path); err != nil {
		os.Remove(tmp)
		return err
	}
	if d, err := os.Open(filepath.Dir(path)); err == nil {
		_ = d.Sync()
		d.Close()
	}
	return nil
}

// --- names -------------------------------------------------------------------

func snapName(t time.Time, kind, from, to string) string {
	return t.Format("20060102T150405Z") + "_" + kind + "_" + from + "_to_" + to
}

// unique returns name, or name with a counter on its time part when taken.
func (m *Manager) unique(name string) string {
	if !exists(m.snap(name)) {
		return name
	}
	stamp, rest, _ := strings.Cut(name, "_")
	for n := 2; ; n++ {
		c := fmt.Sprintf("%s-%d_%s", stamp, n, rest)
		if !exists(m.snap(c)) {
			return c
		}
	}
}

func kindOf(name string) string {
	parts := strings.SplitN(name, "_", 3)
	if len(parts) == 3 && (parts[1] == KindPre || parts[1] == KindPost) {
		return parts[1]
	}
	return ""
}

// --- the gate's files, read inside "@" -----------------------------------------

// badLines returns the verdicts bad-releases records for version v, oldest first.
func badLines(data, v string) []string {
	b, err := os.ReadFile(filepath.Join(data, "onemind", "bad-releases"))
	if err != nil {
		return nil
	}
	var out []string
	sc := bufio.NewScanner(bytes.NewReader(b))
	for sc.Scan() {
		var ver, verdict string
		for _, f := range strings.Fields(sc.Text()) {
			if s, ok := strings.CutPrefix(f, "version="); ok {
				ver = s
			} else if s, ok := strings.CutPrefix(f, "verdict="); ok {
				verdict = s
			}
		}
		if ver == v {
			out = append(out, verdict)
		}
	}
	return out
}

// gateVerdicts counts the gate's verdicts against v (an owner's go-back is not one).
func gateVerdicts(data, v string) int {
	n := 0
	for _, verdict := range badLines(data, v) {
		if verdict != "owner-rollback" {
			n++
		}
	}
	return n
}

func lastVerdict(data, v string) string {
	l := badLines(data, v)
	if len(l) == 0 {
		return ""
	}
	return l[len(l)-1]
}

// RestoreRequestName is the marker internal/host writes into the gate's folder when the owner going back asks
// for the data from before the update too (host.DataRestoreRequested): "<time> from=<left> to=<back> snapshot=<name>".
const RestoreRequestName = "data-restore-requested"

// restoreRequested is true when the owner's go-back asked for this record's data: the marker names the version
// left (rec.To), the version gone back to (rec.From) and this record's snapshot, and the owner's verdict is there.
// It is not carried over, so the restored data never asks again.
func restoreRequested(data string, rec *Record) bool {
	b, err := os.ReadFile(filepath.Join(data, "onemind", RestoreRequestName))
	if err != nil || lastVerdict(data, rec.To) != "owner-rollback" {
		return false
	}
	f := map[string]string{}
	for _, field := range strings.Fields(string(b)) {
		if k, v, ok := strings.Cut(field, "="); ok {
			f[k] = v
		}
	}
	return f["from"] == rec.To && f["to"] == rec.From && f["snapshot"] == rec.Snapshot
}

func ownerRestoreReason(rec *Record) string {
	return "the owner went back from " + rec.To + " to " + rec.From + " and asked for the data from before the update"
}

// markerVersion is the version the gate's trial marker names, or "".
func markerVersion(data string) string {
	b, err := os.ReadFile(filepath.Join(data, "onemind", "pending"))
	if err != nil {
		return ""
	}
	if f := strings.Fields(string(b)); len(f) > 1 {
		return f[1]
	}
	return ""
}

// --- copying -------------------------------------------------------------------

// carryOver makes each CarryOver path in dst what it is in src: copied when src
// has it, removed when src does not. Symbolic links are never followed or copied.
func carryOver(src, dst string, log *slog.Logger) error {
	for _, rel := range CarryOver {
		s, d := filepath.Join(src, rel), filepath.Join(dst, rel)
		if err := os.RemoveAll(d); err != nil {
			return err
		}
		fi, err := os.Lstat(s)
		if errors.Is(err, os.ErrNotExist) {
			continue
		} else if err != nil {
			return err
		}
		if err := os.MkdirAll(filepath.Dir(d), 0o755); err != nil {
			return err
		}
		if err := copyTree(s, d, fi, log); err != nil {
			return err
		}
	}
	return nil
}

func copyTree(s, d string, fi os.FileInfo, log *slog.Logger) error {
	switch {
	case fi.Mode()&os.ModeSymlink != 0:
		log.Warn("not carrying over a symbolic link", "path", s)
		return nil
	case fi.IsDir():
		if err := os.Mkdir(d, fi.Mode().Perm()); err != nil {
			return err
		}
		keepOwner(d, fi, log)
		entries, err := os.ReadDir(s)
		if err != nil {
			return err
		}
		for _, e := range entries {
			cfi, err := os.Lstat(filepath.Join(s, e.Name()))
			if err != nil {
				return err
			}
			if err := copyTree(filepath.Join(s, e.Name()), filepath.Join(d, e.Name()), cfi, log); err != nil {
				return err
			}
		}
		return nil
	case fi.Mode().IsRegular():
		if err := copyFile(s, d, fi.Mode().Perm()); err != nil {
			return err
		}
		keepOwner(d, fi, log)
		return nil
	}
	log.Warn("not carrying over a special file", "path", s)
	return nil
}

// keepOwner gives the copy the original's owner (the copy is made by root).
func keepOwner(d string, fi os.FileInfo, log *slog.Logger) {
	uid, gid, ok := owner(fi)
	if !ok || (uid == os.Getuid() && gid == os.Getgid()) {
		return
	}
	if err := os.Lchown(d, uid, gid); err != nil {
		log.Warn("cannot keep the owner of a carried-over file", "path", d, "err", err)
	}
}

func copyFile(s, d string, mode os.FileMode) error {
	in, err := os.Open(s)
	if err != nil {
		return err
	}
	defer in.Close()
	out, err := os.OpenFile(d, os.O_CREATE|os.O_EXCL|os.O_WRONLY, mode)
	if err != nil {
		return err
	}
	_, cerr := io.Copy(out, in)
	return errors.Join(cerr, out.Close())
}

// --- small helpers -------------------------------------------------------------

func exists(p string) bool { _, err := os.Lstat(p); return err == nil }

func isDir(p string) bool {
	fi, err := os.Lstat(p)
	return err == nil && fi.IsDir()
}

func lastLine(b []byte) string {
	s := strings.TrimSpace(string(b))
	if i := strings.LastIndexByte(s, '\n'); i >= 0 {
		s = s[i+1:]
	}
	if len(s) > 300 {
		s = s[:300]
	}
	return s
}

// BootedVersion reads ONEMIND_VERSION from an os-release file.
func BootedVersion(osRelease string) (string, error) {
	b, err := os.ReadFile(osRelease)
	if err != nil {
		return "", err
	}
	sc := bufio.NewScanner(bytes.NewReader(b))
	for sc.Scan() {
		if v, ok := strings.CutPrefix(strings.TrimSpace(sc.Text()), "ONEMIND_VERSION="); ok {
			if v = strings.Trim(v, `"'`); v != "" {
				return v, nil
			}
		}
	}
	return "", fmt.Errorf("%s has no ONEMIND_VERSION", osRelease)
}
