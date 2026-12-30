// SPDX-License-Identifier: Apache-2.0

package update

import (
	"context"
	"errors"
	"fmt"
	"log/slog"
	"math/rand/v2"
	"net/http"
	"os"
	"path/filepath"
	"strings"
	"time"

	"github.com/onemindos/onemindos/internal/backup"
	"github.com/onemindos/onemindos/internal/boxclock"
	"github.com/onemindos/onemindos/internal/heartbeat"
)

// Mode is how a run was started.
type Mode int

// Modes.
const (
	ModeScheduled Mode = iota // the daemon: policy + window decide
	ModeCheck                 // `onemind update check`: fetch, decide, report; never install
	ModeApply                 // `onemind update apply`: the owner asks to install now
)

// Engine runs update cycles. Every outside effect is an interface or a
// field so tests can replace it.
type Engine struct {
	// followUntil limits one authenticated, scheduled worker request.
	followUntil time.Time
	Cfg         *Config
	Installer   Installer
	Snapshotter Snapshotter // nil = restic not configured
	// Local takes the local btrfs snapshot of the data subvolume before every
	// install, with or without a backup destination (internal/datasnap). nil =
	// none wired (tests); New wires onemind-data-snapshot.service.
	Local    LocalSnapshotter
	Rebooter Rebooter
	// RAUCOperation reports RAUC's own operation state ("idle" or "installing", the
	// de.pengutronix.rauc.Installer Operation property). nil = not wired (tests): idle.
	RAUCOperation func(ctx context.Context) (string, error)
	HTTP          *http.Client
	Log           *slog.Logger
	Now           func() time.Time             // local time
	Free          func(string) (uint64, error) // free bytes on the download filesystem
	TUFTime       time.Time                    // tests only: TUF reference time instead of now
	// Mirror, when set, is a directory (USB stick or mounted LAN share) laid
	// out like the channel (CHANNEL.md section 3: TUF metadata files and the
	// bundles side by side). Metadata and bundle are verified exactly as online:
	// same image-shipped root, same TUF cache (rollback protection), same
	// length and hash checks, and RAUC re-checks its own signature. Only the
	// freshness check is relaxed, by Cfg.OfflineGrace.
	Mirror string
}

// source is where one run reads the channel from.
type source struct {
	cfg     *Config // URL and TargetsURL rewritten for this mirror
	hc      *http.Client
	ref     time.Time // TUF reference time; zero = now
	mirror  string    // set for a directory mirror (offline grace applies)
	name    string    // what to show: the URL or directory
	timeout time.Duration
}

// sources returns the ordered places to try. --mirror (Engine.Mirror) wins and
// is the only one; otherwise Cfg.Mirrors, or the single URL.
func (e *Engine) sources(now time.Time) ([]source, error) {
	if e.Mirror != "" {
		s, err := e.dirSource(e.Mirror, now)
		return []source{s}, err
	}
	if len(e.Cfg.Mirrors) == 0 {
		return []source{{cfg: e.Cfg, hc: e.HTTP, ref: e.TUFTime, name: e.Cfg.URL, timeout: e.Cfg.MirrorTimeout}}, nil
	}
	var out []source
	for _, m := range e.Cfg.Mirrors {
		if strings.HasPrefix(m, "/") {
			s, err := e.dirSource(m, now)
			if err != nil {
				// An unplugged stick is not fatal: keep the entry so the
				// attempt is reported and the next mirror is tried.
				s = source{name: m, mirror: m}
				s.cfg = nil
			}
			out = append(out, s)
			continue
		}
		mc := *e.Cfg
		mc.URL = m
		if m != e.Cfg.URL {
			mc.TargetsURL = m
		}
		out = append(out, source{cfg: &mc, hc: e.HTTP, ref: e.TUFTime, name: m, timeout: e.Cfg.MirrorTimeout})
	}
	return out, nil
}

