// SPDX-License-Identifier: Apache-2.0

package cli

// onemind system display: the box's own screen (GET and PUT /v1/system/display, I17). Owner only.
// `display` shows when it blanks, its brightness and the monitors connected; `display set` changes the blank time
// and brightness and keeps every remembered monitor as it is (the PUT replaces the whole setting).
// Worklist 60: `display set --lock-after` sets when the screen locks; `display lock` locks the screen and every session
// signed in on it now (an owner, from anywhere); `display unlock` unlocks it with a password, at the box only.
// Issue #2347: `display set --main-screen` picks the monitor the dashboard opens on (its id or connector, or "auto").

import (
	"fmt"
	"io"
	"net/http"

	"github.com/spf13/cobra"
)

func displayCommand(a *App) *cobra.Command {
	var blank, brightness, lockAfter int
	var mainScreen string
	var fromStdin bool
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
		Short: "Change when the screen locks and blanks (minutes, 0 never) and its brightness (5-100 percent)",
		Args:  cobra.NoArgs,
		RunE: func(c *cobra.Command, _ []string) error {
			if !c.Flags().Changed("blank-after") && !c.Flags().Changed("brightness") && !c.Flags().Changed("lock-after") &&
				!c.Flags().Changed("main-screen") {
				return usageErr(c, "give --lock-after, --blank-after, --brightness and/or --main-screen")
			}
			cur, err := a.gwDo(http.MethodGet, "/v1/system/display", nil)
			if err != nil {
				return err
			}
			m := obj(cur)
			body := map[string]any{"blank_after_minutes": m["blank_after_minutes"], "brightness_percent": m["brightness_percent"], "outputs": m["outputs"]}
			if v, ok := m["lock_after_minutes"]; ok {
				body["lock_after_minutes"] = v // the PUT replaces the whole setting: keep the owner's lock time
			}
			if v, ok := m["main_screen"]; ok {
				body["main_screen"] = v // and the owner's main screen
			}
			if c.Flags().Changed("main-screen") {
				if mainScreen == "auto" || mainScreen == "" {
					body["main_screen"] = nil
				} else {
					body["main_screen"] = mainScreen
				}
			}
			if c.Flags().Changed("lock-after") {
				body["lock_after_minutes"] = lockAfter
			}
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
	set.Flags().IntVar(&lockAfter, "lock-after", 10, "minutes without input before the screen locks (its sessions too); 0 never")
	set.Flags().StringVar(&mainScreen, "main-screen", "auto", "the monitor the dashboard opens on: its id or port as `display` lists it, or auto")
	lock := &cobra.Command{
		Use:   "lock",
		Short: "Lock the box's screen and every session signed in on it now (an owner, from anywhere)",
		Args:  cobra.NoArgs,
		RunE: func(*cobra.Command, []string) error {
			v, err := a.gwDo(http.MethodPost, "/v1/auth/screen/lock", map[string]any{})
			if err != nil {
				return err
			}
			return a.withJSONOrText(v, func(w io.Writer, v any) error {
				m := obj(v)
				if m["lock_screen"] != true {
					_, err := fmt.Fprintln(w, "Nobody has a password on this box yet, so the screen stays open (nobody could unlock it).")
					return err
				}
				_, err := fmt.Fprintf(w, "Locked the box's screen (%s signed-in session(s)). It opens again with an owner's password, or the password of the person signed in there.\n", countText(m["locked_sessions"]))
				return err
			})
		},
	}
	unlock := &cobra.Command{
		Use:   "unlock",
		Short: "Unlock the box's screen with your password (at the box itself: ONEMIND_HUB=http://127.0.0.1:8080)",
		Args:  cobra.NoArgs,
		RunE: func(*cobra.Command, []string) error {
			pw, err := a.accountSecret("Password", fromStdin)
			if err != nil {
				return err
			}
			v, err := a.gwDo(http.MethodPost, "/v1/auth/screen/unlock", map[string]any{"password": pw})
			if err != nil {
				return err
			}
			return a.withJSONOrText(v, func(w io.Writer, v any) error {
				m := obj(v)
				_, err := fmt.Fprintf(w, "Unlocked by %s (%s session(s)).\n", sanitize(str(m["person"])), countText(m["unlocked_sessions"]))
				return err
			})
		},
	}
	unlock.Flags().BoolVar(&fromStdin, "password-stdin", false, "read the password from the first line of stdin")
	cmd.AddCommand(set, lock, unlock)
	return cmd
}

func countText(v any) string {
	if n, ok := v.(float64); ok {
		return fmt.Sprintf("%.0f", n)
	}
	return "0"
}

func printDisplay(w io.Writer, v any) error {
	m := obj(v)
	if n, ok := m["lock_after_minutes"].(float64); ok && n == 0 {
		fmt.Fprintln(w, "Locks       never")
	} else if ok {
		fmt.Fprintf(w, "Locks       after %.0f minutes without input\n", n)
	}
	if n, ok := m["blank_after_minutes"].(float64); !ok || n == 0 {
		fmt.Fprintln(w, "Blanks      never")
	} else {
		fmt.Fprintf(w, "Blanks      after %.0f minutes without input\n", n)
	}
	fmt.Fprintf(w, "Brightness  %s\n", dash(pct(m["brightness_percent"])))
	if ms := str(m["main_screen"]); ms != "" {
		fmt.Fprintf(w, "Main screen %s\n", sanitize(ms))
	} else {
		fmt.Fprintln(w, "Main screen automatic")
	}
	if now := str(m["main_now"]); now != "" {
		fmt.Fprintf(w, "Showing on  %s\n", sanitize(now))
	}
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
