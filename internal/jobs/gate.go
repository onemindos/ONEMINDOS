// SPDX-License-Identifier: Apache-2.0

package jobs

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"log/slog"
	"sync"
	"time"

	"github.com/nats-io/nats.go"

	"github.com/onemindos/onemindos/internal/backup"
)

// Gate is the stop and revoke check of a machine's job listeners (the
// update, image.fetch and node backup listeners in onemindd), set as their
// verifiers' Admit. Before every verified job it reads this machine's newest
// snapshot from the hub (PolicyGetSubject), keeps it on disk when it verifies
// and is newer, and checks the job against the newest one held. While the hub
// cannot be reached, the snapshot on disk still holds: a stop or a revoked key
// keeps refusing jobs offline and after a power cut. A job that actuates
// something is refused when the snapshot cannot be read fresh
// (policy_unreachable) or when the machine holds none that verifies
// (no_policy). The snapshot only ever adds a "no".
type Gate struct {
	NC      *nats.Conn // the local bus; nil means the snapshot on disk only
	NodeID  string
	Store   *PolicyStore
	Log     *slog.Logger
	Timeout time.Duration // per hub read; default 3 s

	mu      sync.Mutex
	lastErr string
}

// Admit is backup.JobVerifier.Admit: "" and nil when j may run, or the refusal code.
func (g *Gate) Admit(j backup.Job) (string, error) {
	fresh := g.refresh()
	if fresh != nil && Actuates(j.Kind) {
		return "policy_unreachable", fmt.Errorf("the stop snapshot could not be read right before an actuating job: %w", fresh)
	}
	if fresh != nil {
		g.log().Warn("policy snapshot not readable from the hub; enforcing the one on disk", "err", fresh)
	}
	g.warnUnverified()
	if code := g.Store.Current().Check(j); code != "" {
		return code, fmt.Errorf("refused by node-%s's stop and revoke snapshot", g.NodeID)
	}
	return "", nil
}

// refresh reads this machine's newest snapshot from the hub and keeps it when it verifies and is
// newer. A refused snapshot is logged and leaves the one held; "no snapshot yet" (404) is not an error.
func (g *Gate) refresh() error {
	if g.NC == nil {
		return errors.New("no connection to the local bus")
	}
	timeout := g.Timeout
	if timeout <= 0 {
		timeout = 3 * time.Second
	}
	ctx, cancel := context.WithTimeout(context.Background(), timeout)
	defer cancel()
	msg, err := g.NC.RequestWithContext(ctx, PolicyGetSubject(g.NodeID), nil)
	if err != nil {
		return err
	}
	switch st := msg.Header.Get("Status"); st {
	case "":
	case "404":
		return nil
	default:
		return fmt.Errorf("hub status %s %s", st, msg.Header.Get("Description"))
	}
	changed, err := g.Store.Apply(msg.Data)
	switch {
	case err != nil:
		g.log().Warn("policy snapshot refused", "err", err)
	case changed:
		p := g.Store.Current()
		g.log().Info("policy snapshot applied", "epoch", p.Epoch, "motion_lockout", p.Stop.MotionLockout, "agents_stopped", p.Stop.Agents)
	}
	return nil
}

// warnUnverified says loudly, once per cause, that the snapshot on disk does not verify: actuating
// jobs are refused (no_policy) until the hub sends a new one.
func (g *Gate) warnUnverified() {
	if g.Store.Current() != nil {
		return
	}
	msg := ""
	if err := g.Store.LoadError(); err != nil {
		msg = err.Error()
	}
	g.mu.Lock()
	first := msg != "" && msg != g.lastErr
	g.lastErr = msg
	g.mu.Unlock()
	if first {
		g.log().Error("the stop snapshot this machine keeps does not verify; actuating jobs are refused until the hub sends a new one", "err", msg)
	}
}

func (g *Gate) log() *slog.Logger {
	if g.Log != nil {
		return g.Log
	}
	return slog.Default()
}

// ReportRefusal publishes a failed result for a job that verified but the snapshot refused (err from
// backup.JobVerifier.Verify with Verified set), with the refusal code as the reason, so the gateway
// sees why it did not run. It reports whether err was such a refusal.
func ReportRefusal(nc *nats.Conn, nodeID string, j backup.Job, err error) bool {
	var refusal *backup.JobError
	if !errors.As(err, &refusal) || !refusal.Verified || j.ID == "" {
		return false
	}
	body, _ := json.Marshal(map[string]string{"job_id": j.ID, "state": "failed",
		"summary": "Refused by node-" + nodeID + "'s stop and revoke snapshot", "reason": refusal.Code})
	_ = nc.Publish("onemind.node."+nodeID+".jobresult."+j.ID, body)
	return true
}
