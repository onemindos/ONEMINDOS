// SPDX-License-Identifier: Apache-2.0

package update

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"log/slog"
	"regexp"
	"time"

	"github.com/nats-io/nats.go"

	"github.com/onemindos/onemindos/internal/backup"
	"github.com/onemindos/onemindos/internal/heartbeat"
	"github.com/onemindos/onemindos/internal/jobs"
)

var (
	jobVersionRE = regexp.MustCompile(`^[0-9]{1,10}(\.[0-9]{1,20}){0,5}(-dev)?$`)
	rolloutIDRE  = regexp.MustCompile(`^rol_[0-9a-f]{26}$`)
)

type updateJob struct {
	NodeID    string `json:"node_id"`
	RolloutID string `json:"rollout_id"`
	Version   string `json:"version"`
	Channel   string `json:"channel,omitempty"`
}

// ListenJobs runs only in the privileged updater process. A leaf's nkey permits
// precisely this node's subject. The pinned gateway key is independently
// required, and the verifier persists the claim before any update is run.
func ListenJobs(ctx context.Context, broker, nkey, nodeID string, verify *backup.JobVerifier,
	apply func(context.Context, string) (*Result, error),
	follow func(context.Context, string, string, time.Time) (*Result, error), log *slog.Logger,
) error {
	if err := heartbeat.ValidateNodeID(nodeID); err != nil {
		return err
	}
	if broker != "nats://127.0.0.1:4222" || nkey == "" {
		return errors.New("update jobs require the local authenticated OneMind bus")
	}
	key, err := nats.NkeyOptionFromSeed(nkey)
	if err != nil {
		return err
	}
	nc, err := nats.Connect(broker, key, nats.Name("onemind-update-jobs"), nats.RetryOnFailedConnect(true),
		nats.MaxReconnects(-1), nats.ReconnectWait(2*time.Second), nats.ReconnectBufSize(-1),
		nats.ErrorHandler(func(_ *nats.Conn, _ *nats.Subscription, err error) {
			log.Warn("OS update job bus", "err", err)
		}))
	if err != nil {
		return err
	}
	defer nc.Close()
	return listenJobs(ctx, nc, nodeID, verify, apply, follow, log)
}

func listenJobs(ctx context.Context, nc *nats.Conn, nodeID string, verify *backup.JobVerifier,
	apply func(context.Context, string) (*Result, error),
	follow func(context.Context, string, string, time.Time) (*Result, error), log *slog.Logger,
) error {
	base := "onemind.node." + nodeID
	sub, err := nc.SubscribeSync(base + ".job.update.apply")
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
		if jobs.ReportRefusal(nc, nodeID, j, err) {
			log.Warn("OS update job refused by the stop and revoke snapshot", "job", j.ID, "err", err)
			continue
		}
		if err != nil {
			var refusal *backup.JobError
			if !errors.As(err, &refusal) || refusal.Code != "replayed" {
				log.Warn("refused signed OS update job", "err", err)
			}
			continue
		}
		report := func(state, summary, reason string) {
			body, _ := json.Marshal(map[string]string{"job_id": j.ID, "state": state, "summary": summary, "reason": reason})
			if err := nc.Publish(base+".jobresult."+j.ID, body); err != nil {
				log.Warn("OS update job result not sent", "job", j.ID, "err", err)
			}
		}
		var job updateJob
		decoder := json.NewDecoder(bytes.NewReader(j.Params))
		decoder.DisallowUnknownFields()
		if err := decoder.Decode(&job); err != nil || job.NodeID != nodeID || !jobVersionRE.MatchString(job.Version) {
			report("failed", "Invalid OS update offer", "bad_job")
			continue
		}
		run, deadline := apply, j.ExpiresAt.Add(time.Minute)
		switch {
		case j.Kind == "update.apply" && j.ActionID != "" && rolloutIDRE.MatchString(job.RolloutID) && job.Channel == "":
			// An individually approved or fleet rollout version is explicit.
		case j.Kind == "update.auto" && j.ActionID == "" && job.RolloutID == "" &&
			(job.Channel == ChannelSecurity || job.Channel == ChannelStable):
			// Automatic policy is never an explicit apply. Even the verifier's
			// clock tolerance must not extend a maintenance window.
			deadline = j.ExpiresAt
			run = func(ctx context.Context, version string) (*Result, error) {
				return follow(ctx, version, job.Channel, deadline)
			}
		default:
			report("failed", "Invalid OS update authorization", "bad_job")
			continue
		}
		report("running", "Applying the authorized OS version", "")
		if err := applyJob(ctx, run, job.Version, deadline); err != nil {
			log.Warn("approved OS update failed", "job", j.ID, "err", err)
			report("failed", "The updater could not apply the approved OS version", "apply_failed")
		} else {
			// This is the install result. The rollout still waits for the separate boot-health verdict.
			report("succeeded", "Approved OS version processed; check the boot-health verdict", "")
		}
	}
}

// ErrBusy means no install was started. Let a local update release the shared
// lock, then retry this same claimed offer while its authorization is valid.
func applyJob(ctx context.Context, apply func(context.Context, string) (*Result, error), version string, until time.Time) error {
	wait, cancel := context.WithDeadline(ctx, until)
	defer cancel()
	for {
		if err := wait.Err(); err != nil {
			return err
		}
		// Once it starts, give the existing updater its normal service context.
		if _, err := apply(ctx, version); !errors.Is(err, ErrBusy) {
			return err
		}
		select {
		case <-wait.Done():
			return wait.Err()
		case <-time.After(time.Second):
		}
	}
}
