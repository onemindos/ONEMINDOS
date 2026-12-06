// SPDX-License-Identifier: Apache-2.0

package main

import (
	"context"
	"flag"
	"fmt"
	"os"
	"os/signal"
	"syscall"

	"github.com/onemindos/onemindos/internal/datasnap"
)

const dataSnapshotUsage = `usage:
  onemindd data-snapshot take [--state-dir DIR] [--top DIR]   (onemind-data-snapshot.service: the snapshot before an update)
  onemindd data-snapshot boot [--os-release FILE] [--top DIR] (onemind-data-rollback.service: early boot, before /data is mounted)
`

// runDataSnapshot is `onemindd data-snapshot`: the local btrfs snapshot of the
// data subvolume before an OS update and its restore after an automatic
// rollback (internal/datasnap). Each mode runs in its own unit, the only ones
// with CAP_SYS_ADMIN for this; the update engine itself has none.
func runDataSnapshot(args []string) int {
	if len(args) == 0 {
		fmt.Fprint(os.Stderr, dataSnapshotUsage)
		return 2
	}
	fs := flag.NewFlagSet("onemindd data-snapshot "+args[0], flag.ContinueOnError)
	stateDir := fs.String("state-dir", "/data/onemind/update", "the update engine's state directory (request and result)")
	osRelease := fs.String("os-release", "/usr/lib/os-release", "where the booted ONEMIND_VERSION is read")
	top := fs.String("top", "/run/onemind-data-snapshot/top", "where the btrfs top level is mounted (in the unit's own mount namespace)")
	device := fs.String("device", datasnap.DefaultDevice, "the data partition")
	if err := fs.Parse(args[1:]); err != nil {
		return 2
	}
	log := newLogger()
	m := datasnap.New(*top, log)
	m.Device = *device
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()
	switch args[0] {
	case "take":
		m.Wait = 0 // /data is mounted: the partition is there or this is no image
		req, err := datasnap.ReadRequest(*stateDir)
		if err != nil {
			log.Error("no snapshot request", "err", err)
			return 1
		}
		res, err := m.Take(ctx, req.From, req.To, req.Keep)
		out := datasnap.Result{From: req.From, To: req.To, Snapshot: res.Snapshot, Skipped: res.Skipped, Pruned: res.Pruned}
		if err != nil {
			out.Error = err.Error()
		}
		if werr := datasnap.WriteResult(*stateDir, out); werr != nil {
			log.Error("cannot write the snapshot result", "err", werr)
			return 1
		}
		switch {
		case err != nil:
			log.Error("local data snapshot failed", "from", req.From, "to", req.To, "err", err)
			return 1
		case res.Skipped != "":
			log.Warn("no local data snapshot", "from", req.From, "to", req.To, "why", res.Skipped)
		default:
			log.Info("local data snapshot taken", "from", req.From, "to", req.To, "snapshot", res.Snapshot, "pruned", res.Pruned)
		}
		return 0
	case "boot":
		booted, err := datasnap.BootedVersion(*osRelease)
		if err != nil {
			fmt.Println("ONEMIND-DATA-ROLLBACK: skipped: " + err.Error())
			return 0
		}
		res, err := m.Boot(ctx, booted)
		// The console line is what the QEMU battery (CRITERIA.md T4d) and a person at the screen read.
		line := "ONEMIND-DATA-ROLLBACK: " + res.Action
		if res.Detail != "" {
			line += ": " + res.Detail
		}
		if err != nil {
			line += " (error: " + err.Error() + ")"
		}
		fmt.Println(line)
		if err != nil {
			return 1
		}
		return 0
	}
	fmt.Fprint(os.Stderr, dataSnapshotUsage)
	return 2
}
