// SPDX-License-Identifier: Apache-2.0

package host

import (
	"context"
	"strings"
	"testing"
)

func TestOperatingModeConfirmsReadbacks(t *testing.T) {
	weights := map[string]string{}
	var power string
	run := func(_ context.Context, name string, args ...string) ([]byte, error) {
		switch name + " " + args[0] {
		case "/usr/bin/systemctl set-property":
			weights[args[2]] = strings.TrimPrefix(args[3], "CPUWeight=")
		case "/usr/bin/systemctl show":
			return []byte(weights[args[3]]), nil
		case "/usr/bin/powerprofilesctl set":
			power = args[1]
		case "/usr/bin/powerprofilesctl get":
			return []byte(power), nil
		default:
			t.Fatalf("unexpected mode command %q: %v", name, args)
		}
		return nil, nil
	}

	result := applyOperatingMode(context.Background(), operatingModes["night"], run)
	if !result.CPUWeightsVerified || !result.PowerVerified || power != "power-saver" ||
		weights["onemind-interactive.slice"] != "50" || weights["onemind-background.slice"] != "150" {
		t.Fatalf("unconfirmed mode %+v; weights %+v, power %s", result, weights, power)
	}
	mismatch := func(ctx context.Context, name string, args ...string) ([]byte, error) {
		if name == "/usr/bin/powerprofilesctl" && args[0] == "get" {
			return []byte("balanced"), nil
		}
		return run(ctx, name, args...)
	}
	if result := applyOperatingMode(context.Background(), operatingModes["night"], mismatch); result.PowerVerified {
		t.Fatal("power change was confirmed without matching readback")
	}
}
