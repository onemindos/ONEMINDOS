// SPDX-License-Identifier: Apache-2.0

package say

import (
	"context"
	"path/filepath"
	"reflect"
	"strings"
	"testing"
)

func TestSpeakArgvKeepsTextAsOneArgumentAfterDoubleDash(t *testing.T) {
	text := `front door open; rm -rf / && $(reboot) ` + "`id`" + ` "quoted" 'single' -v evil`
	clean, err := Clean(text)
	if err != nil {
		t.Fatal(err)
	}
	argv := SpeakArgv(clean)
	if argv[0] != "espeak-ng" || argv[len(argv)-2] != "--" || argv[len(argv)-1] != clean {
		t.Fatalf("text must be the last single argument after --: %q", argv)
	}
	for _, a := range argv[:len(argv)-1] {
		if strings.ContainsAny(a, ";&$`'\"") {
			t.Fatalf("shell characters leaked into a flag: %q", a)
		}
	}
	for _, a := range argv {
		if a == "sh" || a == "-c" || a == "bash" {
			t.Fatalf("no shell: %q", argv)
		}
	}
}

func TestCleanDropsControlsCollapsesAndCuts(t *testing.T) {
	got, err := Clean("a\x00b\x1b[31m\n\n  c‮")
	if err != nil || got != "a b [31m c" {
		t.Fatalf("got %q %v", got, err)
	}
	long, _ := Clean(strings.Repeat("é", MaxRunes+50))
	if len([]rune(long)) != MaxRunes {
		t.Fatalf("not cut to %d runes: %d", MaxRunes, len([]rune(long)))
	}
	for _, empty := range []string{"", "  \n\t", "\x00\x01"} {
		if _, err := Clean(empty); err == nil {
			t.Fatalf("%q must be refused", empty)
		}
	}
}

func TestPlayArgvVolumeAndRootDropsToTheScreenUser(t *testing.T) {
	if got, want := PlayArgv(60, false, ""), []string{"pw-cat", "--playback", "--volume", "0.60", "-"}; !reflect.DeepEqual(got, want) {
		t.Fatalf("got %q", got)
	}
	got := PlayArgv(100, true, "/run/user/990")
	want := []string{"runuser", "-u", KioskUser, "--", "env", "XDG_RUNTIME_DIR=/run/user/990", "pw-cat", "--playback", "--volume", "1.00", "-"}
	if !reflect.DeepEqual(got, want) {
		t.Fatalf("got %q", got)
	}
}

func TestSpeakerHonoursOffAndMuteAndNeverUsesTheNetwork(t *testing.T) {
	var calls [][2][]string
	run := func(_ context.Context, a, b []string) error { calls = append(calls, [2][]string{a, b}); return nil }
	s := Speaker{Settings: Settings{Enabled: false, Volume: 50}, Run: run}
	if err := s.Speak(context.Background(), "hello"); err != ErrOff || len(calls) != 0 {
		t.Fatalf("off must run nothing: %v %d", err, len(calls))
	}
	s.Settings = Settings{Enabled: true, Volume: 0}
	if err := s.Speak(context.Background(), "hello"); err != nil || len(calls) != 0 {
		t.Fatalf("muted must run nothing: %v %d", err, len(calls))
	}
	s.Settings = Settings{Enabled: true, Volume: 40}
	if err := s.Speak(context.Background(), "water leak in the garage"); err != nil || len(calls) != 1 {
		t.Fatalf("speak: %v %d", err, len(calls))
	}
	if calls[0][0][0] != "espeak-ng" || calls[0][1][0] != "pw-cat" {
		t.Fatalf("pipeline %q", calls[0])
	}
	for _, argv := range calls[0] {
		for _, a := range argv {
			if strings.Contains(a, "://") || a == "curl" || a == "--connect" {
				t.Fatalf("no network: %q", argv)
			}
		}
	}
}

func TestSettingsRoundTripAndValidation(t *testing.T) {
	p := filepath.Join(t.TempDir(), "say", "settings.json")
	if s, err := Load(p); err != nil || s != Defaults() || s.Enabled {
		t.Fatalf("fresh box must be off: %+v %v", s, err)
	}
	if err := Save(p, Settings{Enabled: true, Volume: 35}); err != nil {
		t.Fatal(err)
	}
	if s, err := Load(p); err != nil || s != (Settings{Enabled: true, Volume: 35}) {
		t.Fatalf("%+v %v", s, err)
	}
	if err := Save(p, Settings{Volume: 101}); err == nil {
		t.Fatal("volume 101 must be refused")
	}
}

func TestExecRunnerPipesFirstIntoSecondWithoutAShell(t *testing.T) {
	if err := ExecRunner(context.Background(), []string{"printf", "%s", "a;b"}, []string{"grep", "-q", "a;b"}); err != nil {
		t.Fatal(err)
	}
	if err := ExecRunner(context.Background(), []string{"printf", "x"}, []string{"grep", "-q", "y"}); err == nil {
		t.Fatal("a failing second command must be reported")
	}
}