func (e *Engine) dirSource(dir string, now time.Time) (source, error) {
	if !filepath.IsAbs(dir) {
		return source{}, fmt.Errorf("mirror %q: must be an absolute directory path", dir)
	}
	if fi, err := os.Stat(dir); err != nil || !fi.IsDir() {
		return source{}, fmt.Errorf("mirror %q: not a readable directory", dir)
	}
	tr := &http.Transport{}
	tr.RegisterProtocol("file", http.NewFileTransport(http.Dir(dir)))
	mc := *e.Cfg
	mc.URL, mc.TargetsURL = "file:///", "file:///"
	ref := e.TUFTime
	if ref.IsZero() {
		ref = now
	}
	return source{cfg: &mc, hc: &http.Client{Transport: tr}, ref: ref.Add(-e.Cfg.OfflineGrace), mirror: dir, name: dir}, nil
}

// fetchFrom tries each source in order and returns the first verified index
// and its position. A mirror that is unreachable, slow, stale, or serves
// metadata TUF refuses is skipped (never trusted); the errors are joined.
func (e *Engine) fetchFrom(srcs []source) (*Index, int, error) {
	var errs []error
	for i, s := range srcs {
		idx, err := e.fetchOne(s)
		if err == nil {
			return idx, i, nil
		}
		if len(srcs) > 1 {
			e.Log.Warn("mirror failed, trying the next", "mirror", s.name, "err", err)
			err = fmt.Errorf("mirror %s: %w", s.name, err)
		}
		errs = append(errs, err)
	}
	return nil, -1, errors.Join(errs...)
}

func (e *Engine) fetchOne(s source) (*Index, error) {
	if s.cfg == nil {
		return nil, fmt.Errorf("mirror %q: not a readable directory", s.name)
	}
	hc := s.hc
	if s.timeout > 0 && hc != nil {
		c := *hc
		if c.Timeout == 0 || c.Timeout > s.timeout {
			c.Timeout = s.timeout
		}
		hc = &c
	}
	return fetchIndex(s.cfg, hc, s.ref)
}

// New returns an Engine wired to the real rauc, restic and reboot command.
func New(c *Config, log *slog.Logger) *Engine {
	e := &Engine{
		Cfg:           c,
		Installer:     RAUC{Binary: c.RAUCBinary},
		Rebooter:      Command{Argv: c.RebootCommand},
		RAUCOperation: raucOperation,
		HTTP:          &http.Client{Timeout: 30 * time.Minute},
		Log:           log,
		Now:           boxclock.Now, // the box zone as it is now, not as it was at boot (C-07)
		Free:          freeBytes,
	}
	e.Local = localSnapshotOff{}
	if c.LocalSnapshot {
		e.Local = localSnapshotUnit{StateDir: c.StateDir, Keep: c.LocalSnapshotKeep, UnitFile: localSnapshotUnitFile}
	}
	if c.ResticConfigured() {
		e.Snapshotter = Restic{Binary: c.ResticBinary, Repository: c.ResticRepository, PasswordFile: c.ResticPasswordFile,
			Paths: []string{"/data"}, Excludes: snapshotExcludes(c)}
	} else {
		e.Snapshotter = managedRestic{ConfigPath: backup.ConfigPath(), Excludes: snapshotExcludes(c)}
	}
	return e
}

// snapshotExcludes is what the pre-update snapshot of /data leaves out: the
// bundles, the update state and, when the restic repository is a local
// directory (a bare path or "local:<path>", e.g. /data/backup/restic), the
// repository itself, which would otherwise be copied into itself every time.
func snapshotExcludes(c *Config) []string {
	ex := []string{c.DownloadDir, c.StateDir}
	repo := strings.TrimPrefix(c.ResticRepository, "local:")
	if filepath.IsAbs(repo) {
		ex = append(ex, filepath.Clean(repo))
	}
	return ex
}

// Result is what one run did.
type Result struct {
	Decision  Decision
	Reason    string
	Candidate *Target
	Skips     []Skip
	Rebooted  bool
	Status    *Status
}

