// SPDX-License-Identifier: Apache-2.0

package cli

// `onemind` with no arguments on a terminal opens the OneMind shell (K1): the box, who you are, what
// needs you, and one prompt. Slash commands run the same commands as the command line; plain
// sentences go to Legacy, whose answer streams in with its sources; anything Legacy wants to change
// arrives as an approval request that the owner approves or refuses with /approve and /deny.
// Libraries are the Debian trixie packages (bubbletea 0.27, bubbles 0.18, lipgloss 0.12). Pipes,
// --json and every named subcommand never reach this file.

import (
	"context"
	"fmt"
	"os"
	"strings"

	"github.com/charmbracelet/bubbles/textinput"
	tea "github.com/charmbracelet/bubbletea"
	"github.com/charmbracelet/lipgloss"
	"github.com/spf13/cobra"
	"golang.org/x/term"
)

const shellLogo = "◉ OneMind"

// shellWanted is true only for a person at a terminal: stdin and stdout are both TTYs, no --json.
func (a *App) shellWanted() bool {
	if a.G.JSON || a.G.Quiet || a.G.TokenStdin || !a.Interactive() {
		return false
	}
	f, ok := a.Stdout.(*os.File)
	return ok && term.IsTerminal(int(f.Fd()))
}

func (a *App) runShell(root *cobra.Command) error {
	m := newShellModel(root, liveShell{a}, shellHistoryPath(a.G.ConfigFile), !a.G.NoColor)
	p := tea.NewProgram(m, tea.WithOutput(a.Stdout))
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()
	m.ctx = ctx
	_, err := p.Run()
	return err
}

type (
	headerMsg struct {
		h   shellHeader
		err error
	}
	needsMsg   struct{ n int }
	runDoneMsg struct {
		out string
		err error
	}
	legacyMsg struct{ ev legacyEvent }
	legacyEnd struct{ err error }
	pokeMsg   struct{}
)

type shellModel struct {
	ctx      context.Context
	root     *cobra.Command
	be       shellBackend
	input    textinput.Model
	hist     []string
	histPos  int
	histPath string
	color    bool

	header     shellHeader
	loaded     bool
	busy       bool
	partial    strings.Builder // Legacy's answer so far
	sources    []string
	conv       string
	events     chan tea.Msg
	cancelTurn context.CancelFunc
	suggest    []string
	sugIdx     int
	quit       bool
}

func newShellModel(root *cobra.Command, be shellBackend, histPath string, color bool) *shellModel {
	ti := textinput.New()
	ti.Prompt = "› "
	ti.Placeholder = "ask Legacy anything, or type / for commands"
	ti.CharLimit = 3000
	ti.Focus()
	h := loadShellHistory(histPath)
	return &shellModel{ctx: context.Background(), root: root, be: be, input: ti, hist: h, histPos: len(h),
		histPath: histPath, color: color, events: make(chan tea.Msg, 64)}
}

func (m *shellModel) style(s lipgloss.Style) lipgloss.Style {
	if !m.color {
		return lipgloss.NewStyle()
	}
	return s
}

func (m *shellModel) Init() tea.Cmd {
	return tea.Batch(textinput.Blink, m.loadHeader(), m.watch(), m.waitEvent())
}

func (m *shellModel) loadHeader() tea.Cmd {
	return func() tea.Msg { h, err := m.be.Header(m.ctx); return headerMsg{h, err} }
}

func (m *shellModel) watch() tea.Cmd {
	return func() tea.Msg {
		go func() {
			_ = m.be.WatchNeeds(m.ctx, func() {
				select {
				case m.events <- pokeMsg{}:
				default:
				}
			})
		}()
		return nil
	}
}

// waitEvent delivers the next message from background work (Legacy lines, action changes).
func (m *shellModel) waitEvent() tea.Cmd {
	return func() tea.Msg { return <-m.events }
}

