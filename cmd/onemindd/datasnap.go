// SPDX-License-Identifier: Apache-2.0

package main

import (
	"context"
	"flag"
	"fmt"
	"os"
	"os/signal"
	"strings"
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
			toConsoles("ONEMIND-DATA-ROLLBACK: skipped: " + err.Error())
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
		toConsoles(line)
		if err != nil {
			return 1
		}
		return 0
	}
	fmt.Fprint(os.Stderr, dataSnapshotUsage)
	return 2
}

// activeConsoles lists the terminals the kernel console runs on ("tty0 ttyS0"),
// found in consoleDir; consoleFallback is used when none of them takes the
// line. Variables so the tests point them at temporary files.
var (
	activeConsoles  = "/sys/class/tty/console/active"
	consoleDir      = "/dev"
	consoleFallback = "/dev/console"
)

// toConsoles prints one line to stdout (the journal) and writes it to every
// terminal the kernel console runs on, or to /dev/console when none takes it.
// Why not StandardOutput=journal+console alone: this unit runs before
// local-fs.target, while the boot splash (plymouth) has redirected
// /dev/console into its own log, so the line reached neither the serial port
// nor the screen (QEMU battery T4d, train #1785). The terminals themselves are
// not redirected; os/rootfs/layers/base/usr/lib/onemind/data_encrypt.py
// to_consoles does the same. Never blocks (O_NONBLOCK: a serial port nobody
// listens on), never takes a terminal for itself (O_NOCTTY), never fails the
// boot. Returns how many terminals took the line.
func toConsoles(line string) int {
	fmt.Println(line)
	var devs []string
	if b, err := os.ReadFile(activeConsoles); err == nil {
		for _, n := range strings.Fields(string(b)) {
			if n != "" && !strings.ContainsAny(n, "/.") {
				devs = append(devs, consoleDir+"/"+n)
			}
		}
	}
	n := writeTerminals(devs, line)
	if n == 0 {
		n = writeTerminals([]string{consoleFallback}, line)
	}
	return n
}

func writeTerminals(devs []string, line string) int {
	n := 0
	for _, d := range devs {
		// Raw syscalls, not os.OpenFile: a full serial buffer gives up (EAGAIN) instead of parking in Go's poller.
		fd, err := syscall.Open(d, syscall.O_WRONLY|syscall.O_NOCTTY|syscall.O_NONBLOCK|syscall.O_CLOEXEC, 0)
		if err != nil {
			continue
		}
		if _, err := syscall.Write(fd, []byte(line+"\r\n")); err == nil {
			n++
		}
		_ = syscall.Close(fd)
	}
	return n
}
