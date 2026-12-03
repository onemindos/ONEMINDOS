// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"bytes"
	"context"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"reflect"
	"strings"
	"testing"

	tea "github.com/charmbracelet/bubbletea"
)

func TestParseShellLine(t *testing.T) {
	cases := []struct {
		line string
		want shellInput
		err  bool
	}{
		{"   ", shellInput{Kind: shellEmpty}, false},
		{"what needs me today?", shellInput{Kind: shellText, Text: "what needs me today?"}, false},
		{"/apps", shellInput{Kind: shellSlash, Name: "apps", Args: []string{}, Text: "/apps"}, false},
		{`/Actions approve "act 1"`, shellInput{Kind: shellSlash, Name: "actions", Args: []string{"approve", "act 1"}, Text: `/Actions approve "act 1"`}, false},
		{`/legacy it\'s fine`, shellInput{Kind: shellSlash, Name: "legacy", Args: []string{"it's", "fine"}, Text: `/legacy it\'s fine`}, false},
		{`/files "open`, shellInput{}, true},
		{"/", shellInput{}, true},
	}
	for _, c := range cases {
		got, err := parseShellLine(c.line)
		if (err != nil) != c.err {
			t.Fatalf("%q: err = %v", c.line, err)
		}
		if err == nil && (got.Kind != c.want.Kind || got.Name != c.want.Name || got.Text != c.want.Text || len(got.Args) != len(c.want.Args) || (len(got.Args) > 0 && !reflect.DeepEqual(got.Args, c.want.Args))) {
			t.Errorf("%q: got %+v want %+v", c.line, got, c.want)
		}
	}
}

func TestRouteSlash(t *testing.T) {
	root, _ := NewRoot(Env{Stdout: io.Discard, Stderr: io.Discard})
	cases := []struct {
		line string
		argv []string
		own  string
		err  string
	}{
		{"/apps", []string{"apps", "list"}, "", ""},
		{"/apps info nextcloud", []string{"apps", "info", "nextcloud"}, "", ""},
		{"/approve", []string{"actions", "list", "--pending"}, "", ""},
		{"/approve act_1", []string{"actions", "approve", "act_1"}, "", ""},
		{"/deny act_1", []string{"actions", "deny", "act_1"}, "", ""},
		{"/stop", []string{"stop", "list"}, "", ""},
		{"/map", []string{"map", "packs", "list"}, "", ""},
		{"/mesh", []string{"mesh", "status"}, "", ""},
		{"/agents", []string{"agents", "status"}, "", ""},
		{"/status", []string{"status"}, "", ""},
		{"/storage disks", []string{"storage", "disks"}, "", ""},
		{"/help", nil, "help", ""},
		{"/legacy hello", nil, "legacy", ""},
		{"/quit", nil, "quit", ""},
		{"/nonsense", nil, "", "no command /nonsense"},
		{"/mcp", nil, "", "whole terminal"},
		{"/actions watch", nil, "", "keeps running"},
		{"/logs -f", nil, "", "keeps running"},
	}
	for _, c := range cases {
		in, err := parseShellLine(c.line)
		if err != nil {
			t.Fatal(err)
		}
		r, err := routeSlash(root, in)
		if c.err != "" {
			if err == nil || !strings.Contains(err.Error(), c.err) {
				t.Errorf("%s: err = %v, want %q", c.line, err, c.err)
			}
			continue
		}
		if err != nil || r.Own != c.own || (c.argv != nil && !reflect.DeepEqual(r.Argv, c.argv)) {
			t.Errorf("%s: got %+v, %v want argv %v own %q", c.line, r, err, c.argv, c.own)
		}
	}
}

// Every alias must open a command that exists, so a renamed command breaks this test, not a user.
func TestSlashAliasesExist(t *testing.T) {
	root, _ := NewRoot(Env{Stdout: io.Discard, Stderr: io.Discard})
	for name, path := range slashAliases {
		var words []string
		for _, w := range path {
			if !strings.HasPrefix(w, "-") && w != "40" {
				words = append(words, w)
			}
		}
		if c := findSub(root, words[:1]); c == nil {
			t.Errorf("/%s: no command %q", name, words[0])
		}
	}
	for _, w := range []string{"apps list", "actions approve", "actions deny", "stop list", "map packs list", "files roots", "agents status", "account spaces show", "mesh"} {
		if findSub(root, strings.Fields(w)) == nil {
			t.Errorf("alias target %q is missing from the tree", w)
		}
	}
}

