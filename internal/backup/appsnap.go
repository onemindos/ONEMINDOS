// SPDX-License-Identifier: Apache-2.0

package backup

import (
	"context"
	"errors"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"regexp"
)

// Rolling back one app (app.rollback, the gateway's appstore/releases.py) can bring back the app's data as
// it was just before its last update. Before an update the gateway stops the app and asks for a local
// snapshot of each of its volumes; a rollback that the owner approved "with data" stops the app, keeps the
// current data as one more snapshot and copies the pre-update snapshot back in place.
//
// The snapshots stay on the box and on the same disk as the volume, next to it:
//
//	<storage root>/.onemind-rollback/<app id>/<tag>/<volume>_<namespace>_<claim>
//
// k3s's local-path provisioner makes each volume a plain folder, not a btrfs subvolume, so the snapshot is
// a copy-on-write clone of that folder (`cp -a --reflink=always`): the copy shares every block with the
// volume and costs disk space only for what the app changes afterwards. That needs btrfs (the OneMind data
// disk). On any other file system the probe says so and the gateway records that data rollback is not
// available for that app, instead of making a slow full copy.
//
// These are signed jobs like every other agent job: a process on the box that reaches the loopback port
// still cannot move an app's data.
const (
	KindVolumesProbe    = "backup.volumes.probe"    // can this app's volumes be snapshotted here?
	KindVolumesSnapshot = "backup.volumes.snapshot" // clone each volume into <tag>
	KindVolumesRestore  = "backup.volumes.restore"  // keep the current data as <keep_tag>, then clone <tag> back
	KindVolumesForget   = "backup.volumes.forget"   // delete snapshots (retention, or the app's data was deleted)
)

const appSnapDir = ".onemind-rollback"

var (
	snapTagRe = regexp.MustCompile(`^[a-z0-9][a-z0-9-]{0,62}$`)
	snapAppRe = regexp.MustCompile(`^[a-z0-9]([-a-z0-9]{0,57}[a-z0-9])?$`)
)

// VolumeSnapRequest is the params of every backup.volumes.* job.
type VolumeSnapRequest struct {
	AppID   string      `json:"app_id"`
	Volumes []VolumeRef `json:"volumes,omitempty"`
	Tag     string      `json:"tag,omitempty"`      // snapshot: the new snapshot; restore: the one to bring back
	KeepTag string      `json:"keep_tag,omitempty"` // restore: where the data that is replaced is kept
	Tags    []string    `json:"tags,omitempty"`     // forget: these snapshots
	All     bool        `json:"all,omitempty"`      // forget: every snapshot of the app
}

// VolumeSnapItem is one volume in a reply.
type VolumeSnapItem struct {
	Namespace string `json:"namespace"`
	Claim     string `json:"claim"`
	Volume    string `json:"volume"`
	Available bool   `json:"available"`
	Reason    string `json:"reason,omitempty"`
}

// VolumeSnapResult answers a probe, snapshot or restore. Available false is an answer, not an error: the
// gateway shows Reason to the owner ("the data disk is ext4 ...").
type VolumeSnapResult struct {
	Available bool             `json:"available"`
	Reason    string           `json:"reason,omitempty"`
	Volumes   []VolumeSnapItem `json:"volumes"`
	Forgotten int              `json:"forgotten,omitempty"`
}

func (r VolumeSnapRequest) validate(kind string) error {
	if !snapAppRe.MatchString(r.AppID) {
		return fmt.Errorf("app_id %q is not an app id", r.AppID)
	}
	for _, v := range r.Volumes {
		if err := v.validate(); err != nil {
			return err
		}
	}
	need := map[string][]string{KindVolumesSnapshot: {r.Tag}, KindVolumesRestore: {r.Tag, r.KeepTag}}[kind]
	for _, t := range append(need, r.Tags...) {
		if !snapTagRe.MatchString(t) {
			return fmt.Errorf("snapshot tag %q must be lowercase letters, digits and dashes", t)
		}
	}
	if kind == KindVolumesRestore && r.Tag == r.KeepTag {
		return errors.New("tag and keep_tag must differ")
	}
	if kind == KindVolumesForget && !r.All && len(r.Tags) == 0 {
		return errors.New("forget needs tags or all")
	}
	if (kind == KindVolumesSnapshot || kind == KindVolumesRestore) && len(r.Volumes) == 0 {
		return errors.New("no volumes given")
	}
	return nil
}