// Run performs one update cycle. noReboot applies to ModeApply only.
func (e *Engine) Run(ctx context.Context, mode Mode, noReboot bool) (*Result, error) {
	return e.run(ctx, mode, noReboot, "")
}

// RunTarget explicitly applies only the exact version named in an approved job.
func (e *Engine) RunTarget(ctx context.Context, version string) (*Result, error) {
	if !jobVersionRE.MatchString(version) {
		return nil, errors.New("invalid approved update version")
	}
	return e.run(ctx, ModeApply, false, version)
}

// FollowTarget runs the exact target authorized by the hub's automatic policy.
// It uses the normal scheduled checks, so an offer cannot override TUF, a
// publisher hold, a local opt-out, postponement, or a pending boot verdict.
func (e *Engine) FollowTarget(ctx context.Context, version, channel string, until time.Time) (*Result, error) {
	if channel != e.Cfg.Channel || !jobVersionRE.MatchString(version) || !e.Now().Before(until) {
		return nil, errors.New("invalid or expired automatic update offer")
	}
	follower := *e
	follower.followUntil = until
	return follower.run(ctx, ModeScheduled, false, version)
}

func (e *Engine) run(ctx context.Context, mode Mode, noReboot bool, version string) (*Result, error) {
	if e.Cfg.Channel == ChannelDev {
		if err := devUpdateAllowed(); err != nil {
			return nil, err
		}
	}
	unlock, err := lock(e.Cfg.StateDir)
	if err != nil {
		return nil, err
	}
	defer unlock()

	st, err := LoadStatus(e.Cfg)
	if err != nil {
		return nil, err
	}
	res := &Result{Status: st}
	box, err := ReadBox(e.Cfg)
	if err != nil {
		return res, e.fail(st, "", "box: "+err.Error())
	}
	prev := st.CurrentVersion // what the last run saw running; reconcile spots an owner go-back by it
	st.CurrentVersion = box.Version
	if !box.MarkerPresent && box.Version != "" {
		// Running and committed: the gate passed this version, so any earlier
		// bad verdict for it is stale.
		if cleared, cerr := ClearBadRelease(e.Cfg, box.Version); cerr != nil {
			e.Log.Warn("cannot clear stale bad-releases entry", "version", box.Version, "err", cerr)
		} else if cleared {
			e.Log.Info("cleared stale bad-releases entry for the committed running version", "version", box.Version)
		}
	}
	bad, err := ReadBadReleases(e.Cfg)
	if err != nil {
		return res, e.fail(st, "", "bad-releases: "+err.Error())
	}
	e.reconcile(st, box, bad, prev)
	if version != "" {
		if box.MarkerPresent && box.MarkerVersion != version {
			return res, errors.Join(errors.New("another OS update is waiting for its boot verdict"), st.Save(e.Cfg))
		}
		if box.Version == version && !box.MarkerPresent {
			return res, st.Save(e.Cfg)
		}
		if box.TrialPending() {
			return res, errors.Join(errors.New("the health gate is still deciding the approved update"), st.Save(e.Cfg))
		}
	}

	// Installed but not yet rebooted: finish that before anything else.
	if st.State == heartbeat.UpdatePendingReboot && mode != ModeCheck {
		res.Decision, res.Reason = DecideBlockedTrial, "installed "+st.TargetVersion+", reboot pending"
		res.Rebooted = e.maybeReboot(ctx, st, mode, noReboot)
		return res, st.Save(e.Cfg)
	}

	now := e.Now()
	ts := now.UTC().Format(time.RFC3339)
	st.LastCheck = &ts
	srcs, err := e.sources(now)
	if err != nil {
		return res, e.fail(st, "", err.Error())
	}
	idx, used, err := e.fetchFrom(srcs)
	if err != nil {
		e.Log.Warn("update check failed", "channel", e.Cfg.Channel, "err", err)
		st.LastResult = "check failed: " + err.Error()
		if st.State != heartbeat.UpdateTrial && st.State != heartbeat.UpdatePendingReboot {
			st.State = heartbeat.UpdateError
		}
		return res, errors.Join(err, st.Save(e.Cfg))
	}
	st.Mirror = srcs[used].name
	cand, skips := selectTarget(e.Cfg, idx, box, bad, version)
	res.Candidate, res.Skips = cand, skips
	if version != "" && cand == nil {
		return res, e.fail(st, box.Version, "approved OS version "+version+" is unavailable or ineligible")
	}
	for _, s := range skips {
		e.Log.Debug("target skipped", "path", s.Path, "why", s.Why)
	}
	st.AvailableVersion = nil
	if cand != nil {
		v := cand.Meta.Version
		st.AvailableVersion = &v // the newest, even when the rollout holds it: the owner may still approve it
	}
	act, held, why := e.rollout(st, idx, box, bad, cand, mode, now)
	if st.State == heartbeat.UpdateError {
		st.State = heartbeat.UpdateIdle
	}
	postpone, perr := ReadPostpone(e.Cfg)
	if perr != nil {
		e.Log.Warn("postpone-until unreadable; ignoring it", "err", perr)
	}
	policy, window := e.settings(st)
	res.Decision, res.Reason = Decide(DecideInput{
		Policy: policy, Window: window, Now: now, PostponeUntil: postpone,
		TrialPending: box.MarkerPresent, HaveCandidate: cand != nil, Explicit: mode == ModeApply,
		RolloutHeld: held, RolloutWhy: why,
	})
	st.Decision, st.Reason = string(res.Decision), res.Reason
	avail := "none"
	if cand != nil {
		avail = cand.Meta.Version
	}
	e.Log.Info("update decision", "channel", e.Cfg.Channel, "current", box.Version, "available", avail,
		"policy", policy, "window", window.String(), "decision", res.Decision, "reason", res.Reason)
	if act != nil {
		res.Candidate = act // what an install now would take (an older release while the newest is held)
	}
	if mode == ModeCheck || res.Decision != DecideInstall {
		switch {
		case res.Decision == DecideInstall: // ModeCheck
			st.LastResult = "check: would install " + act.Meta.Version
		case (res.Decision == DecideNothing || res.Decision == DecideBlockedTrial) && st.State != heartbeat.UpdateIdle:
			// keep the verdict / trial text the reconcile step reported
		default:
			st.LastResult = string(res.Decision) + ": " + res.Reason
		}
		return res, st.Save(e.Cfg)
	}
	if err := e.install(ctx, st, srcs[used:], idx, act, box.Version); err != nil {
		return res, err
	}
	res.Rebooted = e.maybeReboot(ctx, st, mode, noReboot)
	return res, st.Save(e.Cfg)
}