func (m *shellModel) Update(msg tea.Msg) (tea.Model, tea.Cmd) {
	switch msg := msg.(type) {
	case headerMsg:
		m.loaded = true
		m.header = msg.h
		if msg.err != nil {
			return m, tea.Println(m.style(lipgloss.NewStyle().Foreground(lipgloss.Color("3"))).Render("Could not read the box: " + sanitize(msg.err.Error()) + " (run `onemind login --hub URL`)"))
		}
		return m, nil
	case pokeMsg:
		return m, tea.Batch(m.waitEvent(), func() tea.Msg {
			n, err := m.be.Needs(m.ctx)
			if err != nil {
				return nil
			}
			return needsMsg{n}
		})
	case needsMsg:
		m.header.Needs = msg.n
		return m, nil
	case runDoneMsg:
		m.busy = false
		out := strings.TrimRight(sanitize(msg.out), "\n")
		if msg.err != nil {
			out += "\n" + m.style(lipgloss.NewStyle().Foreground(lipgloss.Color("1"))).Render(sanitize(msg.err.Error()))
		}
		return m, tea.Batch(tea.Println(strings.TrimLeft(out, "\n")), func() tea.Msg {
			n, err := m.be.Needs(m.ctx)
			if err != nil {
				return nil
			}
			return needsMsg{n}
		})
	case legacyMsg:
		return m.onLegacy(msg.ev)
	case legacyEnd:
		m.busy, m.cancelTurn = false, nil
		if msg.err != nil && m.ctx.Err() == nil && !strings.Contains(msg.err.Error(), "context canceled") {
			return m, tea.Println("Legacy: " + sanitize(msg.err.Error()))
		}
		return m, nil
	case tea.KeyMsg:
		return m.onKey(msg)
	}
	var cmd tea.Cmd
	m.input, cmd = m.input.Update(msg)
	return m, cmd
}

func (m *shellModel) onLegacy(ev legacyEvent) (tea.Model, tea.Cmd) {
	switch ev.Type {
	case "sources":
		m.sources = ev.Sources
	case "text":
		m.partial.WriteString(sanitize(ev.Text))
	case "approval":
		line := fmt.Sprintf("Legacy asked to change something. Request %s is %s.\n  /approve %s to allow it, /deny %s to refuse (you decide; Legacy cannot).",
			sanitize(ev.ActionID), sanitize(ev.State), sanitize(ev.ActionID), sanitize(ev.ActionID))
		return m, tea.Batch(m.waitEvent(), tea.Println(line), func() tea.Msg { return pokeMsg{} })
	case "error":
		m.busy = false
		return m, tea.Batch(m.waitEvent(), tea.Println("Legacy: "+sanitize(ev.Message)))
	case "done":
		if ev.ConversationID != "" {
			m.conv = ev.ConversationID
		}
		out := strings.TrimSpace(m.partial.String())
		if len(m.sources) > 0 {
			clean := make([]string, len(m.sources))
			for i, s := range m.sources {
				clean[i] = sanitize(s)
			}
			out += "\n" + m.style(lipgloss.NewStyle().Faint(true)).Render("sources: "+strings.Join(clean, ", "))
		}
		m.partial.Reset()
		m.sources = nil
		m.busy = false
		return m, tea.Batch(m.waitEvent(), tea.Println(out))
	}
	return m, m.waitEvent()
}

func (m *shellModel) onKey(k tea.KeyMsg) (tea.Model, tea.Cmd) {
	switch k.Type {
	case tea.KeyCtrlC:
		if m.cancelTurn != nil { // first Ctrl-C stops a running Legacy turn
			m.cancelTurn()
			m.cancelTurn, m.busy = nil, false
			m.partial.Reset()
			return m, tea.Println("(stopped waiting for Legacy)")
		}
		return m, tea.Quit
	case tea.KeyCtrlD:
		return m, tea.Quit
	case tea.KeyTab:
		if len(m.suggest) > 0 {
			m.input.SetValue(m.suggest[m.sugIdx%len(m.suggest)] + " ")
			m.input.CursorEnd()
			m.sugIdx++
			return m, nil
		}
	case tea.KeyUp:
		if m.histPos > 0 {
			m.histPos--
			m.input.SetValue(m.hist[m.histPos])
			m.input.CursorEnd()
		}
		return m, nil
	case tea.KeyDown:
		if m.histPos < len(m.hist) {
			m.histPos++
			v := ""
			if m.histPos < len(m.hist) {
				v = m.hist[m.histPos]
			}
			m.input.SetValue(v)
			m.input.CursorEnd()
		}
		return m, nil
	case tea.KeyEnter:
		return m.submit()
	}
	var cmd tea.Cmd
	m.input, cmd = m.input.Update(k)
	v := m.input.Value()
	if strings.HasPrefix(v, "/") && !strings.Contains(v, " ") {
		m.suggest, m.sugIdx = completeSlash(m.root, v, 5), 0
	} else {
		m.suggest = nil
	}
	return m, cmd
}

