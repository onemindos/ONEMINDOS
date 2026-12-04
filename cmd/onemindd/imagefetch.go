// SPDX-License-Identifier: Apache-2.0

package main

import (
	"context"
	"log/slog"
	"os"
	"path/filepath"
	"runtime"
	"time"

	"github.com/nats-io/nats.go"

	"github.com/onemindos/onemindos/internal/backup"
	"github.com/onemindos/onemindos/internal/imagefetch"
	"github.com/onemindos/onemindos/internal/jobs"
)

// k3sBinary is where fetch-k3s.sh installs k3s in the image.
const k3sBinary = "/usr/local/bin/k3s"

// runImageFetch serves signed image.fetch jobs (Market 3.0 task 9) beside the OS update jobs: the same
// privileged job listener (`onemindd update --jobs-only`), the same pinned gateway key, its own
// done-list, and the same rule that jobs arrive only over the local authenticated bus.
func runImageFetch(ctx context.Context, key, stateDir string, gate *jobs.Gate, log *slog.Logger) {
	broker, seed := os.Getenv("ONEMIND_NATS_URL"), os.Getenv("ONEMIND_NATS_NKEY_SEED")
	if broker != "nats://127.0.0.1:4222" || seed == "" {
		return
	}
	opt, err := nats.NkeyOptionFromSeed(seed)
	if err != nil {
		log.Warn("image.fetch jobs off", "err", err)
		return
	}
	nc, err := nats.Connect(broker, opt, nats.Name("onemind-image-fetch"), nats.RetryOnFailedConnect(true),
		nats.MaxReconnects(-1), nats.ReconnectWait(2*time.Second))
	if err != nil {
		log.Warn("image.fetch jobs off", "err", err)
		return
	}
	defer nc.Close()
	verify := gated(backup.NewNodeJobVerifier(os.Getenv("ONEMIND_NODE_ID"), key, filepath.Join(stateDir, "image-jobs.json")), gate)
	err = imagefetch.Listen(ctx, nc, os.Getenv("ONEMIND_NODE_ID"), runtime.GOARCH, verify,
		imagefetch.Crictl(k3sBinary, 15*time.Minute), log)
	if err != nil && ctx.Err() == nil {
		log.Error("image.fetch job listener stopped", "err", err)
	}
}
