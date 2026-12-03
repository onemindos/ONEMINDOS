// SPDX-License-Identifier: Apache-2.0

package main

import (
	"context"
	"errors"
	"flag"
	"fmt"
	"os"
	"os/signal"
	"syscall"

	"github.com/onemindos/onemindos/internal/backup"
)

func main() { os.Exit(run(os.Args[1:])) }

func run(args []string) int {
	fs := flag.NewFlagSet("onemind-box-recovery", flag.ContinueOnError)
	defaultConf := os.Getenv("ONEMIND_BACKUP_CONF")
	if defaultConf == "" {
		defaultConf = "/etc/onemind/backup-agent.json"
	}
	conf := fs.String("config", defaultConf, "backup agent config")
	mount := fs.String("usb-mount", "", "absolute mount point of the backup USB disk")
	box := fs.String("box", "", "old box ID from the recovery kit")
	run := fs.String("run", "", "complete backup run ID")
	staging := fs.String("staging", "", "existing directory for a private recovery staging tree")
	confirm := fs.String("confirm", "", "repeat the source box ID to apply an exact restore on a clean Debian developer hub")
	rollback := fs.Bool("rollback", false, "return to the clean installation after an interrupted restore")
	if err := fs.Parse(args); err != nil {
		if errors.Is(err, flag.ErrHelp) {
			return 0
		}
		return 2
	}
	if fs.NArg() != 0 || (!*rollback && (*mount == "" || *box == "" || *run == "" || *staging == "")) ||
		(*confirm != "" && *confirm != *box) {
		fmt.Fprintln(os.Stderr, "provide --usb-mount, --box, --run and --staging; read the recovery key from standard input")
		return 2
	}
	if os.Geteuid() != 0 {
		fmt.Fprintln(os.Stderr, "backup recovery must be started by the owner from the root console")
		return 2
	}
	ctx, cancel := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer cancel()
	if *rollback {
		if err := backup.RollbackExactInstall(ctx); err != nil {
			fmt.Fprintln(os.Stderr, err)
			return 1
		}
		return 0
	}
	cfg, err := backup.LoadConfig(*conf)
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		return 1
	}
	dir, err := backup.RecoverExactUSB(ctx, cfg, *mount, *box, *run, os.Stdin, *staging, *confirm != "")
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		return 1
	}
	fmt.Println(dir)
	return 0
}
