// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"fmt"

	"github.com/spf13/cobra"
)

// networkCheckCmd is `onemind network check [TARGET]` ("Check my connection", I26): the box sends ten probes to
// TARGET (default 1.1.1.1) and the hops and loss at each come back. Owner only; it changes nothing. A box with no
// network is a plain sentence and a non-zero exit, not a stack of text.
func networkCheckCmd(a *App) *cobra.Command {
	return &cobra.Command{
		Use:     "check [TARGET]",
		Short:   "Why is it slow? Ten probes from the box to an address or name, with the hops and loss (owner; POST /v1/network/check)",
		Example: "  onemind network check\n  onemind network check example.com",
		Args:    cobra.MaximumNArgs(1),
		RunE: func(_ *cobra.Command, args []string) error {
			target := ""
			if len(args) == 1 {
				target = args[0]
			}
			c, _, err := a.client()
			if err != nil {
				return err
			}
			r, err := c.Network.Check(bg(), target)
			if err != nil {
				return err
			}
			if a.G.JSON {
				if err := printJSON(a.Stdout, r); err != nil {
					return err
				}
			}
			if !r.Ok {
				return exitWith(ExitUnreachable, "connection_check", sanitize(deref(r.Message)))
			}
			if a.G.JSON {
				return nil
			}
			rows := make([][]string, 0, len(r.Hops))
			for _, h := range r.Hops {
				host := sanitize(h.Host)
				if h.Host == "???" {
					host = "no answer"
				}
				rows = append(rows, []string{fmt.Sprint(h.N), host, fmt.Sprintf("%g%%", h.LossPct), ms(h.AvgMs), ms(h.WorstMs)})
			}
			if err := table(a.Stdout, "HOP\tADDRESS\tLOST\tAVERAGE\tSLOWEST", rows); err != nil {
				return err
			}
			if n := derefInt(r.Dropped); n > 0 {
				fmt.Fprintf(a.Stderr, "onemind: warning: %d hop(s) left out because the box reported something that did not check out\n", n)
			}
			return nil
		},
	}
}

func ms(v *float32) string {
	if v == nil {
		return ""
	}
	return fmt.Sprintf("%.1f ms", *v)
}
