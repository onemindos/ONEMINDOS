// SPDX-License-Identifier: Apache-2.0

// Package imagefetch runs the gateway's signed image.fetch jobs on a machine (Market 3.0 task 9,
// MARKET-3.md section 5.2 step 5). After the owner approved an app for this machine, the gateway names
// the exact image digests of that plan; this machine pulls them into its container store before the
// pods are applied, so they start from local bytes.
//
// The job is an onemind.job/v2 envelope (D-029: addressed to this machine) signed with the gateway's job key (internal/backup.JobVerifier
// checks the signature, the expiry and replays). The pull goes through k3s's CRI (`k3s crictl pull`), so
// containerd reads registries.yaml: with the embedded registry mirror on, a peer that already holds the
// digest serves it before the upstream registry is asked, and containerd checks every blob against
// its digest. Only digest-pinned references are accepted: a tag could be re-pointed by a peer or a
// registry, a digest cannot.
package imagefetch

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"log/slog"
	"os/exec"
	"regexp"
	"time"

	"github.com/nats-io/nats.go"

	"github.com/onemindos/onemindos/internal/backup"
	"github.com/onemindos/onemindos/internal/heartbeat"
	"github.com/onemindos/onemindos/internal/jobs"
)

// Kind is the job kind and the last part of the subject onemind.node.<node_id>.job.image.fetch.
const Kind = "image.fetch"

const maxImages = 32

var (
	imageRE = regexp.MustCompile(`^[a-z0-9][a-z0-9._/:-]{0,254}@sha256:[0-9a-f]{64}$`)
	appIDRE = regexp.MustCompile(`^[a-z0-9][a-z0-9-]{0,58}$`)
)

// Job is the params of an image.fetch job.
type Job struct {
	NodeID string   `json:"node_id"`
	AppID  string   `json:"app_id"`
	Arch   string   `json:"arch"`
	Images []string `json:"images"`
}

// Puller pulls one digest-pinned reference into this machine's container store.
type Puller func(ctx context.Context, ref string) error

// Decode checks a verified job against this machine: its kind, an approved action, this node, this
// CPU, and 1 to 32 digest-pinned references that cannot be read as a command-line flag.
func Decode(j backup.Job, nodeID, arch string) (Job, error) {
	var job Job
	d := json.NewDecoder(bytes.NewReader(j.Params))
	d.DisallowUnknownFields()
	if err := d.Decode(&job); err != nil {
		return Job{}, fmt.Errorf("params: %w", err)
	}
	switch {
	case j.Kind != Kind || j.ActionID == "":
		return Job{}, errors.New("not an approved image.fetch job")
	case job.NodeID != nodeID:
		return Job{}, fmt.Errorf("job is for machine %q, this is %q", job.NodeID, nodeID)
	case job.Arch != arch:
		return Job{}, fmt.Errorf("job is for %s, this machine is %s", job.Arch, arch)
	case !appIDRE.MatchString(job.AppID):
		return Job{}, errors.New("app_id is malformed")
	case len(job.Images) == 0 || len(job.Images) > maxImages:
		return Job{}, fmt.Errorf("a job names 1 to %d images, not %d", maxImages, len(job.Images))
	}
	for _, ref := range job.Images {
		if !imageRE.MatchString(ref) {
			return Job{}, fmt.Errorf("image %q is not a digest-pinned reference", ref)
		}
	}
	return job, nil
}

// Listen runs signed image.fetch jobs for nodeID until ctx ends, and reports each on
// onemind.node.<node_id>.jobresult.<job_id> (running, then succeeded or failed).
func Listen(ctx context.Context, nc *nats.Conn, nodeID, arch string, verify *backup.JobVerifier, pull Puller, log *slog.Logger) error {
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
			log.Warn("refused signed image.fetch job", "err", err)
			continue
		}
		report := func(state, summary, reason string) {
			body, _ := json.Marshal(map[string]string{"job_id": j.ID, "state": state, "summary": summary, "reason": reason})
			if err := nc.Publish(base+".jobresult."+j.ID, body); err != nil {
				log.Warn("image.fetch result not sent", "job", j.ID, "err", err)
			}
		}
		job, err := Decode(j, nodeID, arch)
		if err != nil {
			log.Warn("invalid image.fetch job", "job", j.ID, "err", err)
			report("failed", "Invalid image fetch job", "bad_job")
			continue
		}
		report("running", fmt.Sprintf("Pulling %d image(s) for %s", len(job.Images), job.AppID), "")
		run, cancel := context.WithDeadline(ctx, j.ExpiresAt)
		err = nil
		for _, ref := range job.Images {
			if err = pull(run, ref); err != nil {
				break
			}
		}
		cancel()
		if err != nil {
			log.Warn("image.fetch failed", "job", j.ID, "app", job.AppID, "err", err)
			report("failed", "Could not pull the app's images on this machine", "pull_failed")
			continue
		}
		report("succeeded", fmt.Sprintf("Pulled %d image(s) for %s", len(job.Images), job.AppID), "")
	}
}

// Crictl pulls with `<k3s> crictl pull <ref>` (no shell), each pull bounded by timeout.
func Crictl(k3s string, timeout time.Duration) Puller {
	return func(ctx context.Context, ref string) error {
		if !imageRE.MatchString(ref) {
			return fmt.Errorf("image %q is not a digest-pinned reference", ref)
		}
		run, cancel := context.WithTimeout(ctx, timeout)
		defer cancel()
		out, err := exec.CommandContext(run, k3s, "crictl", "pull", ref).CombinedOutput() //nolint:gosec // fixed binary, checked argument
		if err != nil {
			return fmt.Errorf("crictl pull: %w: %s", err, bytes.TrimSpace(out))
		}
		return nil
	}
}
