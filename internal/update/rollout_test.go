// SPDX-License-Identifier: Apache-2.0

package update

import (
	"context"
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"github.com/onemindos/onemindos/internal/update/tuftest"
)

// --- the bucket ----------------------------------------------------------

func TestRolloutBucketIsDeterministic(t *testing.T) {
	id := "4f1c2a9e0b7d4e6f8a1b2c3d4e5f6a7b"
	b := RolloutBucket(id, "0.1.20261206020000")
	for i := 0; i < 100; i++ {
		if got := RolloutBucket(id, "0.1.20261206020000"); got != b {
			t.Fatalf("bucket changed between calls: %d then %d", b, got)
		}
	}
	if b < 0 || b > 99 {
		t.Fatalf("bucket %d outside 0..99", b)
	}
	// Fixed vectors (computed independently with Python's hashlib): the same box and release land in the
	// same bucket on every build and architecture. Changing the formula would reshuffle the waves of a
	// rollout already under way, so it is pinned (a new formula needs a new RolloutHashDomain).
	for _, c := range []struct {
		id, version string
		want        int
	}{
		{"00000000000000000000000000000001", "1.0", 93},
		{id, "0.1.20261206020000", 13},
	} {
		if got := RolloutBucket(c.id, c.version); got != c.want {
			t.Fatalf("RolloutBucket(%q, %q) = %d, want %d", c.id, c.version, got, c.want)
		}
	}
}

func TestRolloutBucketChangesWithTheVersion(t *testing.T) {
	// The version is in the hash, so the same box is not first in every rollout.
	id := "4f1c2a9e0b7d4e6f8a1b2c3d4e5f6a7b"
	seen := map[int]bool{}
	for i := 0; i < 50; i++ {
		seen[RolloutBucket(id, fmt.Sprintf("0.1.202612%02d020000", i))] = true
	}
	if len(seen) < 25 {
		t.Fatalf("50 releases put one box in only %d distinct buckets", len(seen))
	}
}

func TestRolloutBucketDistribution(t *testing.T) {
	const boxes = 20000
	var counts [100]int
	for i := 0; i < boxes; i++ {
		counts[RolloutBucket(fmt.Sprintf("%032x", i*7919+13), "0.1.20261206020000")]++
	}
	for b, n := range counts {
		// Expected 200 per bucket; a uniform spread stays well inside 120..280 (more than 5 sigma).
		if n < 120 || n > 280 {
			t.Fatalf("bucket %d holds %d of %d boxes: not an even spread", b, n, boxes)
		}
	}
	for _, pct := range []int{1, 10, 50} {
		in := 0
		for b := 0; b < pct; b++ {
			in += counts[b]
		}
		share := float64(in) / boxes * 100
		if share < float64(pct)*0.8-0.3 || share > float64(pct)*1.2+0.3 {
			t.Fatalf("a %d%% rollout reaches %.2f%% of boxes", pct, share)
		}
	}
}

func TestRolloutBucketWithoutIdentityIsTheLastWave(t *testing.T) {
	if b := RolloutBucket("", "0.1.1"); b != 99 {
		t.Fatalf("no identity: bucket %d, want 99 (waits for 100%%)", b)
	}
}

func TestIdentityReadsTheMachineID(t *testing.T) {
	dir := t.TempDir()
	c := &Config{MachineIDFile: filepath.Join(dir, "machine-id")}
	if c.Identity() != "" {
		t.Fatal("a missing file must give no identity")
	}
	for in, want := range map[string]string{"abc123\n": "abc123", "uninitialized\n": "", "": ""} {
		if err := os.WriteFile(c.MachineIDFile, []byte(in), 0o644); err != nil {
			t.Fatal(err)
		}
		if got := c.Identity(); got != want {
			t.Fatalf("machine-id %q: identity %q, want %q", in, got, want)
		}
	}
	if Defaults(ChannelSecurity).MachineIDFile != "/etc/machine-id" {
		t.Fatal("the default identity is the systemd machine id")
	}
}

// --- parsing and gating ---------------------------------------------------

func TestParseRolloutMissingFieldsMeanEveryBox(t *testing.T) {
	for _, raw := range []string{"", "null", "{}", `{"paused": false}`, `{"future_field": 1}`} {
		r, err := ParseRollout(json.RawMessage(raw))
		if err != nil || r.Percent != 100 || r.Paused || !r.Start.IsZero() {
			t.Fatalf("%q: %+v %v, want 100%% open", raw, r, err)
		}
	}
	r, err := ParseRollout(json.RawMessage(`{"percent": 10, "start": "2026-12-07T14:00:00Z", "paused": true}`))
	if err != nil || r.Percent != 10 || !r.Paused || !r.Start.Equal(time.Date(2026, 12, 7, 14, 0, 0, 0, time.UTC)) {
		t.Fatalf("full object: %+v %v", r, err)
	}
}