// rollout applies the staged rollout (rollout.go) to the newest candidate. It records the rollout in
// the status while the release is not open to every box, and returns the target to act on, whether
// the rollout holds every candidate, and why. An explicit owner request (ModeApply: `onemind update
// apply`, or an approved os.update.install for an exact version) overrides the rollout. While the
// newest is held, an older applicable release that is open to this box is still taken: pausing a bad
// release must not strand boxes on an even older one.
func (e *Engine) rollout(st *Status, idx *Index, box Box, bad BadReleases, cand *Target, mode Mode, now time.Time) (*Target, bool, string) {
	st.StagedRollout, st.RolloutBucket = nil, nil
	if cand == nil {
		return nil, false, ""
	}
	id := e.Cfg.Identity()
	v := CheckRollout(cand, id, now)
	if !v.Released || v.Rollout.Percent < 100 {
		sr := &heartbeat.StagedRollout{Version: cand.Meta.Version, Percent: v.Rollout.Percent, Paused: v.Rollout.Paused,
			Waiting: !v.Released, Reason: v.Why}
		if !v.Rollout.Start.IsZero() {
			sr.Start = v.Rollout.Start.UTC().Format(time.RFC3339)
		}
		if v.Released {
			sr.Reason = fmt.Sprintf("rolling out in stages: %d%% of boxes so far, and this box is in this wave", v.Rollout.Percent)
		}
		b := v.Bucket
		st.StagedRollout, st.RolloutBucket = sr, &b
	}
	if v.Released {
		return cand, false, ""
	}
	if mode == ModeApply {
		e.Log.Info("the owner asked to update now: installing ahead of the staged rollout", "version", cand.Meta.Version, "rollout", v.Why)
		return cand, false, ""
	}
	if !e.followUntil.IsZero() {
		return nil, true, cand.Meta.Version + ": " + v.Why
	}
	alt, _ := selectWhere(e.Cfg, idx, box, bad, "", func(t *Target) bool { return CheckRollout(t, id, now).Released })
	e.Log.Info("staged rollout holds the newest release for this box", "version", cand.Meta.Version, "why", v.Why,
		"older_release_open", alt != nil)
	if alt != nil {
		return alt, false, ""
	}
	return nil, true, cand.Meta.Version + ": " + v.Why
}

