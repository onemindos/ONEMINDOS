// SPDX-License-Identifier: Apache-2.0

// Package nodebackup carries the gateway's signed backup.run jobs for apps that run on this machine to
// this machine's own backup agent (Market 3.0 task 10, MARKET-3.md section 8).
//
// An app's data stays on the machine that runs it, so the hub's agent cannot read it. The gateway signs a
// onemind.job/v2 backup.run job (its one job key, addressed to this machine; D-029) naming only this machine's apps and publishes it to
// onemind.node.<node_id>.job.backup.run. This listener verifies the envelope (signature, expiry, replay) and
// accepts only a run for app units, with volumes and no host paths: a worker is never asked for its system or
// k3s units this way. It then hands the exact signed bytes to the agent's loopback API, which verifies them a
// second time and runs restic. Where the run goes (the backup destination) is the agent's own configuration.
package nodebackup

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"log/slog"
	"net/http"
	"strings"
	"time"

	"github.com/nats-io/nats.go"

	"github.com/onemindos/onemindos/internal/backup"
	"github.com/onemindos/onemindos/internal/heartbeat"
	"github.com/onemindos/onemindos/internal/jobs"
)

// Kind is the job kind and the end of the subject onemind.node.<node_id>.job.backup.run.
const Kind = backup.KindRun

const maxApps = 64

// Params is what a worker accepts: no other field of backup.run.
type Params struct {
	Reason string            `json:"reason"`
	RunID  string            `json:"run_id"`
	Apps   []json.RawMessage `json:"apps"`
	Units  []string          `json:"units"`
}

// Decode checks a verified job: an app-only backup.run.
func Decode(j backup.Job) (Params, error) {
	var p Params
	d := json.NewDecoder(bytes.NewReader(j.Params))
	d.DisallowUnknownFields()
	if err := d.Decode(&p); err != nil {
		return Params{}, fmt.Errorf("params: %w", err)
	}
	switch {
	case j.Kind != Kind:
		return Params{}, errors.New("not a backup.run job")
	case len(p.Apps) == 0 || len(p.Apps) > maxApps:
		return Params{}, fmt.Errorf("a job names 1 to %d apps, not %d", maxApps, len(p.Apps))
	case len(p.Units) == 0:
		return Params{}, errors.New("units must name the apps to back up")
	}
	for _, u := range p.Units {
		if !strings.HasPrefix(u, "app:") {
			return Params{}, fmt.Errorf("unit %q is not an app unit; a machine's system units are not run by a job from the hub", u)
		}
	}
	return p, nil
}

// Forwarder hands the signed envelope to the local agent and returns the job's state (succeeded or failed).
type Forwarder func(ctx context.Context, body []byte) (state string, err error)

// Loopback posts to the agent's own API, for example http://127.0.0.1:7480.
func Loopback(base string) Forwarder {
	client := &http.Client{Timeout: 12 * time.Hour}
	return func(ctx context.Context, body []byte) (string, error) {
		req, err := http.NewRequestWithContext(ctx, http.MethodPost, strings.TrimRight(base, "/")+"/api/v1/backup/jobs", bytes.NewReader(body))
		if err != nil {
			return "", err
		}
		req.Header.Set("Content-Type", "application/json")
		resp, err := client.Do(req)
		if err != nil {
			return "", err
		}
		defer resp.Body.Close()
		raw, _ := io.ReadAll(io.LimitReader(resp.Body, 1<<20))
		var out struct{ State, Error string }
		_ = json.Unmarshal(raw, &out)
		if resp.StatusCode != http.StatusOK {
			return "failed", fmt.Errorf("the backup agent answered %d", resp.StatusCode)
		}
		if out.State != "succeeded" {
			return "failed", errors.New(out.Error)
		}
		return "succeeded", nil
	}
}

// Listen serves signed backup.run jobs for nodeID until ctx ends and reports each on
// onemind.node.<node_id>.jobresult.<job_id>.
func Listen(ctx context.Context, nc *nats.Conn, nodeID string, verify *backup.JobVerifier, forward Forwarder, log *slog.Logger) error {
	if err := heartbeat.ValidateNodeID(nodeID); err != nil {
		return err
	}
	base := "onemind.node." + nodeID
	sub, err := nc.SubscribeSync(base + ".job." + Kind)
	if err != nil {
		return err
	}
	defer sub.Unsubscribe()
	for {
		msg, err := sub.NextMsgWithContext(ctx)
		if err != nil {
			return err
		}
		j, err := verify.Verify(msg.Data)
		if err != nil {
			jobs.ReportRefusal(nc, nodeID, j, err) // verified, but the stop and revoke snapshot said no
			log.Warn("refused signed backup.run job", "err", err)
			continue
		}
		report := func(state, summary, reason string) {
			body, _ := json.Marshal(map[string]string{"job_id": j.ID, "state": state, "summary": summary, "reason": reason})
			if err := nc.Publish(base+".jobresult."+j.ID, body); err != nil {
				log.Warn("backup.run result not sent", "job", j.ID, "err", err)
			}
		}
		p, err := Decode(j)
		if err != nil {
			log.Warn("invalid backup.run job", "job", j.ID, "err", err)
			report("failed", "Invalid backup job", "bad_job")
			continue
		}
		report("running", fmt.Sprintf("Backing up %d app(s) on this machine", len(p.Units)), "")
		run, cancel := context.WithDeadline(ctx, j.ExpiresAt.Add(12*time.Hour))
		_, err = forward(run, msg.Data)
		cancel()
		if err != nil {
			log.Warn("backup.run failed", "job", j.ID, "err", err)
			report("failed", "This machine's backup agent could not back up the apps", "run_failed")
			continue
		}
		report("succeeded", fmt.Sprintf("Backed up %d app(s) on this machine", len(p.Units)), "")
	}
}
