// SPDX-License-Identifier: Apache-2.0

package cli

// The OneMind shell's line handling (K1). Everything here is pure: parsing what was typed, routing a
// slash command to a command of the cobra tree, and fuzzy completion generated from that same tree,
// so every existing command is reachable and nothing is listed by hand that the tree does not have.

import (
	"errors"
	"fmt"
	"sort"
	"strings"
	"unicode"

	"github.com/spf13/cobra"
)

type shellKind int

const (
	shellEmpty shellKind = iota
	shellSlash           // "/apps list"
	shellText            // a plain sentence: goes to Legacy
)

type shellInput struct {
	Kind shellKind
	Name string   // slash command word without the slash
	Args []string // words after it
	Text string   // the trimmed line
}

// parseShellLine splits a typed line. Slash lines are split into shell-style words (single and double
// quotes, backslash escapes); anything else is kept whole as text for Legacy.
func parseShellLine(line string) (shellInput, error) {
	text := strings.TrimSpace(line)
	if text == "" {
		return shellInput{Kind: shellEmpty}, nil
	}
	if !strings.HasPrefix(text, "/") {
		return shellInput{Kind: shellText, Text: text}, nil
	}
	words, err := splitWords(text[1:])
	if err != nil {
		return shellInput{}, err
	}
	if len(words) == 0 {
		return shellInput{}, errors.New("type a command after /, or /help")
	}
	return shellInput{Kind: shellSlash, Name: strings.ToLower(words[0]), Args: words[1:], Text: text}, nil
}

func splitWords(s string) ([]string, error) {
	var words []string
	var cur strings.Builder
	var quote rune
	inWord := false
	esc := false
	for _, r := range s {
		switch {
		case esc:
			cur.WriteRune(r)
			esc = false
		case r == '\\' && quote != '\'':
			esc, inWord = true, true
		case quote != 0:
			if r == quote {
				quote = 0
			} else {
				cur.WriteRune(r)
			}
		case r == '"' || r == '\'':
			quote, inWord = r, true
		case unicode.IsSpace(r):
			if inWord {
				words = append(words, cur.String())
				cur.Reset()
				inWord = false
			}
		default:
			cur.WriteRune(r)
			inWord = true
		}
	}
	if quote != 0 {
		return nil, errors.New("a quote is not closed")
	}
	if esc {
		cur.WriteRune('\\')
	}
	if inWord {
		words = append(words, cur.String())
	}
	return words, nil
}

// slashAliases are the short names the founder asked for. path is the command they open; a first
// argument that is itself a subcommand of the aliased group wins (/apps info X is `apps info X`).
var slashAliases = map[string][]string{
	"apps":    {"apps", "list"},
	"spaces":  {"account", "spaces", "show"},
	"approve": {"actions", "approve"},
	"deny":    {"actions", "deny"},
	"stop":    {"stop", "list"},
	"map":     {"map", "packs", "list"},
	"files":   {"files", "roots"},
	"logs":    {"logs", "--tail", "40"},
	"mesh":    {"mesh", "status"},
	"agents":  {"agents", "status"},
}

// shellOwnWords are handled by the shell itself, not by a cobra command.
var shellOwnWords = []string{"help", "legacy", "quit", "exit", "clear"}

// shellRoute is what a slash line means.
type shellRoute struct {
	Argv []string // run this command of the tree
	Own  string   // or this shell word (help, legacy, quit, exit, clear)
}

