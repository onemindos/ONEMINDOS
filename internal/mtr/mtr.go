// SPDX-License-Identifier: Apache-2.0

// Package mtr is "Check my connection" (I26): one `mtr --report --json -c 10 <target>` run, turned into the hops
// and the loss at each one. It runs inside `onemindd host serve` (GET /v1/network/mtr?target=) because the
// gateway's container sees a different network than the box does. The probe is one short read-only command; the
// target is checked before anything runs, and a failure (no network, name not found) is an answer, not an error.
package mtr

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"net/netip"
	"regexp"
	"strconv"
	"strings"
	"time"
)

// Schema names the document's shape.
const Schema = "onemind.mtr/v1"

// Cycles is how many probes per hop (-c). Timeout bounds the whole run, name lookup included.
const (
	Cycles    = 10
	Timeout   = 45 * time.Second
	maxHops   = 64
	maxOutput = 1 << 20
)

// DefaultTarget is what the Network screen checks when the owner names nothing: a public resolver by address, so a
// broken DNS does not hide the path.
const DefaultTarget = "1.1.1.1"

var label = regexp.MustCompile(`^[A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?$`)

// ErrTarget means the target is neither an IP address nor a host name.
var ErrTarget = errors.New("the target must be an IP address or a host name")

// ValidTarget accepts an IPv4 or IPv6 address (no zone) or a dotted host name; nothing that could be read as a flag.
func ValidTarget(t string) error {
	if t == "" || len(t) > 253 || strings.HasPrefix(t, "-") {
		return ErrTarget
	}
	if a, err := netip.ParseAddr(t); err == nil {
		if a.Zone() != "" {
			return ErrTarget
		}
		return nil
	}
	for _, l := range strings.Split(strings.TrimSuffix(t, "."), ".") {
		if !label.MatchString(l) {
			return ErrTarget
		}
	}
	return nil
}

// Runner runs a program and returns its standard output and standard error apart.
type Runner interface {
	Run(ctx context.Context, name string, args ...string) (stdout, stderr []byte, err error)
}

// Hop is one line of the report.
type Hop struct {
	N       int      `json:"n"`
	Host    string   `json:"host"` // "???" when the hop did not answer
	LossPc  float64  `json:"loss_pct"`
	Sent    int      `json:"sent"`
	LastMs  *float64 `json:"last_ms"`
	AvgMs   *float64 `json:"avg_ms"`
	BestMs  *float64 `json:"best_ms"`
	WorstMs *float64 `json:"worst_ms"`
}

// Report is the answer. Problem is empty when the run produced hops.
type Report struct {
	Schema  string `json:"schema"`
	Target  string `json:"target"`
	OK      bool   `json:"ok"`
	Problem string `json:"problem,omitempty"` // no_network | name_not_found | no_probe | failed
	Message string `json:"message,omitempty"`
	Hops    []Hop  `json:"hops"`
}

// Check validates the target, runs mtr and parses it. An invalid target is the only error.
func Check(ctx context.Context, r Runner, target string) (Report, error) {
	if err := ValidTarget(target); err != nil {
		return Report{}, err
	}
	rep := Report{Schema: Schema, Target: target, Hops: []Hop{}}
	ctx, cancel := context.WithTimeout(ctx, Timeout)
	defer cancel()
	out, errOut, err := r.Run(ctx, "mtr", "--report", "--json", "-n", "-c", strconv.Itoa(Cycles), target)
	if len(out) > maxOutput {
		out = out[:maxOutput]
	}
	hops, perr := Parse(out)
	if err == nil && perr == nil {
		rep.OK, rep.Hops = true, hops
		return rep, nil
	}
	rep.Problem, rep.Message = classify(string(errOut)+" "+errString(err), ctx.Err() != nil)
	return rep, nil
}

func errString(err error) string {
	if err == nil {
		return ""
	}
	return err.Error()
}

func classify(text string, timedOut bool) (string, string) {
	t := strings.ToLower(text)
	switch {
	case strings.Contains(t, "network is unreachable") || strings.Contains(t, "no route to host"):
		return "no_network", "The box has no network route right now. Check the cable or Wi-Fi, then try again."
	case strings.Contains(t, "failed to resolve") || strings.Contains(t, "name or service not known") || strings.Contains(t, "temporary failure in name resolution"):
		return "name_not_found", "That name could not be found. Check the spelling, or try an address such as 1.1.1.1 to test without DNS."
	case strings.Contains(t, "executable file not found") || strings.Contains(t, "no such file"):
		return "no_probe", "This image does not include the connection checker."
	case timedOut:
		return "failed", "The check took too long and was stopped."
	}
	return "failed", "The check could not run."
}

type rawHub struct {
	Count json.RawMessage `json:"count"`
	Host  string          `json:"host"`
	Loss  float64         `json:"Loss%"`
	Snt   int             `json:"Snt"`
	Last  *float64        `json:"Last"`
	Avg   *float64        `json:"Avg"`
	Best  *float64        `json:"Best"`
	Wrst  *float64        `json:"Wrst"`
}

// Parse reads `mtr --report --json` output. mtr writes `count` as a string in some builds and a number in others.
func Parse(b []byte) ([]Hop, error) {
	var doc struct {
		Report struct {
			Hubs []rawHub `json:"hubs"`
		} `json:"report"`
	}
	if err := json.Unmarshal(b, &doc); err != nil {
		return nil, fmt.Errorf("mtr output is not JSON")
	}
	if len(doc.Report.Hubs) == 0 {
		return nil, errors.New("mtr reported no hops")
	}
	var hops []Hop
	for i, h := range doc.Report.Hubs {
		if i >= maxHops {
			break
		}
		n := i + 1
		if v, err := strconv.Atoi(strings.Trim(string(h.Count), `"`)); err == nil && v > 0 {
			n = v
		}
		host := h.Host
		if host == "" || len(host) > 253 || strings.ContainsAny(host, "\x00\r\n") {
			host = "???"
		}
		hops = append(hops, Hop{N: n, Host: host, LossPc: h.Loss, Sent: h.Snt, LastMs: h.Last, AvgMs: h.Avg, BestMs: h.Best, WorstMs: h.Wrst})
	}
	return hops, nil
}

// SandboxArgs wraps a command in a transient systemd unit that may open raw sockets (ICMP probes) and nothing else:
// no other capability, no root, no writable disk. The host service itself holds almost no capabilities (its unit
// bounds them to CAP_DAC_READ_SEARCH), so the probe gets CAP_NET_RAW in its own short-lived unit instead.
func SandboxArgs(name string, args ...string) []string {
	return append([]string{
		"--quiet", "--pipe", "--wait", "--collect", "--service-type=exec",
		"-p", "DynamicUser=yes", "-p", "CapabilityBoundingSet=CAP_NET_RAW", "-p", "AmbientCapabilities=CAP_NET_RAW",
		"-p", "NoNewPrivileges=yes", "-p", "ProtectSystem=strict", "-p", "ProtectHome=yes", "-p", "PrivateTmp=yes",
		"-p", "PrivateDevices=yes", "-p", "RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX",
		"-p", "RuntimeMaxSec=60", "--", name}, args...)
}