// reconcile turns what the box shows after a (re)boot into the reported
// state. RAUC's exit status alone never counts as success (B4.2,
// [C-TD-casaos-zimaos-044]): only the booted version plus the gate's
// marker decide committed vs rolled back.
func (e *Engine) reconcile(st *Status, box Box, bad BadReleases, prev string) {
	now := e.Now().UTC().Format(time.RFC3339)
	switch {
	case box.MarkerPresent && box.MarkerVersion == box.Version:
		st.State, st.TargetVersion = heartbeat.UpdateTrial, box.Version
		st.LastResult = "trial: health gate is deciding on " + box.Version
	case box.MarkerPresent:
		if st.State != heartbeat.UpdatePendingReboot {
			st.LastResult = "installed " + box.MarkerVersion + ", reboot pending"
		}
		st.State = heartbeat.UpdatePendingReboot
		if st.TargetVersion == "" || (box.MarkerVersion != "" && box.MarkerVersion != "?") {
			// The marker names what the next boot tries; an install made outside this
			// engine (CI, `rauc install` by hand, USB) wrote it, so report that version.
			st.TargetVersion = box.MarkerVersion
		}
	case st.State == heartbeat.UpdateTrial || st.State == heartbeat.UpdatePendingReboot:
		from := st.TargetVersion
		st.EngineInstalled = ""
		if box.Version == st.TargetVersion {
			st.State, st.LastResult = heartbeat.UpdateCommitted, "committed "+box.Version+" (health gate passed)"
			st.PreviousVersion, st.PreviousData = "", ""
			if st.FromVersion != box.Version {
				st.PreviousVersion = st.FromVersion // the other slot still holds it: "go back" boots it (P-16)
				st.PreviousData = st.LocalSnapshot  // and this snapshot the data from before it (worklist 59)
			}
			st.addHistory(HistoryEntry{At: now, From: st.FromVersion, To: box.Version, Result: heartbeat.UpdateCommitted})
		} else {
			v := bad.Verdict(from)
			if v == "" {
				v = "unknown"
			}
			st.State = heartbeat.UpdateRolledBack
			st.PreviousVersion, st.PreviousData = "", "" // the other slot holds the version the gate turned away
			st.LastResult = fmt.Sprintf("rolled back from %s to %s (gate verdict %s)", from, box.Version, v)
			detail := "gate verdict " + v
			if note := dataRestoreNote(e.Cfg, box.Version, from); note != "" {
				st.LastResult += "; " + note
				detail += "; " + note
			}
			st.addHistory(HistoryEntry{At: now, From: box.Version, To: from, Result: heartbeat.UpdateRolledBack, Detail: detail})
		}
		e.Log.Info("update verdict", "state", st.State, "detail", st.LastResult)
	case prev != "" && prev != box.Version && bad.OwnerRolledBack(prev):
		// The owner approved going back (P-16): the host marked the other slot active and rebooted. The
		// status still says "committed <prev>", so record the go-back like the gate's own rollback.
		st.State, st.TargetVersion, st.FromVersion = heartbeat.UpdateRolledBack, prev, box.Version
		st.PreviousVersion, st.PreviousData = "", "" // the other slot holds the version the owner turned away
		st.LastResult = fmt.Sprintf("went back from %s to %s (owner request)", prev, box.Version)
		detail := "owner rollback"
		if note := dataRestoreNote(e.Cfg, box.Version, prev); note != "" { // the owner asked for the data too
			st.LastResult += "; " + note
			detail += "; " + note
		}
		st.addHistory(HistoryEntry{At: now, From: prev, To: box.Version, Result: heartbeat.UpdateRolledBack, Detail: detail})
		e.Log.Info("owner rollback", "from", prev, "to", box.Version)
	case st.State == heartbeat.UpdateDownloading || st.State == heartbeat.UpdateInstalling:
		st.State, st.LastResult = heartbeat.UpdateError, "interrupted while "+st.State+" "+st.TargetVersion
		st.addHistory(HistoryEntry{At: now, From: box.Version, To: st.TargetVersion, Result: heartbeat.UpdateError, Detail: "interrupted"})
	}
}