func TestParseRolloutRefusesWhatItCannotRead(t *testing.T) {
	for _, raw := range []string{`{"percent": 101}`, `{"percent": -1}`, `{"percent": 12.5}`, `{"percent": "50"}`,
		`{"paused": "yes"}`, `{"start": "tomorrow"}`, `[10]`, `"10%"`} {
		if _, err := ParseRollout(json.RawMessage(raw)); err == nil {
			t.Fatalf("%q was accepted", raw)
		}
	}
}

func rolloutTarget(v, rollout string) *Target {
	t := &Target{Path: "vm/" + v + "/onemind-vm-" + v + ".raucb", Meta: TargetMeta{Board: "vm", Version: v}}
	if rollout != "" {
		t.Meta.Rollout = json.RawMessage(rollout)
	}
	return t
}

func TestCheckRolloutGates(t *testing.T) {
	now := time.Date(2026, 12, 7, 15, 0, 0, 0, time.UTC)
	id := "4f1c2a9e0b7d4e6f8a1b2c3d4e5f6a7b"
	b := RolloutBucket(id, "0.1.1")
	cases := []struct {
		name, rollout string
		released      bool
		why           string
	}{
		{"no rollout field", "", true, ""},
		{"100 percent", `{"percent": 100}`, true, ""},
		{"0 percent", `{"percent": 0}`, false, "later wave"},
		{"just above the bucket", fmt.Sprintf(`{"percent": %d}`, b+1), true, ""},
		{"at the bucket", fmt.Sprintf(`{"percent": %d}`, b), false, "later wave"},
		{"paused at 100", `{"percent": 100, "paused": true}`, false, "paused"},
		{"not started", `{"percent": 100, "start": "2026-12-08T00:00:00Z"}`, false, "starts at"},
		{"started", `{"percent": 100, "start": "2026-12-07T00:00:00Z"}`, true, ""},
		{"unreadable", `{"percent": "all"}`, false, "unreadable"},
	}
	for _, c := range cases {
		v := CheckRollout(rolloutTarget("0.1.1", c.rollout), id, now)
		if v.Released != c.released || !strings.Contains(v.Why, c.why) || v.Bucket != b {
			t.Errorf("%s: %+v, want released=%v why~%q bucket %d", c.name, v, c.released, c.why, b)
		}
	}
	// No identity: only a full rollout reaches the box.
	if CheckRollout(rolloutTarget("0.1.1", `{"percent": 99}`), "", now).Released {
		t.Error("a box without identity took a 99% rollout")
	}
	if !CheckRollout(rolloutTarget("0.1.1", `{"percent": 100}`), "", now).Released {
		t.Error("a box without identity missed a 100% rollout")
	}
}

func TestDecideRolloutOrder(t *testing.T) {
	base := DecideInput{Policy: PolicyAuto, Window: Window{Any: true}, Now: time.Now(), HaveCandidate: true,
		RolloutHeld: true, RolloutWhy: "0.1.1: rolling out in stages"}
	if d, why := Decide(base); d != DecideRolloutWait || !strings.Contains(why, "onemind update apply") {
		t.Fatalf("held: %s %q", d, why)
	}
	in := base
	in.Explicit = true
	if d, _ := Decide(in); d != DecideInstall {
		t.Fatalf("the owner's explicit request must override the rollout, got %s", d)
	}
	in = base
	in.TrialPending, in.Explicit = true, true
	if d, _ := Decide(in); d != DecideBlockedTrial {
		t.Fatalf("a pending gate verdict still blocks everything, got %s", d)
	}
	in = base
	in.Policy = PolicyOff
	if d, _ := Decide(in); d != DecideOff {
		t.Fatalf("policy off stays off, got %s", d)
	}
	in = base
	in.Policy = PolicyNotify
	if d, _ := Decide(in); d != DecideRolloutWait {
		t.Fatalf("notify: a held release is not announced as available to install, got %s", d)
	}
}

// --- the engine, end to end through signed metadata -------------------------

const testMachineID = "4f1c2a9e0b7d4e6f8a1b2c3d4e5f6a7b"

func newRolloutFixture(t *testing.T, channel, conf string) *fixture {
	t.Helper()
	dir := t.TempDir()
	mid := filepath.Join(dir, "machine-id")
	if err := os.WriteFile(mid, []byte(testMachineID+"\n"), 0o444); err != nil {
		t.Fatal(err)
	}
	return newFixture(t, channel, "window = any\nmachine_id_file = "+mid+"\n"+conf)
}

