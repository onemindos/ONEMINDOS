// SPDX-License-Identifier: Apache-2.0

package main

import (
	"log/slog"
	"os"
	"path/filepath"
	"time"

	"github.com/nats-io/nats.go"

	"github.com/onemindos/onemindos/internal/backup"
	"github.com/onemindos/onemindos/internal/jobs"
)

// policyGate is the signed stop and revoke snapshot check (D-029 N7) shared by the job listeners of
// `onemindd update --jobs-only`: one connection to the local bus to read this machine's note, and the
// newest verified note kept in stateDir/policy.json, which keeps refusing jobs while the hub is away.
// Without the local authenticated bus it enforces the note on disk only.
func policyGate(key, stateDir string, log *slog.Logger) *jobs.Gate {
	nodeID := os.Getenv("ONEMIND_NODE_ID")
	g := &jobs.Gate{NodeID: nodeID, Log: log,
		Store: &jobs.PolicyStore{Path: filepath.Join(stateDir, "policy.json"), NodeID: nodeID, PubKeyFile: key}}
	broker, seed := os.Getenv("ONEMIND_NATS_URL"), os.Getenv("ONEMIND_NATS_NKEY_SEED")
	if broker != "nats://127.0.0.1:4222" || seed == "" {
		return g
	}
	opt, err := nats.NkeyOptionFromSeed(seed)
	if err != nil {
		log.Warn("stop snapshot: reading from the hub off; enforcing the one on disk", "err", err)
		return g
	}
	opts := []nats.Option{opt, nats.Name("onemind-job-policy"), nats.RetryOnFailedConnect(true),
		nats.MaxReconnects(-1), nats.ReconnectWait(2 * time.Second)}
	if p := os.Getenv("ONEMIND_NATS_INBOX_PREFIX"); p != "" { // a joined machine's leaf allows only this reply prefix
		opts = append(opts, nats.CustomInboxPrefix(p))
	}
	if g.NC, err = nats.Connect(broker, opts...); err != nil {
		log.Warn("stop snapshot: reading from the hub off; enforcing the one on disk", "err", err)
		g.NC = nil
	}
	return g
}

// gated sets the snapshot check on a listener's verifier.
func gated(v *backup.JobVerifier, g *jobs.Gate) *backup.JobVerifier {
	if g != nil {
		v.Admit = g.Admit
	}
	return v
}
