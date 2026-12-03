// SPDX-License-Identifier: Apache-2.0

package host

import (
	"context"
	"net/http"
	"os/exec"
	"strconv"
	"strings"
	"time"
)

type operatingMode struct {
	interactive int
	background  int
	power       string
}

var operatingModes = map[string]operatingMode{
	"calm":  {100, 100, "balanced"},
	"focus": {200, 50, "balanced"},
	"away":  {75, 125, "power-saver"},
	"night": {50, 150, "power-saver"},
	"ops":   {250, 100, "performance"},
	"omni":  {300, 150, "performance"},
}

type modeCommand func(context.Context, string, ...string) ([]byte, error)

type operatingModeResult struct {
	CPUWeightsVerified bool `json:"cpu_weights_verified"`
	PowerVerified      bool `json:"power_verified"`
}

func applyOperatingMode(ctx context.Context, profile operatingMode, run modeCommand) operatingModeResult {
	setWeight := func(unit string, weight int) bool {
		value := strconv.Itoa(weight)
		if _, err := run(ctx, "/usr/bin/systemctl", "set-property", "--runtime", unit, "CPUWeight="+value); err != nil {
			return false
		}
		out, err := run(ctx, "/usr/bin/systemctl", "show", "--property=CPUWeight", "--value", unit)
		return err == nil && strings.TrimSpace(string(out)) == value
	}
	interactive := setWeight("onemind-interactive.slice", profile.interactive)
	background := setWeight("onemind-background.slice", profile.background)
	result := operatingModeResult{CPUWeightsVerified: interactive && background}

	if _, err := run(ctx, "/usr/bin/powerprofilesctl", "set", profile.power); err == nil {
		out, err := run(ctx, "/usr/bin/powerprofilesctl", "get")
		result.PowerVerified = err == nil && strings.TrimSpace(string(out)) == profile.power
	}
	return result
}

func (s *Server) modeRoutes(mux *http.ServeMux) {
	mux.HandleFunc("PUT /v1/operating-mode", func(w http.ResponseWriter, r *http.Request) {
		var request struct {
			Mode string `json:"mode"`
		}
		if !s.smbBody(w, r, &request) {
			return
		}
		profile, ok := operatingModes[request.Mode]
		if !ok {
			apiError(w, http.StatusUnprocessableEntity, "conflict", "invalid_mode", "unknown operating mode")
			return
		}
		ctx, cancel := context.WithTimeout(r.Context(), 4*time.Second)
		defer cancel()
		run := func(ctx context.Context, program string, args ...string) ([]byte, error) {
			return exec.CommandContext(ctx, program, args...).Output()
		}
		writeJSON(w, http.StatusOK, applyOperatingMode(ctx, profile, run))
	})
}