// cowCheck says whether path is on a file system that clones folders without copying data. It is a
// variable so tests on any OS can stand in for btrfs.
var cowCheck = cowFileSystem

// reflinkCopy clones src (a folder) to dst, which must not exist: owners, modes, times, links and
// extended attributes are kept, and every data block is shared. A variable for tests (BSD cp has no
// --reflink).
var reflinkCopy = func(ctx context.Context, src, dst string) error {
	out, err := exec.CommandContext(ctx, "cp", "-a", "--reflink=always", "--", src, dst).CombinedOutput()
	if err != nil {
		why := lastLine(out)
		if why == "" {
			why = err.Error()
		}
		return fmt.Errorf("copy-on-write clone failed: %s", why)
	}
	return nil
}

// snapPlace is one volume's live folder and its snapshot folder for a tag.
type snapPlace struct {
	ref  VolumeRef
	cur  string
	root string
}

func (p snapPlace) at(appID, tag string) string {
	return filepath.Join(p.root, appSnapDir, appID, tag, filepath.Base(p.cur))
}

// places resolves every volume to its live folder and checks it can be cloned. The first problem makes the
// whole app unavailable: half the app's data rolled back is worse than none.
func (a *Agent) places(req VolumeSnapRequest) ([]snapPlace, VolumeSnapResult) {
	res := VolumeSnapResult{Available: true, Volumes: []VolumeSnapItem{}}
	if len(req.Volumes) == 0 {
		res.Available, res.Reason = false, "the app has no data volumes"
		return nil, res
	}
	roots := a.conf().StorageRoots
	var out []snapPlace
	for _, v := range req.Volumes {
		item := VolumeSnapItem{Namespace: v.Namespace, Claim: v.Claim, Volume: v.Volume, Available: true}
		cur := volumeDir(roots, v)
		fi, err := os.Lstat(cur)
		switch {
		case err != nil:
			item.Available, item.Reason = false, "the volume is not on this machine"
		case !fi.Mode().IsDir():
			item.Available, item.Reason = false, "the volume folder is not a plain folder"
		default:
			if ok, why, err := cowCheck(cur); err != nil {
				item.Available, item.Reason = false, "the volume's file system could not be read: "+err.Error()
			} else if !ok {
				item.Available, item.Reason = false, why
			}
		}
		if !item.Available && res.Available {
			res.Available, res.Reason = false, fmt.Sprintf("volume %s: %s", v.Claim, item.Reason)
		}
		res.Volumes = append(res.Volumes, item)
		out = append(out, snapPlace{ref: v, cur: cur, root: filepath.Dir(cur)})
	}
	return out, res
}

// ProbeVolumes answers whether each volume of the app can take a local snapshot. It changes nothing.
func (a *Agent) ProbeVolumes(req VolumeSnapRequest) VolumeSnapResult {
	_, res := a.places(req)
	return res
}

// mkSnapParent makes <root>/.onemind-rollback/<app>/<tag> (0700), refusing a symlink anywhere on the way.
func mkSnapParent(root, appID, tag string) (string, error) {
	dir := root
	for _, part := range []string{appSnapDir, appID, tag} {
		dir = filepath.Join(dir, part)
		if err := os.Mkdir(dir, 0o700); err != nil && !errors.Is(err, os.ErrExist) {
			return "", err
		}
		fi, err := os.Lstat(dir)
		if err != nil {
			return "", err
		}
		if !fi.Mode().IsDir() {
			return "", fmt.Errorf("%s is not a plain folder", dir)
		}
	}
	return dir, nil
}

// SnapshotVolumes clones every volume of the app into tag. The gateway stops the app first, so the clone
// is of files nobody is writing. A failure removes what this call made and changes nothing else.
func (a *Agent) SnapshotVolumes(ctx context.Context, req VolumeSnapRequest) (VolumeSnapResult, error) {
	places, res := a.places(req)
	if !res.Available {
		return res, nil
	}
	var made []string
	undo := func() {
		for _, m := range made {
			_ = os.RemoveAll(m)
		}
	}
	for _, p := range places {
		if _, err := mkSnapParent(p.root, req.AppID, req.Tag); err != nil {
			undo()
			return res, fmt.Errorf("volume %s: %w", p.ref.Claim, err)
		}
		dst := p.at(req.AppID, req.Tag)
		if _, err := os.Lstat(dst); err == nil {
			undo()
			return res, fmt.Errorf("volume %s: snapshot %s exists already", p.ref.Claim, req.Tag)
		}
		if err := reflinkCopy(ctx, p.cur, dst); err != nil {
			_ = os.RemoveAll(dst)
			undo()
			return res, fmt.Errorf("volume %s: %w", p.ref.Claim, err)
		}
		made = append(made, dst)
	}
	return res, nil
}

