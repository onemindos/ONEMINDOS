package cli

import (
	"io"
	"testing"

	"github.com/spf13/cobra"
)

func TestZZNoDuplicateSiblingCommands(t *testing.T) {
	root, _ := NewRoot(Env{Stdout: io.Discard, Stderr: io.Discard})
	var walk func(c *cobra.Command)
	walk = func(c *cobra.Command) {
		seen := map[string]bool{}
		for _, s := range c.Commands() {
			for _, n := range append([]string{s.Name()}, s.Aliases...) {
				if seen[n] {
					t.Errorf("duplicate command %q under %q", n, c.CommandPath())
				}
				seen[n] = true
			}
			walk(s)
		}
	}
	walk(root)
}