func (m *shellModel) submit() (tea.Model, tea.Cmd) {
	line := m.input.Value()
	m.input.SetValue("")
	m.suggest = nil
	in, err := parseShellLine(line)
	if err != nil {
		return m, tea.Println(err.Error())
	}
	if in.Kind == shellEmpty {
		return m, nil
	}
	if m.busy {
		return m, tea.Println("(still working; Ctrl-C stops waiting)")
	}
	m.hist = addShellHistory(m.histPath, m.hist, line)
	m.histPos = len(m.hist)
	echo := tea.Println(m.style(lipgloss.NewStyle().Bold(true)).Render("› " + sanitize(in.Text)))
	if in.Kind == shellText {
		return m, tea.Batch(echo, m.askLegacy(in.Text))
	}
	route, err := routeSlash(m.root, in)
	if err != nil {
		return m, tea.Batch(echo, tea.Println(err.Error()))
	}
	switch route.Own {
	case "help":
		return m, tea.Batch(echo, tea.Println(shellHelp(m.root)))
	case "quit", "exit":
		return m, tea.Quit
	case "clear":
		return m, tea.ClearScreen
	case "legacy":
		if len(in.Args) == 0 {
			return m, tea.Batch(echo, tea.Println("/legacy TEXT asks Legacy, the same as typing a sentence. (Legacy contacts: /legacy-contacts is `onemind legacy`.)"))
		}
		return m, tea.Batch(echo, m.askLegacy(strings.Join(in.Args, " ")))
	}
	m.busy = true
	argv := route.Argv
	return m, tea.Batch(echo, func() tea.Msg { out, err := m.be.Run(argv); return runDoneMsg{out, err} })
}

func (m *shellModel) askLegacy(prompt string) tea.Cmd {
	m.busy = true
	ctx, cancel := context.WithCancel(m.ctx)
	m.cancelTurn = cancel
	conv := m.conv
	events := m.events
	go func() {
		err := m.be.Legacy(ctx, prompt, conv, func(ev legacyEvent) { events <- legacyMsg{ev} })
		events <- legacyEnd{err}
	}()
	return nil
}

func (m *shellModel) View() string {
	if m.quit {
		return ""
	}
	var b strings.Builder
	b.WriteString(m.banner() + "\n")
	if m.partial.Len() > 0 {
		b.WriteString(m.partial.String() + "\n")
	} else if m.busy {
		b.WriteString(m.style(lipgloss.NewStyle().Faint(true)).Render("working…") + "\n")
	}
	b.WriteString(m.input.View())
	if len(m.suggest) > 0 {
		b.WriteString("\n" + m.style(lipgloss.NewStyle().Faint(true)).Render("Tab: "+strings.Join(m.suggest, "  ")))
	}
	return b.String()
}

func (m *shellModel) banner() string {
	logo := m.style(lipgloss.NewStyle().Bold(true).Foreground(lipgloss.Color("5"))).Render(shellLogo)
	if !m.loaded {
		return logo + "  connecting…"
	}
	h := m.header
	box := h.Box
	if box == "" {
		box = "no box selected"
	}
	who := h.Who
	if who == "" {
		who = "signed in"
	}
	needs := m.style(lipgloss.NewStyle().Faint(true)).Render("Needs you: 0")
	if h.Needs > 0 {
		needs = m.style(lipgloss.NewStyle().Bold(true).Foreground(lipgloss.Color("3"))).Render(fmt.Sprintf("Needs you: %d  (/approve)", h.Needs))
	}
	link := h.Link
	if link == "" {
		link = "unknown"
	}
	return fmt.Sprintf("%s  %s\n%s · %s · %s\n%s", logo, sanitize(box), link, sanitize(h.Hub), sanitize(who), needs)
}

func shellHelp(root *cobra.Command) string {
	var b strings.Builder
	b.WriteString("Type a sentence to ask Legacy. Anything it wants to change becomes an approval request.\n")
	b.WriteString("Slash commands (Tab completes, Up/Down is history, Ctrl-C leaves):\n")
	for _, w := range []string{"apps", "spaces", "approve", "deny", "stop", "map", "files", "logs", "mesh", "agents", "legacy", "help"} {
		b.WriteString("  /" + w + "\n")
	}
	b.WriteString("Every command works too: /status, /actions list, /storage disks ... (" + fmt.Sprint(len(commandPaths(root))) + " in all).")
	return b.String()
}