func (e *Engine) install(ctx context.Context, st *Status, srcs []source, idx *Index, t *Target, from string) error {
	to := t.Meta.Version
	st.State, st.TargetVersion, st.FromVersion, st.Warnings, st.Snapshot = heartbeat.UpdateDownloading, to, from, nil, ""
	st.LocalSnapshot, st.LocalSnapshotSkipped = "", ""
	st.PreviousVersion, st.PreviousData = "", "" // the install is about to overwrite the other slot
	st.EngineInstalled = ""
	st.LastResult = "downloading " + to
	if err := st.Save(e.Cfg); err != nil {
		return err
	}
	// The index came from srcs[0]; if its bundle download fails, the next
	// mirrors are tried. The bundle is checked against the signed length and
	// hashes whoever served it.
	var bundle string
	var derrs []error
	for _, src := range srcs {
		if src.cfg == nil {
			continue
		}
		url := downloadURL(src.cfg, idx, t)
		e.Log.Info("downloading", "target", t.Path, "url", url, "bytes", t.Length, "mirror", src.name)
		b, err := download(ctx, src.hc, url, e.Cfg.DownloadDir, t, e.Free)
		if err != nil {
			e.Log.Warn("download failed", "mirror", src.name, "err", err)
			derrs = append(derrs, fmt.Errorf("mirror %s: %w", src.name, err))
			if ctx.Err() != nil {
				break
			}
			continue
		}
		bundle, st.Mirror = b, src.name
		if src.mirror != "" {
			st.Warnings = append(st.Warnings, "installed from mirror "+src.mirror+" (metadata freshness grace "+src.cfg.OfflineGrace.String()+")")
		}
		break
	}
	if bundle == "" {
		return e.fail(st, from, "download: "+errors.Join(derrs...).Error())
	}
	st.State, st.LastResult = heartbeat.UpdateInstalling, "installing "+to
	if err := st.Save(e.Cfg); err != nil {
		return err
	}

	// Pre-update snapshot of /data (B4.2, D-B7.5).
	id, snapshotErr := "", errNoBackupDestination
	if e.Snapshotter != nil {
		id, snapshotErr = e.Snapshotter.Snapshot(ctx, from, to)
	}
	if errors.Is(snapshotErr, errNoBackupDestination) && !e.Cfg.RequireSnapshot {
		st.Snapshot = "none"
		st.Warnings = append(st.Warnings, noBackupDestinationWarning)
	} else if snapshotErr != nil {
		return e.fail(st, from, "pre-update snapshot: "+snapshotErr.Error())
	} else {
		st.Snapshot = id
	}
	// The local btrfs snapshot comes last, right before RAUC writes the slot: it
	// is what the boot after an automatic rollback puts back (internal/datasnap).
	if err := e.localSnapshot(ctx, st, from, to); err != nil {
		return e.fail(st, from, err.Error())
	}
	for _, w := range st.Warnings {
		e.Log.Warn(w)
	}
	e.Log.Info("installing", "bundle", bundle, "snapshot", st.Snapshot, "local_snapshot", st.LocalSnapshot)
	if err := e.Installer.Install(ctx, bundle); err != nil {
		// RAUC's pre-install handler writes the trial marker before it writes
		// any slot. If the write then failed, the marker is a lie: left in
		// place the next cycle would report "reboot pending", reboot the box
		// and let the gate mark a release image-bad that never installed.
		msg := err.Error()
		if cerr := e.clearTrialMarker(to); cerr != nil {
			msg += "; could not clear the trial marker: " + cerr.Error()
		}
		return e.fail(st, from, msg)
	}
	_ = os.Remove(bundle) // RAUC wrote it into the slot; free /data
	st.State, st.LastResult = heartbeat.UpdatePendingReboot, "installed "+to+", reboot pending"
	st.EngineInstalled = to // RAUC returned: this engine's own install is complete
	return st.Save(e.Cfg)
}

