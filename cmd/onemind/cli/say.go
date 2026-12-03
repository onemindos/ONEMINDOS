// SPDX-License-Identifier: Apache-2.0

package cli

// onemind say: spoken alerts on the box's own speaker, offline (task I13). Local and on the box, like
// `onemind kiosk`: it holds no token and talks to no gateway. The owner switches it on or off and sets the
// volume (settings on /data); `onemind say "text"` speaks one line through espeak-ng and PipeWire, argv only.
// Speaking never approves anything: it only reads out what the box already decided to show.

import (
	"context"
	"fmt"
	"os"
	"os/user"
	"strconv"

	"github.com/spf13/cobra"

	"github.com/onemindos/onemindos/internal/say"
)

func sayCommands(a *App) []*cobra.Command {
	var file string
	c := &cobra.Command{
		Use:   "say [text]",
		Short: "Speak a short alert on this box's speaker with no network (run on the box)",
		Long: "Speak a short alert through espeak-ng and PipeWire. Spoken alerts are off until the owner runs " +
			"`onemind say on`. Subcommands: status, on, off, volume N, test.",
		Args: cobra.MaximumNArgs(1),
		RunE: func(cmd *cobra.Command, args []string) error {
			if len(args) == 0 {
				return cmd.Help()
			}
			return sayNow(a, file, args[0])
		},
	}
	c.PersistentFlags().StringVar(&file, "settings-file", say.SettingsPath, "the spoken-alert settings file")
	load := func() (say.Settings, error) { return say.Load(file) }
	save := func(mut func(*say.Settings)) error {
		s, err := load()
		if err != nil {
			return err
		}
		mut(&s)
		if err := say.Save(file, s); err != nil {
			return fmt.Errorf("say: %w (run on the box, as root)", err)
		}
		fmt.Fprintf(a.Stdout, "spoken alerts: %s, volume %d\n", onOff(s.Enabled), s.Volume)
		return nil
	}
	c.AddCommand(&cobra.Command{Use: "status", Short: "Say whether spoken alerts are on", Args: cobra.NoArgs,
		RunE: func(*cobra.Command, []string) error {
			s, err := load()
			if err != nil {
				return err
			}
			if a.G.JSON {
				return printJSON(a.Stdout, map[string]any{"schema": "onemind.cli.say/v1", "enabled": s.Enabled, "volume": s.Volume})
			}
			fmt.Fprintf(a.Stdout, "spoken alerts: %s, volume %d\n", onOff(s.Enabled), s.Volume)
			return nil
		}})
	c.AddCommand(&cobra.Command{Use: "on", Short: "Turn spoken alerts on", Args: cobra.NoArgs,
		RunE: func(*cobra.Command, []string) error { return save(func(s *say.Settings) { s.Enabled = true }) }})
	c.AddCommand(&cobra.Command{Use: "off", Short: "Turn spoken alerts off", Args: cobra.NoArgs,
		RunE: func(*cobra.Command, []string) error { return save(func(s *say.Settings) { s.Enabled = false }) }})
	c.AddCommand(&cobra.Command{Use: "volume <0-100>", Short: "Set the volume (0 is muted)", Args: cobra.ExactArgs(1),
		RunE: func(_ *cobra.Command, args []string) error {
			v, err := strconv.Atoi(args[0])
			if err != nil || v < 0 || v > 100 {
				return fmt.Errorf("volume must be a whole number from 0 to 100")
			}
			return save(func(s *say.Settings) { s.Volume = v })
		}})
	c.AddCommand(&cobra.Command{Use: "test", Short: "Speak a test alert through the speaker", Args: cobra.NoArgs,
		RunE: func(*cobra.Command, []string) error {
			return sayNow(a, file, "This is a test alert from your OneMind box.")
		}})
	return []*cobra.Command{c}
}

func sayNow(a *App, file, text string) error {
	s, err := say.Load(file)
	if err != nil {
		return err
	}
	sp := say.Speaker{Settings: s, Root: os.Geteuid() == 0}
	if sp.Root {
		u, err := user.Lookup(say.KioskUser)
		if err != nil {
			return fmt.Errorf("say: the screen user %s is missing: %w (this board has no screen session)", say.KioskUser, err)
		}
		sp.RuntimeDir = "/run/user/" + u.Uid
	}
	return sp.Speak(context.Background(), text)
}

func onOff(b bool) string {
	if b {
		return "on"
	}
	return "off"
}