func (f *fixture) addRollout(v, rollout string) {
	f.repo.AddTarget(tuftest.Meta{Board: "vm", Version: v, Compatible: "onemind-vm", MinFromVersion: "0.1.0",
		Security: true, BuiltFromSnapshot: "20261112T000000Z", SBOM: "vm/" + v + "/sbom.spdx.json",
		CVEReport: "vm/" + v + "/cve.json", Rollout: json.RawMessage(rollout)}, bundle(v))
}

func TestRolloutMissingFieldInstallsAsBefore(t *testing.T) {
	f := newRolloutFixture(t, "security", "")
	f.add("vm", "0.1.1", true) // no rollout object at all: today's channel
	f.publish(0)
	res, err := f.run(ModeScheduled)
	if err != nil || res.Decision != DecideInstall {
		t.Fatalf("decision %v err %v", res.Decision, err)
	}
	if st := f.status(); st.StagedRollout != nil || st.RolloutBucket != nil {
		t.Fatalf("a release open to every box reports no rollout: %+v", st.StagedRollout)
	}
}

func TestRolloutLaterWaveWaitsAndOwnerCanOverride(t *testing.T) {
	b := RolloutBucket(testMachineID, "0.1.1")
	f := newRolloutFixture(t, "security", "")
	f.addRollout("0.1.1", fmt.Sprintf(`{"percent": %d, "paused": false}`, b)) // this box is just outside
	f.publish(0)

	res, err := f.run(ModeScheduled)
	if err != nil {
		t.Fatal(err)
	}
	if res.Decision != DecideRolloutWait {
		t.Fatalf("decision %s (%s), want rollout-wait", res.Decision, res.Reason)
	}
	wantCalls(t, f.calls)
	st := f.status()
	if st.AvailableVersion == nil || *st.AvailableVersion != "0.1.1" {
		t.Fatal("the held release must still be offered, so the owner can approve it")
	}
	sr := st.StagedRollout
	if sr == nil || !sr.Waiting || sr.Percent != b || sr.Version != "0.1.1" || !strings.Contains(sr.Reason, "later wave") {
		t.Fatalf("staged rollout %+v", sr)
	}
	if st.RolloutBucket == nil || *st.RolloutBucket != b {
		t.Fatalf("local bucket %v, want %d", st.RolloutBucket, b)
	}
	// The heartbeat carries the rollout but never the box's place in line.
	r := Report(f.cfg)
	if r == nil || r.StagedRollout == nil || !r.StagedRollout.Waiting {
		t.Fatalf("heartbeat %+v", r)
	}
	hb, _ := json.Marshal(r)
	if strings.Contains(string(hb), "bucket") {
		t.Fatalf("the heartbeat leaks the bucket: %s", hb)
	}

	// `onemind update check` reports the same and installs nothing.
	if res, _ := f.run(ModeCheck); res.Decision != DecideRolloutWait {
		t.Fatalf("check: %s", res.Decision)
	}
	wantCalls(t, f.calls)

	// "Update now": the owner's explicit request installs it anyway.
	res, err = f.run(ModeApply)
	if err != nil || res.Decision != DecideInstall {
		t.Fatalf("apply: %v %v", res.Decision, err)
	}
	wantCalls(t, f.calls, "snapshot 0.1.0->0.1.1", "install onemind-vm-0.1.1.raucb", "reboot")
}

func TestRolloutWideningReachesTheBox(t *testing.T) {
	b := RolloutBucket(testMachineID, "0.1.1")
	f := newRolloutFixture(t, "security", "")
	f.addRollout("0.1.1", `{"percent": 0}`)
	f.publish(0)
	if res, _ := f.run(ModeScheduled); res.Decision != DecideRolloutWait {
		t.Fatalf("0%%: %s", res.Decision)
	}
	// The publisher re-signs targets.json with a wider percent; the same bundle bytes.
	f.addRollout("0.1.1", fmt.Sprintf(`{"percent": %d}`, b+1))
	f.publish(0)
	res, err := f.run(ModeScheduled)
	if err != nil || res.Decision != DecideInstall {
		t.Fatalf("widened to %d%%: %v %v", b+1, res.Decision, err)
	}
	wantCalls(t, f.calls, "snapshot 0.1.0->0.1.1", "install onemind-vm-0.1.1.raucb", "reboot")
	st := f.status()
	if st.StagedRollout == nil || st.StagedRollout.Waiting || !strings.Contains(st.StagedRollout.Reason, "this wave") {
		t.Fatalf("in the wave: %+v", st.StagedRollout)
	}
}