// clearTrialMarker removes the gate's trial marker and its ESP copy when
// they name version to (the install that just failed). A marker naming any
// other version is not ours and stays.
func (e *Engine) clearTrialMarker(to string) error {
	var errs []error
	for _, p := range []string{filepath.Join(e.Cfg.GateDir, "pending"), e.Cfg.ESPMarker} {
		if p == "" {
			continue
		}
		b, err := os.ReadFile(p)
		if err != nil {
			if !errors.Is(err, os.ErrNotExist) {
				errs = append(errs, err)
			}
			continue
		}
		if f := strings.Fields(string(b)); len(f) > 1 && f[1] == to {
			if err := os.Remove(p); err != nil && !errors.Is(err, os.ErrNotExist) {
				errs = append(errs, err)
			} else {
				e.Log.Warn("install failed: removed the trial marker so the box does not reboot into a trial that never started", "marker", p)
			}
		}
	}
	return errors.Join(errs...)
}

// maybeReboot reboots at a safe point: an explicit apply reboots now (unless
// --no-reboot); the daemon never once the owner turned updates off (the switch
// may come after the install, REL-02), and otherwise only inside the window; never while the reboot inhibit file exists (mission-safe
// reboot, BD-09).
func (e *Engine) maybeReboot(ctx context.Context, st *Status, mode Mode, noReboot bool) bool {
	switch {
	case mode == ModeApply && noReboot:
		return false
	}
	// The trial marker is written by RAUC's pre-install handler, before the copy
	// (os/rauc/handlers/rauc-pre-install), so "marker present" also means "an install
	// may still be running". Rebooting then cuts the copy and the gate marks the slot
	// bad. Never reboot while RAUC says it is installing, in any mode.
	own := st.EngineInstalled != "" && st.EngineInstalled == st.TargetVersion
	if op, err := e.raucOperation(ctx); err != nil || op != "idle" {
		if err == nil || !own { // our own install finished under the lock; anyone else's must be proven done
			why := "RAUC is still installing"
			if err != nil {
				why = "cannot ask RAUC whether an install is running: " + err.Error()
			}
			st.LastResult = "installed " + st.TargetVersion + ", reboot deferred: " + why
			e.Log.Info("reboot deferred: RAUC busy or unknown", "operation", op, "err", err)
			return false
		}
		e.Log.Warn("cannot ask RAUC its operation; this engine's own install finished", "err", err)
	}
	if mode == ModeScheduled && !own {
		// Installed by something else (CI, `rauc install` by hand, a USB or hub
		// install): whoever installed it reboots, or the owner does. The daemon only
		// reboots for an install it made itself.
		st.LastResult = "installed " + st.TargetVersion + " outside the update service, reboot waits for the owner" +
			" (run `onemind update apply` to restart into it)"
		e.Log.Info("reboot waits for the owner: the pending install was not made by this engine", "target", st.TargetVersion)
		return false
	}
	policy, window := e.settings(st)
	if mode == ModeScheduled && (policy == PolicyOff || (!e.followUntil.IsZero() && policy != PolicyAuto)) {
		st.LastResult = "installed " + st.TargetVersion + ", reboot waits for the owner: policy " + string(policy) +
			" (run `onemind update apply` to restart into it)"
		e.Log.Info("reboot waits for the owner", "policy", policy)
		return false
	}
	if mode == ModeScheduled && !window.Contains(e.Now()) {
		e.Log.Info("reboot waits for the maintenance window", "window", window.String())
		return false
	}
	if _, err := os.Stat(e.Cfg.RebootInhibitFile); err == nil {
		st.LastResult = "installed " + st.TargetVersion + ", reboot deferred: " + e.Cfg.RebootInhibitFile + " present"
		e.Log.Info("reboot deferred", "inhibit", e.Cfg.RebootInhibitFile)
		return false
	}
	e.refreshLocalSnapshot(ctx, st)
	st.LastResult = "rebooting into " + st.TargetVersion
	if err := st.Save(e.Cfg); err != nil {
		e.Log.Warn("save status", "err", err)
	}
	e.Log.Info("rebooting", "target", st.TargetVersion)
	if err := e.Rebooter.Reboot(ctx); err != nil {
		st.LastResult = "installed " + st.TargetVersion + ", reboot failed: " + err.Error()
		e.Log.Error("reboot failed", "err", err)
		return false
	}
	return true
}