// RestoreVolumes brings the data of snapshot tag back into each live volume folder. The current data is
// moved aside first, as snapshot keep_tag, so nothing is lost: the owner can roll forward to it later.
// The gateway has stopped the app. A failure puts every folder back as it was.
func (a *Agent) RestoreVolumes(ctx context.Context, req VolumeSnapRequest) (VolumeSnapResult, error) {
	places, res := a.places(req)
	if !res.Available {
		return res, nil
	}
	type moved struct{ cur, kept string }
	var done []moved
	undo := func() {
		for i := len(done) - 1; i >= 0; i-- {
			_ = os.RemoveAll(done[i].cur)
			_ = os.Rename(done[i].kept, done[i].cur)
		}
	}
	for _, p := range places {
		src := p.at(req.AppID, req.Tag)
		if fi, err := os.Lstat(src); err != nil || !fi.Mode().IsDir() {
			undo()
			return res, fmt.Errorf("volume %s: snapshot %s is not on this machine", p.ref.Claim, req.Tag)
		}
	}
	for _, p := range places {
		if _, err := mkSnapParent(p.root, req.AppID, req.KeepTag); err != nil {
			undo()
			return res, fmt.Errorf("volume %s: %w", p.ref.Claim, err)
		}
		kept := p.at(req.AppID, req.KeepTag)
		if _, err := os.Lstat(kept); err == nil {
			undo()
			return res, fmt.Errorf("volume %s: snapshot %s exists already", p.ref.Claim, req.KeepTag)
		}
		// Same disk, same root: an atomic rename, so the live folder is either the old data or absent.
		if err := os.Rename(p.cur, kept); err != nil {
			undo()
			return res, fmt.Errorf("volume %s: keep the current data: %w", p.ref.Claim, err)
		}
		done = append(done, moved{cur: p.cur, kept: kept})
		if err := reflinkCopy(ctx, p.at(req.AppID, req.Tag), p.cur); err != nil {
			undo()
			return res, fmt.Errorf("volume %s: %w", p.ref.Claim, err)
		}
	}
	return res, nil
}

// ForgetVolumes deletes snapshots of the app on every storage root: the listed tags, or all of them.
func (a *Agent) ForgetVolumes(req VolumeSnapRequest) (VolumeSnapResult, error) {
	res := VolumeSnapResult{Available: true, Volumes: []VolumeSnapItem{}}
	for _, root := range a.conf().StorageRoots {
		base := filepath.Join(root, appSnapDir, req.AppID)
		if fi, err := os.Lstat(base); err != nil || !fi.Mode().IsDir() {
			continue
		}
		targets := []string{base}
		if !req.All {
			targets = nil
			for _, t := range req.Tags {
				targets = append(targets, filepath.Join(base, t))
			}
		}
		for _, t := range targets {
			if _, err := os.Lstat(t); err != nil {
				continue
			}
			if err := os.RemoveAll(t); err != nil {
				return res, err
			}
			res.Forgotten++
		}
	}
	return res, nil
}

// runVolumesJob runs one backup.volumes.* job. Snapshot, restore and forget hold the agent's lock, so they
// never run beside a backup that reads the same folders.
func (a *Agent) runVolumesJob(ctx context.Context, j Job) (any, error) {
	var p VolumeSnapRequest
	if err := decodeParams(j.Params, &p); err != nil {
		return nil, err
	}
	if err := p.validate(j.Kind); err != nil {
		return nil, badParams{err}
	}
	if j.Kind == KindVolumesProbe {
		return a.ProbeVolumes(p), nil
	}
	if j.ActionID == "" {
		return nil, badParams{fmt.Errorf("%s needs an approved action", j.Kind)}
	}
	if err := a.acquire(ctx, "volumes:"+p.AppID); err != nil {
		return nil, err
	}
	defer a.release()
	switch j.Kind {
	case KindVolumesSnapshot:
		return a.SnapshotVolumes(ctx, p)
	case KindVolumesRestore:
		return a.RestoreVolumes(ctx, p)
	default:
		return a.ForgetVolumes(p)
	}
}
