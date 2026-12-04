// SPDX-License-Identifier: Apache-2.0

package main

import (
	"context"
	"log/slog"
	"os"
	"path/filepath"
	"time"

	"github.com/nats-io/nats.go"

	"github.com/onemindos/onemindos/internal/backup"
	"github.com/onemindos/onemindos/internal/jobs"
	"github.com/onemindos/onemindos/internal/nodebackup"
)

// runNodeBackup serves signed backup.run jobs (Market 3.0 task 10) in the same privileged job listener as
// the OS update and image.fetch jobs: the same local authenticated bus and pinned gateway key, its own
// done-list. A hub has no use for it: its own agent is run by the gateway directly.
func runNodeBackup(ctx context.Context, key, stateDir string, gate *jobs.Gate, log *slog.Logger) {
	broker, seed := os.Getenv("ONEMIND_NATS_URL"), os.Getenv("ONEMIND_NATS_NKEY_SEED")
	if os.Getenv("ONEMIND_NODE_ROLE") == "hub" || broker != "nats://127.0.0.1:4222" || seed == "" {
		return
	}
	opt, err := nats.NkeyOptionFromSeed(seed)
	if err != nil {
		log.Warn("backup.run jobs off", "err", err)
		return
	}
	nc, err := nats.Connect(broker, opt, nats.Name("onemind-node-backup"), nats.RetryOnFailedConnect(true),
		nats.MaxReconnects(-1), nats.ReconnectWait(2*time.Second))
	if err != nil {
		log.Warn("backup.run jobs off", "err", err)
		return
	}
	defer nc.Close()
	verify := gated(backup.NewNodeJobVerifier(os.Getenv("ONEMIND_NODE_ID"), key, filepath.Join(stateDir, "backup-jobs.json")), gate)
	err = nodebackup.Listen(ctx, nc, os.Getenv("ONEMIND_NODE_ID"), verify, nodebackup.Loopback("http://"+backup.DefaultConfig().Listen), log)
	if err != nil && ctx.Err() == nil {
		log.Error("backup.run job listener stopped", "err", err)
	}
}