func (e *Engine) fail(st *Status, from, msg string) error {
	st.State, st.LastResult = heartbeat.UpdateError, msg
	if st.TargetVersion != "" {
		st.addHistory(HistoryEntry{At: e.Now().UTC().Format(time.RFC3339), From: from, To: st.TargetVersion,
			Result: heartbeat.UpdateError, Detail: msg})
	}
	e.Log.Error("update failed", "err", msg)
	return errors.Join(errors.New(msg), st.Save(e.Cfg))
}

// settings returns the policy and window in force (the owner's file over the
// image's update.conf, owner.go) and records them in the status. A bad owner
// file is logged and the image's settings apply.
func (e *Engine) settings(st *Status) (Policy, Window) {
	p, w, src, err := e.Cfg.Effective()
	if err != nil {
		e.Log.Warn("owner update settings unreadable; the image's settings apply", "err", err)
	}
	st.Policy, st.Window, st.SettingsSource = string(p), w.String(), src
	if !e.followUntil.IsZero() {
		if err != nil || !e.Now().Before(e.followUntil) {
			return PolicyOff, w
		}
		if src == SourceImage && p == PolicyNotify {
			return PolicyAuto, Window{Any: true}
		}
	}
	return p, w
}

// Daemon runs scheduled cycles until ctx ends: one at start (which also
// reports the verdict of the update that may have just booted), then every
// CheckInterval with up to 10% jitter so a fleet does not hit the channel at once.
func (e *Engine) Daemon(ctx context.Context, mode Mode) {
	for {
		if _, err := e.Run(ctx, mode, false); err != nil {
			e.Log.Warn("update cycle", "err", err)
		}
		d := e.Cfg.CheckInterval + time.Duration(rand.Int64N(int64(e.Cfg.CheckInterval/10)+1))
		select {
		case <-ctx.Done():
			return
		case <-time.After(d):
		}
	}
}

// raucOperation asks the engine's RAUC hook, idle when none is wired.
func (e *Engine) raucOperation(ctx context.Context) (string, error) {
	if e.RAUCOperation == nil {
		return "idle", nil
	}
	return e.RAUCOperation(ctx)
}
