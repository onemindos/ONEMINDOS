// SPDX-License-Identifier: Apache-2.0

// Package say speaks a short alert on the box's own speaker with no network (task I13).
//
// espeak-ng (Debian 13, GPL-3.0+) makes the sound: measured 4.01 s of speech in 0.037 s with the network
// cut, 27.8 MB with its voice data. Its output is a WAV on stdout, which goes to PipeWire's pw-cat on the
// screen session's sound server. Debian's "piper" package is a gaming-mouse tool, not speech.
//
// Everything is argv: the text is one argument after "--", never a shell string, so quotes, semicolons,
// backticks and "$(...)" are only things to read aloud. A person (or a notification) can ask for speech, but
// the text is cut to MaxRunes and control characters are dropped. Speaking never approves anything.
package say

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"strconv"
	"strings"
	"time"
	"unicode"
)

const (
	MaxRunes      = 300
	DefaultVolume = 60
	Timeout       = 20 * time.Second
	// KioskUser owns the screen session and so the PipeWire socket the speaker plays on.
	KioskUser = "onemind-kiosk"
	// SettingsPath is the owner's choice (on or off, volume); it lives on /data and survives updates.
	SettingsPath = "/data/onemind/say/settings.json"
)

// Settings are the owner's choices.
type Settings struct {
	Enabled bool `json:"enabled"`
	Volume  int  `json:"volume"` // 0 to 100
}

// Defaults: off until the owner turns it on, at a moderate volume.
func Defaults() Settings { return Settings{Enabled: false, Volume: DefaultVolume} }

func (s Settings) Validate() error {
	if s.Volume < 0 || s.Volume > 100 {
		return fmt.Errorf("volume must be 0 to 100, got %d", s.Volume)
	}
	return nil
}

// Load reads the settings; a missing file means Defaults.
func Load(path string) (Settings, error) {
	b, err := os.ReadFile(path)
	if errors.Is(err, os.ErrNotExist) {
		return Defaults(), nil
	}
	if err != nil {
		return Defaults(), err
	}
	s := Defaults()
	if err := json.Unmarshal(b, &s); err != nil {
		return Defaults(), fmt.Errorf("%s: %w", path, err)
	}
	return s, s.Validate()
}

// Save writes the settings atomically.
func Save(path string, s Settings) error {
	if err := s.Validate(); err != nil {
		return err
	}
	if err := os.MkdirAll(filepath.Dir(path), 0o755); err != nil {
		return err
	}
	b, _ := json.Marshal(s)
	tmp := path + ".tmp"
	if err := os.WriteFile(tmp, append(b, '\n'), 0o644); err != nil {
		return err
	}
	return os.Rename(tmp, path)
}

// Clean makes text safe to hand to the engine: control characters become spaces, runs of space collapse,
// and it is cut to MaxRunes. Empty after cleaning is an error.
func Clean(text string) (string, error) {
	var b strings.Builder
	for _, r := range text {
		if unicode.IsControl(r) || !unicode.IsPrint(r) && !unicode.IsSpace(r) {
			r = ' '
		}
		b.WriteRune(r)
	}
	out := strings.Join(strings.Fields(b.String()), " ")
	if r := []rune(out); len(r) > MaxRunes {
		out = string(r[:MaxRunes])
	}
	if out == "" {
		return "", errors.New("nothing to say")
	}
	return out, nil
}

// SpeakArgv is the espeak-ng command: WAV to stdout, text after "--".
func SpeakArgv(text string) []string {
	return []string{"espeak-ng", "--stdout", "-v", "en", "-s", "160", "--", text}
}

// PlayArgv is the PipeWire player reading a WAV from stdin at the owner's volume. As root it drops to the
// screen session's user and points at that user's runtime folder, where the sound server's socket is.
func PlayArgv(volume int, root bool, runtimeDir string) []string {
	pw := []string{"pw-cat", "--playback", "--volume", strconv.FormatFloat(float64(volume)/100, 'f', 2, 64), "-"}
	if !root {
		return pw
	}
	return append([]string{"runuser", "-u", KioskUser, "--", "env", "XDG_RUNTIME_DIR=" + runtimeDir}, pw...)
}

// Runner runs two commands joined by a pipe: first's stdout is second's stdin. No shell, no network.
type Runner func(ctx context.Context, first, second []string) error

// ExecRunner is the real Runner.
func ExecRunner(ctx context.Context, first, second []string) error {
	a := exec.CommandContext(ctx, first[0], first[1:]...)
	b := exec.CommandContext(ctx, second[0], second[1:]...)
	pr, pw := io.Pipe()
	a.Stdout, b.Stdin = pw, pr
	var errA, errB bytes.Buffer
	a.Stderr, b.Stderr = &errA, &errB
	if err := b.Start(); err != nil {
		return fmt.Errorf("%s: %w", second[0], err)
	}
	if err := a.Start(); err != nil {
		pw.Close()
		_ = b.Wait()
		return fmt.Errorf("%s: %w", first[0], err)
	}
	errFirst := a.Wait()
	pw.Close()
	errSecond := b.Wait()
	if errFirst != nil {
		return fmt.Errorf("%s: %w: %s", first[0], errFirst, strings.TrimSpace(errA.String()))
	}
	if errSecond != nil {
		return fmt.Errorf("%s: %w: %s", second[0], errSecond, strings.TrimSpace(errB.String()))
	}
	return nil
}

// Speaker speaks text under the owner's settings.
type Speaker struct {
	Settings   Settings
	Run        Runner
	Root       bool
	RuntimeDir string // the kiosk user's /run/user/<uid>; only used when Root
}

// ErrOff means the owner has spoken alerts switched off; nothing ran.
var ErrOff = errors.New("spoken alerts are off (onemind say on)")

func (s Speaker) Speak(ctx context.Context, text string) error {
	if !s.Settings.Enabled {
		return ErrOff
	}
	clean, err := Clean(text)
	if err != nil {
		return err
	}
	if s.Settings.Volume == 0 {
		return nil // muted: say nothing, run nothing
	}
	run := s.Run
	if run == nil {
		run = ExecRunner
	}
	ctx, cancel := context.WithTimeout(ctx, Timeout)
	defer cancel()
	return run(ctx, SpeakArgv(clean), PlayArgv(s.Settings.Volume, s.Root, s.RuntimeDir))
}