func TestCompletionComesFromTheTree(t *testing.T) {
	root, _ := NewRoot(Env{Stdout: io.Discard, Stderr: io.Discard})
	paths := commandPaths(root)
	for _, want := range []string{"apps", "apps list", "actions approve", "stop list"} {
		found := false
		for _, p := range paths {
			found = found || p == want
		}
		if !found {
			t.Errorf("commandPaths lacks %q", want)
		}
	}
	got := completeSlash(root, "/", len(paths)+1) // a limit above the tree size: the whole tree, however large it grows
	if len(got) < len(paths) {
		t.Errorf("empty query lists %d, tree has %d paths", len(got), len(paths))
	}
	top := completeSlash(root, "/appr", 3)
	if len(top) == 0 || top[0] != "/approve" {
		t.Errorf("/appr -> %v, want /approve first", top)
	}
	// Fuzzy: letters in order, not only a prefix.
	if got := completeSlash(root, "/actapp", 5); len(got) == 0 || got[0] != "/actions approve" {
		t.Errorf("/actapp -> %v, want /actions approve first", got)
	}
	if got := completeSlash(root, "/zzzzqq", 5); len(got) != 0 {
		t.Errorf("no match should be empty, got %v", got)
	}
	if _, ok := fuzzyScore("ba", "ab"); ok {
		t.Error("letters out of order must not match")
	}
}

func TestHistoryFile(t *testing.T) {
	p := filepath.Join(t.TempDir(), "sub", "shell_history")
	var h []string
	h = addShellHistory(p, h, "/apps")
	h = addShellHistory(p, h, "/apps") // repeat is not stored twice
	h = addShellHistory(p, h, "what is new?\nsecond line")
	if len(h) != 2 || h[1] != "what is new? second line" {
		t.Fatalf("history = %q", h)
	}
	if got := loadShellHistory(p); !reflect.DeepEqual(got, h) {
		t.Errorf("reloaded %q want %q", got, h)
	}
	if st, err := os.Stat(p); err != nil || st.Mode().Perm() != 0o600 {
		t.Errorf("history file mode = %v, %v", st, err)
	}
}

func TestReadLegacyStream(t *testing.T) {
	in := `{"type":"sources","sources":["Files","Calendar"]}` + "\nnot json\n\n" +
		`{"type":"text","text":"Hello "}` + "\n" + `{"type":"approval","action_id":"act_9","state":"awaiting_approval"}` + "\n" +
		`{"type":"done","conversation_id":"c1"}` + "\n"
	var types []string
	var approval legacyEvent
	if err := readLegacyStream(strings.NewReader(in), func(e legacyEvent) {
		types = append(types, e.Type)
		if e.Type == "approval" {
			approval = e
		}
	}); err != nil {
		t.Fatal(err)
	}
	if !reflect.DeepEqual(types, []string{"sources", "text", "approval", "done"}) || approval.ActionID != "act_9" {
		t.Errorf("types = %v approval = %+v", types, approval)
	}
}

func TestLinkKind(t *testing.T) {
	for hub, want := range map[string]string{
		"https://onemind.local:8443": "LAN", "http://192.168.1.20:8080": "LAN", "http://127.0.0.1:1": "LAN",
		"https://box.example.net": "remote", "https://8.8.8.8": "remote", "::bad": "unknown",
	} {
		if got := linkKind(hub); got != want {
			t.Errorf("%s: %s want %s", hub, got, want)
		}
	}
}

type fakeBox struct {
	ran     [][]string
	prompts []string
	needs   int
}

func (f *fakeBox) Header(context.Context) (shellHeader, error) {
	return shellHeader{Box: "home", Hub: "https://home.local", Who: "zeus", Link: "LAN", Needs: f.needs}, nil
}
func (f *fakeBox) Needs(context.Context) (int, error)             { return f.needs, nil }
func (f *fakeBox) WatchNeeds(ctx context.Context, _ func()) error { <-ctx.Done(); return nil }
func (f *fakeBox) Run(argv []string) (string, error)              { f.ran = append(f.ran, argv); return "ok\n", nil }
func (f *fakeBox) Legacy(_ context.Context, prompt, _ string, emit func(legacyEvent)) error {
	f.prompts = append(f.prompts, prompt)
	emit(legacyEvent{Type: "done"})
	return nil
}

func typeLine(m *shellModel, s string) tea.Cmd {
	m.input.SetValue(s)
	_, cmd := m.Update(tea.KeyMsg{Type: tea.KeyEnter})
	return cmd
}

// drain runs a command (and the commands a batch holds) and returns every message produced.
func drain(cmd tea.Cmd) []tea.Msg {
	if cmd == nil {
		return nil
	}
	msg := cmd()
	if b, ok := msg.(tea.BatchMsg); ok {
		var out []tea.Msg
		for _, c := range b {
			out = append(out, drain(c)...)
		}
		return out
	}
	return []tea.Msg{msg}
}

