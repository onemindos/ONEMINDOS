// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"errors"
	"fmt"
	"net/http"

	"github.com/spf13/cobra"

	onemind "github.com/onemindos/onemindos/sdk/go"
)

func statusCommands(a *App) []*cobra.Command {
	var usage bool
	cmd := &cobra.Command{
		Use:   "status",
		Short: "One-screen health of the current box (--usage: CPU, memory and disk per machine and app)",
		Args:  cobra.NoArgs,
		RunE: func(*cobra.Command, []string) error {
			c, _, err := a.client()
			if err != nil {
				return err
			}
			ctx := bg()
			if usage {
				return a.printUsage(c)
			}
			inst, err := c.Instance.Get(ctx)
			if err != nil {
				return err
			}
			nodes, err := c.Nodes.List(ctx)
			if err != nil {
				return err
			}
			counts := map[string]int{"online": 0, "stale": 0, "offline": 0}
			for _, n := range nodes {
				counts[n.Status]++
			}
			var pending *int
			if acts, err := c.Actions.ListAll(ctx, onemind.ActionsQuery{State: "awaiting_approval", Limit: 500}, 0); err == nil {
				p := 0
				for _, x := range acts {
					if x.State == "awaiting_approval" {
						p++
					}
				}
				pending = &p
			}
			// FD-01: the gateway's own needs-attention view. An older hub (404) or a principal that may not
			// read it (403) keeps the lines below; any other failure is shown, never read as "fine".
			var attn *onemind.StatusView
			if v, err := c.Status.Get(ctx); err == nil {
				attn = v
			} else if !errors.Is(err, onemind.ErrPermissionDenied) && !errors.Is(err, onemind.ErrNotFound) {
				return err
			}
			var audit map[string]any
			if v, err := c.Audit.Verify(ctx); err == nil {
				audit = map[string]any{"ok": v.Ok, "records": v.Records, "head": v.Head, "first_bad_seq": v.FirstBadSeq}
			} else if !errors.Is(err, onemind.ErrPermissionDenied) && !errors.Is(err, onemind.ErrNotFound) {
				return err
			}
			enc, encErr := diskEncryption(c)
			if a.G.JSON {
				var acts any
				if pending != nil {
					acts = map[string]int{"awaiting_approval": *pending}
				}
				return printJSON(a.Stdout, map[string]any{
					"schema": "onemind.cli.status/v1", "hub": c.BaseURL(), "instance": inst, "nodes": counts,
					"actions": acts, "update": nil, "backup": nil, "audit": audit, "attention": attn,
					"encryption": enc,
				})
			}
			hubNode := dash(deref(inst.HubNodeId))
			lines := [][2]string{
				{"Box", fmt.Sprintf("%s · OneMind %s · hub node %s", inst.Name, inst.Version, hubNode)},
				{"Nodes", fmt.Sprintf("%d online · %d stale · %d offline", counts["online"], counts["stale"], counts["offline"])},
			}
			if pending != nil {
				hint := ""
				if *pending > 0 {
					hint = "  → onemind actions list --pending"
				}
				lines = append(lines, [2]string{"Approvals", fmt.Sprintf("%d waiting%s", *pending, hint)})
			}
			if attn != nil {
				lines = append(lines, attentionLines(attn)...)
			} else {
				lines = append(lines, [2]string{"Updates", "not available over the API yet (on the box: onemind update status)"},
					[2]string{"Backups", "not available on this box"})
			}
			if l, ok := encryptionLine(enc, encErr); ok {
				lines = append(lines, l)
			}
			switch {
			case audit == nil:
				lines = append(lines, [2]string{"Audit", "not visible to this principal"})
			case audit["ok"] == true:
				head := audit["head"].(*onemind.AuditHead)
				seq, h := 0, ""
				if head != nil {
					seq, h = head.Seq, head.Hash
					if len(h) > 12 {
						h = h[:12] + "…"
					}
				}
				lines = append(lines, [2]string{"Audit", fmt.Sprintf("seq %d, chain ok (sha256:%s)", seq, h)})
			default:
				lines = append(lines, [2]string{"Audit", fmt.Sprintf("CHAIN BROKEN at seq %v: run onemind audit verify", *audit["first_bad_seq"].(*int))})
			}
			return kv(a.Stdout, lines)
		},
	}
	cmd.Flags().BoolVar(&usage, "usage", false, "show live CPU, memory and disk per machine and per app (GET /v1/usage)")
	return []*cobra.Command{cmd}
}

// attentionLines is the "needs attention" block of `onemind status` (FD-01). The overall state comes
// first, then each source with its state and when the gateway read it; a source it could not read
// says "unknown", never "ok".
func attentionLines(v *onemind.StatusView) [][2]string {
	out := [][2]string{{"Needs attention", string(v.State) + " (read " + v.ObservedAt + ")"}}
	for _, s := range []struct {
		name string
		src  onemind.SourceStatus
	}{
		{"Alerts", v.Alerts}, {"Approvals", v.Approvals}, {"Apps", v.Apps}, {"Storage", v.Storage},
		{"Backups", v.Backups}, {"Updates", v.Updates}, {"Mesh", v.Mesh},
	} {
		when := "not read"
		if s.src.ObservedAt != nil {
			when = "read " + *s.src.ObservedAt
		}
		out = append(out, [2]string{"  " + s.name, fmt.Sprintf("%s: %s (%s)", string(s.src.State), s.src.Summary, when)})
	}
	return out
}

// diskEncryption is GET /v1/storage `encryption` (rv7 OS-05): what the data disk's encryption protects in the
// box's current state. nil with no error when the box reported nothing, the hub is older (404) or this principal
// may not read it (403).
func diskEncryption(c *onemind.Client) (*onemind.DiskEncryption, error) {
	var v struct {
		Encryption *onemind.DiskEncryption `json:"encryption"`
	}
	if err := c.Do(bg(), http.MethodGet, "/v1/storage", nil, &v); err != nil {
		if errors.Is(err, onemind.ErrPermissionDenied) || errors.Is(err, onemind.ErrNotFound) {
			return nil, nil
		}
		return nil, err
	}
	return v.Encryption, nil
}

// encryptionLine is the "Encryption" line of `onemind status`. A read that failed says so; it never claims
// the disk is protected.
func encryptionLine(enc *onemind.DiskEncryption, err error) ([2]string, bool) {
	switch {
	case err != nil:
		return [2]string{"Encryption", "unknown: could not read it (" + err.Error() + ")"}, true
	case enc == nil:
		return [2]string{}, false
	case enc.ResealedAt != nil:
		return [2]string{"Encryption", enc.Summary + " (TPM re-sealed " + *enc.ResealedAt + ")"}, true
	}
	return [2]string{"Encryption", enc.Summary}, true
}
