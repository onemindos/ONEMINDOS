// SPDX-License-Identifier: Apache-2.0

package cli

// onemind system position: where this box is, from a GNSS receiver plugged into it (GET /v1/system/position, I2).
// Read only. Without a receiver, or before it has a fix, the box says so and prints no coordinates.

import (
	"fmt"
	"io"

	"github.com/spf13/cobra"
)

func positionCommand(a *App) *cobra.Command {
	return &cobra.Command{
		Use:   "position",
		Short: "Where this box is, from its GNSS receiver (GET /v1/system/position)",
		Args:  cobra.NoArgs,
		RunE: func(*cobra.Command, []string) error {
			return a.read("/v1/system/position", func(w io.Writer, v any) error {
				m := obj(v)
				switch {
				case m["present"] != true:
					_, err := io.WriteString(w, "No GNSS receiver on this box: plug a USB GPS receiver in and its position shows here.\n")
					return err
				case str(m["fix"]) == "none":
					_, err := fmt.Fprintf(w, "Receiver %s has no fix yet (satellites in use: %s). A clear view of the sky helps.\n",
						dash(str(m["receiver"])), dash(str(m["satellites_used"])))
					return err
				}
				fmt.Fprintf(w, "%s fix from %s\n", str(m["fix"]), dash(str(m["receiver"])))
				fmt.Fprintf(w, "Latitude   %.6f\nLongitude  %.6f\n", m["latitude"], m["longitude"])
				if x, ok := m["altitude_m"].(float64); ok {
					fmt.Fprintf(w, "Altitude   %.1f m\n", x)
				}
				if x, ok := m["accuracy_m"].(float64); ok {
					fmt.Fprintf(w, "Accuracy   about %.0f m\n", x)
				}
				fmt.Fprintf(w, "Satellites %s in use, %s in view\nTime       %s\n",
					dash(str(m["satellites_used"])), dash(str(m["satellites_seen"])), dash(str(m["time"])))
				return nil
			})
		},
	}
}
