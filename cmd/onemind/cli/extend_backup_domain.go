// SPDX-License-Identifier: Apache-2.0

package cli

// Backup, kit and domain writes that had a route and no command: take a backup destination away,
// confirm the printed emergency kit, re-check a domain and remove one.
//
// Removing a destination changes where your copies go, so it is a request that waits for an owner
// (this command never approves it). Confirming the kit is the owner proving the printed page is in
// hand: the gateway checks the words and nothing else is changed. Domain check and remove act at once
// for an owner, and removal asks for --yes.

import (
	"bufio"
	"fmt"
	"io"
	"net/http"
	"sort"
	"strings"

	"github.com/spf13/cobra"
)

func init() {
	extend(backupDestinationRemoveCommands, "backup", "copy")
	extend(kitConfirmCommands, "recovery", "kit")
	extend(domainCheckRemoveCommands, "domain")
}

func backupDestinationRemoveCommands(a *App) []*cobra.Command {
	var reason string
	c := &cobra.Command{
		Use:   "remove DESTINATION_ID",
		Short: "Request taking a backup destination away (DELETE /v1/backups/destinations/ID), an owner approves it",
		Args:  cobra.ExactArgs(1),
		RunE: func(_ *cobra.Command, args []string) error {
			return a.requestWrite("removing backup destination "+args[0], http.MethodDelete, idPath("/v1/backups/destinations/{dest_id}", args[0])+query("reason", reason), nil)
		},
	}
	c.Flags().StringVar(&reason, "reason", "", "why, kept in the history")
	return []*cobra.Command{c}
}

func kitConfirmCommands(a *App) []*cobra.Command {
	var answers []string
	var fromStdin bool
	var fingerprint string
	c := &cobra.Command{
		Use:   "confirm --answer POSITION=WORD ...",
		Short: "Prove you hold the printed kit by typing the words it asks for (POST /v1/backups/kit/confirm)",
		Args:  cobra.NoArgs,
		RunE: func(cmd *cobra.Command, _ []string) error {
			if fromStdin {
				sc := bufio.NewScanner(io.LimitReader(a.Stdin, 1<<16))
				for sc.Scan() {
					if line := strings.TrimSpace(sc.Text()); line != "" {
						answers = append(answers, line)
					}
				}
			}
			if len(answers) == 0 {
				return usageErr(cmd, "give the words the kit asks for: --answer 3=word (repeat), or --answers-stdin with one POSITION=WORD per line")
			}
			given := map[string]any{}
			for _, s := range answers {
				pos, word, ok := strings.Cut(s, "=")
				pos, word = strings.TrimSpace(pos), strings.TrimSpace(word)
				if !ok || pos == "" || word == "" {
					return usageErr(cmd, "each answer is POSITION=WORD, like 3=lantern")
				}
				given[pos] = word
			}
			body := map[string]any{"answers": given}
			if fingerprint != "" {
				body["fingerprint"] = fingerprint
			}
			v, err := a.gwDo(http.MethodPost, "/v1/backups/kit/confirm", body)
			if err != nil {
				return err
			}
			m := obj(v)
			return a.printDone(v, "Kit %s. Fingerprint %s.", str(m["state"]), dash(str(m["fingerprint"])))
		},
	}
	c.Flags().StringArrayVar(&answers, "answer", nil, "POSITION=WORD from the printed kit (repeat)")
	c.Flags().BoolVar(&fromStdin, "answers-stdin", false, "read POSITION=WORD lines from standard input, so the words stay out of your shell history")
	c.Flags().StringVar(&fingerprint, "fingerprint", "", "the kit's 16-character fingerprint, to be sure it is this kit")
	return []*cobra.Command{c}
}

func domainCheckRemoveCommands(a *App) []*cobra.Command {
	check := &cobra.Command{
		Use:   "check DOMAIN",
		Short: "Check now whether the DNS records for a domain are in place (POST /v1/domains/DOMAIN/check)",
		Args:  cobra.ExactArgs(1),
		RunE: func(_ *cobra.Command, args []string) error {
			v, err := a.gwDo(http.MethodPost, idPath("/v1/domains/{domain}/check", args[0]), map[string]any{})
			if err != nil {
				return err
			}
			return a.withJSONOrText(v, func(w io.Writer, v any) error {
				m := obj(v)
				keys := make([]string, 0, len(m))
				for k := range m {
					keys = append(keys, k)
				}
				sort.Strings(keys)
				pairs := [][2]string{{"domain", sanitize(args[0])}}
				for _, k := range keys {
					switch m[k].(type) {
					case string, bool, float64:
						pairs = append(pairs, [2]string{strings.ReplaceAll(k, "_", " "), sanitize(fmt.Sprint(m[k]))})
					}
				}
				return kv(w, pairs)
			})
		},
	}
	var yes bool
	remove := &cobra.Command{
		Use:   "remove DOMAIN --yes",
		Short: "Remove a domain and its names from this box (DELETE /v1/domains/DOMAIN)",
		Args:  cobra.ExactArgs(1),
		RunE: func(cmd *cobra.Command, args []string) error {
			if err := requireYes(cmd, yes, "removing "+args[0]+" takes its names offline"); err != nil {
				return err
			}
			if _, err := a.gwDo(http.MethodDelete, idPath("/v1/domains/{domain}", args[0]), nil); err != nil {
				return err
			}
			return a.printDone(map[string]any{"domain": args[0], "removed": true}, "Removed %s.", sanitize(args[0]))
		},
	}
	remove.Flags().BoolVar(&yes, "yes", false, "confirm the removal")
	return []*cobra.Command{check, remove}
}
