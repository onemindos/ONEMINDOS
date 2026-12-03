// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"fmt"

	"github.com/spf13/cobra"
)

func weatherCommands(a *App) []*cobra.Command {
	group := &cobra.Command{Use: "weather", Short: "Read local observations and cached forecasts"}
	group.AddCommand(&cobra.Command{
		Use: "show", Short: "Show the box’s outdoor temperature and forecast", Args: cobra.NoArgs,
		RunE: func(*cobra.Command, []string) error {
			var view map[string]any
			raw, err := getBoth(a, "/v1/weather", &view)
			if err != nil {
				return err
			}
			if a.G.JSON {
				return printRawJSON(a, raw)
			}
			if reading := obj(view["observation"]); reading != nil {
				fmt.Fprintf(a.Stdout, "Outside: %v °C (as of %s)\n", reading["temp_c"], str(reading["observed_at"]))
			} else if view["sensor_configured"] == true {
				fmt.Fprintln(a.Stdout, "No outdoor sensor reading yet.")
			} else {
				fmt.Fprintln(a.Stdout, "Outdoor sensor is not set up yet.")
			}
			forecast := obj(view["forecast"])
			if forecast == nil {
				if view["forecast_configured"] == true {
					fmt.Fprintln(a.Stdout, "No forecast has been received yet.")
				} else {
					fmt.Fprintln(a.Stdout, "Online forecast is not set up yet.")
				}
				return nil
			}
			fmt.Fprintf(a.Stdout, "Open-Meteo (CC BY 4.0), as of %s. Forecast dates use UTC.\n", str(forecast["fetched_at"]))
			var rows [][]string
			for _, v := range list(forecast["days"]) {
				d := obj(v)
				rows = append(rows, []string{str(d["date"]), fmt.Sprint(d["min_c"]), fmt.Sprint(d["max_c"])})
			}
			return table(a.Stdout, "DATE\tMIN °C\tMAX °C", rows)
		},
	})
	return []*cobra.Command{group}
}