func TestRolloutPausedHoldsEvenAtFullPercent(t *testing.T) {
	f := newRolloutFixture(t, "security", "")
	f.addRollout("0.1.1", `{"percent": 100, "paused": true}`)
	f.publish(0)
	res, err := f.run(ModeScheduled)
	if err != nil || res.Decision != DecideRolloutWait || !strings.Contains(res.Reason, "paused") {
		t.Fatalf("paused: %v %q %v", res.Decision, res.Reason, err)
	}
	wantCalls(t, f.calls)
	if sr := f.status().StagedRollout; sr == nil || !sr.Paused || !sr.Waiting {
		t.Fatalf("staged rollout %+v", sr)
	}
}

func TestRolloutNotStartedHolds(t *testing.T) {
	f := newRolloutFixture(t, "security", "")
	f.addRollout("0.1.1", `{"percent": 100, "start": "`+time.Now().Add(48*time.Hour).UTC().Format(time.RFC3339)+`"}`)
	f.publish(0)
	if res, _ := f.run(ModeScheduled); res.Decision != DecideRolloutWait || !strings.Contains(res.Reason, "starts at") {
		t.Fatalf("not started: %s %q", res.Decision, res.Reason)
	}
	wantCalls(t, f.calls)
}

func TestRolloutPausedNewestFallsBackToOlderOpenRelease(t *testing.T) {
	f := newRolloutFixture(t, "security", "")
	f.addRollout("0.1.1", `{"percent": 100}`)
	f.addRollout("0.1.2", `{"percent": 100, "paused": true}`)
	f.publish(0)
	res, err := f.run(ModeScheduled)
	if err != nil || res.Decision != DecideInstall || res.Candidate.Meta.Version != "0.1.1" {
		t.Fatalf("decision %v cand %+v err %v", res.Decision, res.Candidate, err)
	}
	wantCalls(t, f.calls, "snapshot 0.1.0->0.1.1", "install onemind-vm-0.1.1.raucb", "reboot")
	if st := f.status(); st.AvailableVersion == nil || *st.AvailableVersion != "0.1.2" || st.StagedRollout == nil || st.StagedRollout.Version != "0.1.2" {
		t.Fatalf("the newest stays on offer with its rollout: %+v", st)
	}
}

func TestRolloutApprovedVersionOverrides(t *testing.T) {
	// An approved os.update.install (or a fleet job) names the exact version: the owner decided.
	f := newRolloutFixture(t, "stable", "")
	f.addRollout("0.1.1", `{"percent": 0}`)
	f.publish(0)
	if _, err := f.eng.RunTarget(context.Background(), "0.1.1"); err != nil {
		t.Fatal(err)
	}
	wantCalls(t, f.calls, "snapshot 0.1.0->0.1.1", "install onemind-vm-0.1.1.raucb", "reboot")
}

func TestRolloutUnreadableHoldsOnlyThatRelease(t *testing.T) {
	f := newRolloutFixture(t, "security", "")
	f.addRollout("0.1.1", `{"percent": 100}`)
	f.addRollout("0.1.2", `{"percent": "everyone"}`) // a publisher mistake: the channel still works
	f.publish(0)
	res, err := f.run(ModeScheduled)
	if err != nil || res.Decision != DecideInstall || res.Candidate.Meta.Version != "0.1.1" {
		t.Fatalf("decision %v cand %+v err %v", res.Decision, res.Candidate, err)
	}
	if sr := f.status().StagedRollout; sr == nil || !sr.Waiting || !strings.Contains(sr.Reason, "unreadable") {
		t.Fatalf("staged rollout %+v", sr)
	}
}

func TestRolloutInWaveReportsButInstalls(t *testing.T) {
	b := RolloutBucket(testMachineID, "0.1.1")
	f := newRolloutFixture(t, "stable", "policy = notify\n")
	f.addRollout("0.1.1", fmt.Sprintf(`{"percent": %d}`, b+1))
	f.publish(0)
	res, err := f.run(ModeScheduled)
	if err != nil || res.Decision != DecideNotify {
		t.Fatalf("in the wave, notify policy: %v %v", res.Decision, err)
	}
	if sr := f.status().StagedRollout; sr == nil || sr.Waiting {
		t.Fatalf("staged rollout %+v", sr)
	}
}

func TestRolloutNullFieldsHoldScheduledInstall(t *testing.T) {
	for _, field := range []string{"percent", "paused", "start"} {
		t.Run(field, func(t *testing.T) {
			f := newRolloutFixture(t, "security", "")
			f.addRollout("0.1.1", fmt.Sprintf(`{"%s": null}`, field))
			f.publish(0)

			res, err := f.run(ModeScheduled)
			if err != nil || res.Decision != DecideRolloutWait || !strings.Contains(res.Reason, field) {
				t.Fatalf("scheduled update: %v %q %v", res.Decision, res.Reason, err)
			}
			wantCalls(t, f.calls)
		})
	}
}
