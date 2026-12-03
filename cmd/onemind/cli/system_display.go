// SPDX-License-Identifier: Apache-2.0

package cli

// onemind system display: the box's own screen (GET and PUT /v1/system/display, I17). Owner only.
// `display` shows when it blanks, its brightness and the monitors connected; `display set` changes the blank time
// and brightness and keeps every remembered monitor as it is (the PUT replaces the whole setting).

import (
	"fmt"
	"io"
	"net/http"

	"github.com/spf13/cobra"
)

func displayCommand(a *App) *cobra.Command {
	var blank, brightness int
	cmd := &cobra.Command{
		Use:   "display",
		Short: "The box's own screen: blanking, brightness and monitors (GET /v1/system/display)",
		Args:  cobra.NoArgs,
		RunE: func(*cobra.Command, []string) error {
			return a.read("/v1/system/display", printDisplay)
		},
	}
	set := &cobra.Command{
		Use:   "set",
		Short: "Change when the screen blanks (minutes, 0 never) and its brightness (5-100 percent)",
		Args:  cobra.NoArgs,
		RunE: func(c *cobra.Command, _ []string) error {
			if !c.Flags().Changed("blank-after") && !c.Flags().Changed("brightness") {
				return usageErr(c, "give --blank-after and/or --brightness")
			}
			cur, err := a.gwDo(http.MethodGet, "/v1/system/display", nil)
			if err != nil {
				return err
			}
			m := obj(cur)
			body := map[string]any{"blank_after_minutes": m["blank_after_minutes"], "brightness_percent": m["brightness_percent"], "outputs": m["outputs"]}
			if c.Flags().Changed("blank-after") {
				body["blank_after_minutes"] = blank
			}
			if c.Flags().Changed("brightness") {
				body["brightness_percent"] = brightness
			}
			v, err := a.gwDo(http.MethodPut, "/v1/system/display", body)
			if err != nil {
				return err
			}
			return a.withJSONOrText(v, printDisplay)
		},
	}
	set.Flags().IntVar(&blank, "blank-after", 0, "minutes without input before the screen goes dark; 0 never")
	set.Flags().IntVar(&brightness, "brightness", 100, "backlight percent for a built-in panel")
	cmd.AddCommand(set)
	return cmd
}

func printDisplay(w io.Writer, v any) error {
	m := obj(v)
	if n, ok := m["blank_after_minutes"].(float64); !ok || n == 0 {
		fmt.Fprintln(w, "Blanks      never")
	} else {
		fmt.Fprintf(w, "Blanks      after %.0f minutes without input\n", n)
	}
	fmt.Fprintf(w, "Brightness  %s\n", dash(pct(m["brightness_percent"])))
	mons, _ := m["monitors"].([]any)
	if m["monitors_known"] != true {
		_, err := io.WriteString(w, "Monitors    not reported: the box's screen session is not running.\n")
		return err
	}
	for _, x := range mons {
		mm := obj(x)
		fmt.Fprintf(w, "Monitor     %s on %s\n", sanitize(str(mm["id"])), sanitize(str(mm["connector"])))
	}
	return nil
}

func pct(v any) string {
	if n, ok := v.(float64); ok {
		return fmt.Sprintf("%.0f%%", n)
	}
	return ""
}