func TestShellSlashRunsTheCommandAndTextGoesToLegacy(t *testing.T) {
	root, _ := NewRoot(Env{Stdout: io.Discard, Stderr: io.Discard})
	box := &fakeBox{}
	m := newShellModel(root, box, filepath.Join(t.TempDir(), "h"), false)

	var done *runDoneMsg
	for _, msg := range drain(typeLine(m, "/apps")) {
		if r, ok := msg.(runDoneMsg); ok {
			done = &r
		}
	}
	if done == nil || done.out != "ok\n" || !reflect.DeepEqual(box.ran, [][]string{{"apps", "list"}}) {
		t.Fatalf("slash: done=%+v ran=%v", done, box.ran)
	}
	m.Update(*done)

	typeLine(m, "what needs me today?")
	// askLegacy streams from a goroutine into m.events; wait for its end.
	deadline := 0
	for deadline < 2 {
		switch (<-m.events).(type) {
		case legacyEnd:
			deadline = 2
		default:
			deadline++
		}
	}
	if !reflect.DeepEqual(box.prompts, []string{"what needs me today?"}) {
		t.Errorf("Legacy prompts = %v", box.prompts)
	}
	if len(box.ran) != 1 {
		t.Errorf("plain text must not run a command: %v", box.ran)
	}
	if got := loadShellHistory(m.histPath); !reflect.DeepEqual(got, []string{"/apps", "what needs me today?"}) {
		t.Errorf("history = %v", got)
	}
}

func TestShellApprovalEventIsShownWithApproveAndDeny(t *testing.T) {
	root, _ := NewRoot(Env{Stdout: io.Discard, Stderr: io.Discard})
	m := newShellModel(root, &fakeBox{}, "", false)
	m.events <- pokeMsg{} // waitEvent blocks on the channel; give drain something to read
	_, cmd := m.Update(legacyMsg{legacyEvent{Type: "approval", ActionID: "act_7", State: "awaiting_approval"}})
	var printed string
	for _, msg := range drain(cmd) {
		if s := strings.TrimSpace(strings.Join(strings.Fields(sprintMsg(msg)), " ")); strings.Contains(s, "act_7") {
			printed = s
		}
	}
	if !strings.Contains(printed, "/approve act_7") || !strings.Contains(printed, "/deny act_7") {
		t.Errorf("approval line = %q", printed)
	}
}

// sprintMsg reads the text of a tea.Println message (its type is private to bubbletea).
func sprintMsg(m tea.Msg) string { return fmt.Sprintf("%+v", m) }

func TestShellHeaderShowsNeedsCount(t *testing.T) {
	root, _ := NewRoot(Env{Stdout: io.Discard, Stderr: io.Discard})
	m := newShellModel(root, &fakeBox{needs: 3}, "", false)
	m.Update(headerMsg{h: shellHeader{Box: "home", Hub: "https://home.local", Who: "zeus", Link: "LAN", Needs: 3}})
	v := m.View()
	for _, want := range []string{"OneMind", "home", "LAN", "zeus", "Needs you: 3"} {
		if !strings.Contains(v, want) {
			t.Errorf("view lacks %q:\n%s", want, v)
		}
	}
}

// The shell must never take over a pipe or a script: without a terminal the bare command is the same
// usage error as before, and --json never opens it.
func TestBareCommandWithoutTerminalIsUnchanged(t *testing.T) {
	var out, errb bytes.Buffer
	code := Run(nil, Env{Stdout: &out, Stderr: &errb, Stdin: strings.NewReader(""), Interactive: func() bool { return false }})
	if code != ExitUsage || !strings.Contains(errb.String(), "a command is required") || out.Len() != 0 {
		t.Errorf("code %d out %q err %q", code, out.String(), errb.String())
	}
	// A TTY on stdin but stdout redirected to a buffer is still not a shell.
	errb.Reset()
	code = Run(nil, Env{Stdout: &out, Stderr: &errb, Stdin: strings.NewReader(""), Interactive: func() bool { return true }})
	if code != ExitUsage || !strings.Contains(errb.String(), "a command is required") {
		t.Errorf("redirected stdout: code %d err %q", code, errb.String())
	}
	errb.Reset()
	code = Run([]string{"--json"}, Env{Stdout: &out, Stderr: &errb, Stdin: strings.NewReader(""), Interactive: func() bool { return true }})
	if code != ExitUsage {
		t.Errorf("--json bare: code %d", code)
	}
}
