// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"os"
	"path/filepath"
	"strings"
)

const shellHistoryMax = 500

// shellHistoryPath is next to the CLI config (never inside a secret file): ~/.config/onemind/shell_history.
func shellHistoryPath(configFlag string) string {
	p, err := configPath(configFlag)
	if err != nil {
		return ""
	}
	return filepath.Join(filepath.Dir(p), "shell_history")
}

func loadShellHistory(path string) []string {
	if path == "" {
		return nil
	}
	b, err := os.ReadFile(path)
	if err != nil {
		return nil
	}
	var out []string
	for _, l := range strings.Split(string(b), "\n") {
		if l = strings.TrimSpace(l); l != "" {
			out = append(out, l)
		}
	}
	if len(out) > shellHistoryMax {
		out = out[len(out)-shellHistoryMax:]
	}
	return out
}

// addShellHistory appends line unless it repeats the last entry, and saves with owner-only access.
func addShellHistory(path string, hist []string, line string) []string {
	line = strings.TrimSpace(strings.ReplaceAll(line, "\n", " "))
	if line == "" || (len(hist) > 0 && hist[len(hist)-1] == line) {
		return hist
	}
	hist = append(hist, line)
	if len(hist) > shellHistoryMax {
		hist = hist[len(hist)-shellHistoryMax:]
	}
	if path != "" {
		if os.MkdirAll(filepath.Dir(path), 0o700) == nil {
			_ = os.WriteFile(path, []byte(strings.Join(hist, "\n")+"\n"), 0o600)
		}
	}
	return hist
}
