// SPDX-License-Identifier: Apache-2.0

package detect

import (
	"context"
	"path/filepath"
	"strconv"
	"strings"
	"sync"
	"time"

	"github.com/onemindos/onemindos/internal/heartbeat"
)

// cpuCounter keeps the previous /proc/stat totals so CPU use can be measured
// between two heartbeats.
type cpuCounter struct {
	mu          sync.Mutex
	idle, total uint64
	ok          bool
}

// Metrics reads live load figures for the heartbeat's optional "metrics"
// object (contract §12.10): CPU busy % since the previous call, the 1-minute
// load average, temperatures, fans, memory errors and UPS state. It returns
// nil when the platform reports none of these readings.
func (c *Collector) Metrics(ctx context.Context) *heartbeat.Metrics {
	pcie, machineChecks := c.rasCounts(ctx)
	m := &heartbeat.Metrics{
		CPUPct:           c.cpuPct(),
		Load1:            c.load1(),
		TempC:            c.tempC(),
		FanRPM:           c.counter("sys/class/hwmon/hwmon*/fan[0-9]*_input", false, 100000),
		EDACCorrected:    c.counter("sys/devices/system/edac/mc/mc[0-9]*/ce_count", true, 1<<32-1),
		EDACUncorrected:  c.counter("sys/devices/system/edac/mc/mc[0-9]*/ue_count", true, 1<<32-1),
		RASPCIeErrors:    pcie,
		RASMachineChecks: machineChecks,
		UPSOnBattery:     c.upsOnBattery(ctx),
	}
	if m.CPUPct == nil && m.Load1 == nil && m.TempC == nil && m.FanRPM == nil &&
		m.EDACCorrected == nil && m.EDACUncorrected == nil && pcie == nil && machineChecks == nil && m.UPSOnBattery == nil {
		return nil
	}
	return m
}

func (c *Collector) cpuPct() *float64 {
	b, err := c.read("proc/stat")
	if err != nil {
		return nil
	}
	line, _, _ := strings.Cut(string(b), "\n")
	f := strings.Fields(line)
	if len(f) < 5 || f[0] != "cpu" {
		return nil
	}
	var vals []uint64
	for _, s := range f[1:] {
		v, err := strconv.ParseUint(s, 10, 64)
		if err != nil {
			return nil
		}
		vals = append(vals, v)
	}
	// user nice system idle iowait irq softirq steal; guest time is already in user.
	var total uint64
	for i, v := range vals {
		if i < 8 {
			total += v
		}
	}
	idle := vals[3]
	if len(vals) > 4 {
		idle += vals[4]
	}
	c.cpu.mu.Lock()
	defer c.cpu.mu.Unlock()
	prevIdle, prevTotal, had := c.cpu.idle, c.cpu.total, c.cpu.ok
	c.cpu.idle, c.cpu.total, c.cpu.ok = idle, total, true
	if !had || total <= prevTotal || idle < prevIdle {
		return nil
	}
	busy := 1 - float64(idle-prevIdle)/float64(total-prevTotal)
	if busy < 0 {
		busy = 0
	}
	v := round1(busy * 100)
	return &v
}

func (c *Collector) load1() *float64 {
	f := strings.Fields(c.readTrim("proc/loadavg"))
	if len(f) == 0 {
		return nil
	}
	v, err := strconv.ParseFloat(f[0], 64)
	if err != nil || v < 0 {
		return nil
	}
	return &v
}

// tempC is the hottest reading in the thermal and hwmon kernel interfaces.
// hwmon is the same underlying source used by lm-sensors.
func (c *Collector) tempC() *float64 {
	paths, _ := filepath.Glob(c.path("sys/class/thermal/thermal_zone*/temp"))
	hwmon, _ := filepath.Glob(c.path("sys/class/hwmon/hwmon*/temp[0-9]*_input"))
	paths = append(paths, hwmon...)
	var best *float64
	for _, p := range paths {
		rel, err := filepath.Rel(c.path(""), p)
		if err != nil {
			continue
		}
		milli, err := strconv.ParseInt(c.readTrim(rel), 10, 64)
		if err != nil || milli < 1000 || milli > 150000 {
			continue
		}
		v := round1(float64(milli) / 1000)
		if best == nil || v > *best {
			best = &v
		}
	}
	return best
}

func (c *Collector) counter(pattern string, sum bool, limit uint64) *uint64 {
	files, _ := filepath.Glob(c.path(pattern))
	var value uint64
	known := false
	for _, file := range files {
		n, err := strconv.ParseUint(readAbs(file), 10, 64)
		if err != nil || n > limit {
			continue
		}
		known = true
		if sum {
			value += n
		} else {
			value = max(value, n)
		}
	}
	if !known {
		return nil
	}
	return &value
}

func (c *Collector) upsOnBattery(ctx context.Context) *bool {
	if !c.has("upsc") {
		return nil
	}
	ctx, cancel := context.WithTimeout(ctx, time.Second)
	defer cancel()
	out, err := c.Run(ctx, "upsc", "onemind@127.0.0.1", "ups.status")
	if err != nil {
		return nil
	}
	return upsOnBattery(string(out))
}

func upsOnBattery(status string) *bool {
	flags := strings.Fields(status)
	for _, flag := range flags {
		if flag == "OB" {
			return ptr(true)
		}
	}
	for _, flag := range flags {
		if flag == "OL" {
			return ptr(false)
		}
	}
	return nil
}