// routeSlash turns a parsed slash line into a command of the tree. Commands that never end (follow
// modes, watch) or read the terminal (the MCP bridge) are refused: the shell prompt owns the screen.
func routeSlash(root *cobra.Command, in shellInput) (shellRoute, error) {
	for _, w := range shellOwnWords {
		if in.Name == w {
			return shellRoute{Own: w}, nil
		}
	}
	var argv []string
	if alias, ok := slashAliases[in.Name]; ok {
		argv = append(argv, alias...)
		grp := 1 // how many leading words name the group (/spaces lives under `account spaces`)
		if alias[0] == "account" {
			grp = 2
		}
		switch {
		case in.Name == "approve" && len(in.Args) == 0:
			argv = []string{"actions", "list", "--pending"} // nothing named: show what waits
		case len(in.Args) > 0 && findSub(root, append(append([]string{}, alias[:grp]...), in.Args[0])) != nil:
			argv = append(append([]string{}, alias[:grp]...), in.Args...) // /apps info X is `apps info X`
		default:
			argv = append(argv, in.Args...)
		}
	} else {
		if findSub(root, []string{in.Name}) == nil {
			return shellRoute{}, fmt.Errorf("no command /%s: try /help or press Tab", in.Name)
		}
		argv = append([]string{in.Name}, in.Args...)
	}
	if argv[0] == "mcp" || argv[0] == "bridge" || argv[0] == "login" {
		return shellRoute{}, fmt.Errorf("/%s needs the whole terminal: run `onemind %s` outside the shell", in.Name, argv[0])
	}
	for _, w := range argv[1:] {
		if w == "-f" || w == "--follow" || w == "watch" || w == "--token-stdin" {
			return shellRoute{}, fmt.Errorf("%q keeps running or reads the terminal: run it outside the shell", w)
		}
	}
	return shellRoute{Argv: argv}, nil
}

func findSub(root *cobra.Command, path []string) *cobra.Command {
	c := root
	for _, p := range path {
		var next *cobra.Command
		for _, s := range c.Commands() {
			if s.Name() == p || s.HasAlias(p) {
				next = s
				break
			}
		}
		if next == nil {
			return nil
		}
		c = next
	}
	return c
}

// commandPaths lists every visible command path of the tree ("apps list", "actions approve"), sorted.
func commandPaths(root *cobra.Command) []string {
	var out []string
	var walk func(c *cobra.Command, prefix string)
	walk = func(c *cobra.Command, prefix string) {
		for _, s := range c.Commands() {
			if s.Hidden || s.Name() == "help" || s.Name() == "completion" {
				continue
			}
			p := strings.TrimSpace(prefix + " " + s.Name())
			out = append(out, p)
			walk(s, p)
		}
	}
	walk(root, "")
	sort.Strings(out)
	return out
}

// fuzzyScore scores query as a case-insensitive subsequence of cand; higher is better, ok=false when
// the letters do not all appear in order. A prefix match and word-start letters score higher.
func fuzzyScore(query, cand string) (score int, ok bool) {
	q, c := []rune(strings.ToLower(query)), []rune(strings.ToLower(cand))
	if len(q) == 0 {
		return 0, true
	}
	qi, last := 0, -2
	for i, r := range c {
		if qi < len(q) && r == q[qi] {
			score += 1
			if i == last+1 {
				score += 3 // consecutive
			}
			if i == 0 || c[i-1] == ' ' || c[i-1] == '-' {
				score += 5 // start of a word
			}
			last = i
			qi++
		}
	}
	if qi < len(q) {
		return 0, false
	}
	if strings.HasPrefix(string(c), string(q)) {
		score += 20
	}
	return score - len(c)/8, true
}

// completeSlash returns up to max completions for what follows the slash, best first. Candidates are
// the shell's own words, the aliases and every command path of the tree.
func completeSlash(root *cobra.Command, typed string, max int) []string {
	typed = strings.TrimPrefix(typed, "/")
	seen := map[string]bool{}
	var cands []string
	add := func(s string) {
		if !seen[s] {
			seen[s] = true
			cands = append(cands, s)
		}
	}
	for _, w := range shellOwnWords {
		add(w)
	}
	aliasNames := make([]string, 0, len(slashAliases))
	for k := range slashAliases {
		aliasNames = append(aliasNames, k)
	}
	sort.Strings(aliasNames)
	for _, k := range aliasNames {
		add(k)
	}
	for _, p := range commandPaths(root) {
		add(p)
	}
	type scored struct {
		s     string
		score int
	}
	var hits []scored
	for _, c := range cands {
		if sc, ok := fuzzyScore(typed, c); ok {
			hits = append(hits, scored{c, sc})
		}
	}
	sort.SliceStable(hits, func(i, j int) bool { return hits[i].score > hits[j].score })
	if len(hits) > max {
		hits = hits[:max]
	}
	out := make([]string, len(hits))
	for i, h := range hits {
		out[i] = "/" + h.s
	}
	return out
}
