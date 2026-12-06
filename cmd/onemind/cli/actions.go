// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"net/http"
	"net/url"
	"os"
	"os/signal"
	"sort"
	"strings"
	"time"

	"github.com/spf13/cobra"

	onemind "github.com/onemindos/onemindos/sdk/go"
)

func actionsCommands(a *App) []*cobra.Command {
	acts := &cobra.Command{Use: "actions", Short: "The approval queue: requests, decisions and outcomes"}
	var pending bool
	var state, by string
	var limit int
	list := &cobra.Command{
		Use:   "list",
		Short: "Actions, newest first (GET /v1/actions; state is filtered by the gateway, --by here)",
		Args:  cobra.NoArgs,
		RunE: func(*cobra.Command, []string) error {
			c, _, err := a.client()
			if err != nil {
				return err
			}
			if pending {
				state = "awaiting_approval"
			}
			// The gateway pages and filters by state; follow every page so the list is still complete.
			all, err := c.Actions.ListAll(bg(), onemind.ActionsQuery{State: state, Limit: 500}, 0)
			if err != nil {
				return err
			}
			sort.SliceStable(all, func(i, j int) bool { return all[i].CreatedAt > all[j].CreatedAt })
			var kept []onemind.Action
			for _, x := range all {
				if (state == "" || x.State == state) && (by == "" || x.RequestedBy.Id == by || x.RequestedBy.Kind+":"+x.RequestedBy.Id == by) {
					kept = append(kept, x)
				}
			}
			if limit > 0 && len(kept) > limit {
				kept = kept[:limit]
			}
			if a.G.JSON {
				if kept == nil {
					kept = []onemind.Action{}
				}
				return printJSON(a.Stdout, kept)
			}
			now := time.Now()
			var rows [][]string
			for _, x := range kept {
				target, _ := x.Params["app_id"].(string)
				rows = append(rows, []string{x.Id, x.Type, target, x.RequestedBy.Kind + ":" + x.RequestedBy.Id,
					age(x.CreatedAt, now), x.State, in(x.ExpiresAt, now)})
			}
			return table(a.Stdout, "ID\tTYPE\tTARGET\tREQUESTED BY\tAGE\tSTATE\tEXPIRES", rows)
		},
	}
	list.Flags().BoolVar(&pending, "pending", false, "only actions waiting for approval")
	list.Flags().StringVar(&state, "state", "", "only this state")
	list.Flags().StringVar(&by, "by", "", "only requests by this principal (id or kind:id)")
	list.Flags().IntVar(&limit, "limit", 0, "at most N")

	info := &cobra.Command{
		Use:   "info ACTION_ID",
		Short: "One action, with the requester's note marked as untrusted",
		Args:  cobra.ExactArgs(1),
		RunE: func(_ *cobra.Command, args []string) error {
			c, _, err := a.client()
			if err != nil {
				return err
			}
			if a.G.JSON {
				var raw any
				if err := c.Do(bg(), http.MethodGet, "/v1/actions/"+url.PathEscape(args[0]), nil, &raw); err != nil {
					return err
				}
				return printJSON(a.Stdout, raw)
			}
			x, err := c.Actions.Get(bg(), args[0])
			if err != nil {
				return err
			}
			a.showAction(c, x)
			return nil
		},
	}
	var yes bool
	var acceptLicence, acceptScan string
	decide := func(verb string) *cobra.Command {
		cmd := &cobra.Command{
			Use:   verb + " ACTION_ID",
			Short: map[string]string{"approve": "Approve a waiting action (owners only)", "deny": "Deny a waiting action (owners only)"}[verb],
			Args:  cobra.ExactArgs(1),
			RunE: func(_ *cobra.Command, args []string) error {
				c, t, err := a.client()
				if err != nil {
					return err
				}
				x, err := c.Actions.Get(bg(), args[0])
				if err != nil {
					return err
				}
				if !a.G.JSON {
					a.showAction(c, x)
				}
				if x.State != "awaiting_approval" {
					return exitWith(ExitConflict, "conflict", fmt.Sprintf("action is %s, not awaiting approval", x.State))
				}
				if verb == "approve" && (x.Type == "users.invite" || x.Type == "users.reinvite") {
					return exitWith(ExitPending, "pending", "Open Approvals in the dashboard to verify the invitation request and collect its link")
				}
				if !yes {
					target, _ := x.Params["app_id"].(string)
					var ok bool
					if verb == "approve" && x.Type == onemind.ActionAppRemove {
						ok, err = a.confirmTyped("Approve the removal?", target, "--yes")
					} else {
						ok, err = a.confirm(map[string]string{"approve": "Approve?", "deny": "Deny?"}[verb], "--yes")
					}
					if err != nil {
						return err
					}
					if !ok {
						return exitWith(ExitPending, "pending", "nothing decided; the action still waits")
					}
				}
				var got *onemind.Action
				if verb == "approve" {
					got, err = a.approveOrConfirmLicence(c, x, onemind.ApproveConfirmations{AcceptLicence: acceptLicence, AcceptScan: acceptScan}, yes, t)
				} else {
					got, err = c.Actions.Deny(bg(), args[0])
				}
				if err != nil {
					return err
				}
				if a.G.JSON {
					return printJSON(a.Stdout, got)
				}
				fmt.Fprintf(a.Stdout, "%sd · now %s\n", map[string]string{"approve": "approve", "deny": "denie"}[verb], got.State)
				return nil
			},
		}
		cmd.Flags().BoolVar(&yes, "yes", false, "skip the yes/no prompt; required identity checks still apply")
		if verb == "approve" {
			cmd.Flags().StringVar(&acceptLicence, "accept-licence", "", "APP_ID: accept a blocked or unknown licence class for this install (the owner, in person)")
			cmd.Flags().StringVar(&acceptScan, "accept-scan", "", "APP_ID: install an app whose images ship with this OS with the scan its release shipped, when that scan is older than 7 days (the owner, in person)")
		}
		return cmd
	}
	watch := &cobra.Command{
		Use:   "watch",
		Short: "Follow action changes live (GET /v1/events; polls if the box has no stream)",
		Args:  cobra.NoArgs,
		RunE: func(*cobra.Command, []string) error {
			return a.watchActions(pending)
		},
	}
	watch.Flags().BoolVar(&pending, "pending", false, "only new requests waiting for approval")
	acts.AddCommand(list, info, watch, decide("approve"), decide("deny"), policiesCommand(a))
	return []*cobra.Command{acts}
}

// showAction prints gateway facts first, then the requester's note in a labelled, quoted block.
func (a *App) showAction(c *onemind.Client, x *onemind.Action) {
	target, _ := x.Params["app_id"].(string)
	pairs := [][2]string{
		{"id", x.Id}, {"type", x.Type}, {"target", target}, {"state", x.State},
		{"requested by", x.RequestedBy.Kind + ":" + x.RequestedBy.Id}, {"created", x.CreatedAt}, {"expires", x.ExpiresAt},
	}
	if x.DecidedBy != nil {
		pairs = append(pairs, [2]string{"decided by", x.DecidedBy.Kind + ":" + x.DecidedBy.Id})
	}
	if x.Progress != nil {
		step := sanitize(str((*x.Progress)["step"]))
		if pct, ok := (*x.Progress)["pct"].(float64); ok {
			pairs = append(pairs, [2]string{"progress", fmt.Sprintf("%.0f%% %s", pct, step)})
		}
	}
	if x.Result != nil {
		if m, ok := (*x.Result)["message"].(string); ok {
			pairs = append(pairs, [2]string{"result", m})
		}
	}
	_ = kv(a.Stdout, pairs)
	if x.Type == "config.apply" {
		if patch, err := json.MarshalIndent(x.Params["patch"], "", "  "); err == nil {
			fmt.Fprintf(a.Stdout, "Configuration changes\n%s\n", sanitize(string(patch)))
		}
	}
	if x.Type == "box.import" {
		fmt.Fprintln(a.Stdout, "Box import changes")
		for _, line := range list(x.Params["changes"]) {
			l := obj(line)
			fmt.Fprintf(a.Stdout, "  %-12s %s %s: %s\n", sanitize(str(l["action"])), sanitize(str(l["section"])),
				sanitize(str(l["field"])), sanitize(fmt.Sprint(l["incoming"])))
		}
		for _, task := range list(x.Params["owner_tasks"]) {
			fmt.Fprintf(a.Stdout, "  %-12s %s\n", "owner task", sanitize(str(task)))
		}
	}
	if recs, _, err := c.Audit.List(bg(), onemind.AuditQuery{ActionID: x.Id, Event: "action.requested", Limit: 1}); err == nil && len(recs) == 1 {
		if reason, ok := recs[0].Data["reason"].(string); ok && reason != "" {
			untrustedBlock(a.Stdout, "Requester's note", reason)
		}
	}
}

func (a *App) watchActions(pending bool) error {
	c, _, err := a.client()
	if err != nil {
		return err
	}
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt)
	defer stop()
	emit := func(event string, x *onemind.Action) error {
		if pending && x.State != "awaiting_approval" {
			return nil
		}
		if a.G.JSON {
			return printNDJSON(a.Stdout, map[string]any{"event": event, "action": x})
		}
		target, _ := x.Params["app_id"].(string)
		_, err := fmt.Fprintln(a.Stdout, sanitize(fmt.Sprintf("%s  %-22s %s  %s %s  by %s:%s", time.Now().Format("15:04:05"), event, x.Id, x.Type, target, x.RequestedBy.Kind, x.RequestedBy.Id)))
		return err
	}
	if !a.G.Quiet && !a.G.JSON {
		fmt.Fprintln(a.Stderr, "watching actions (Ctrl-C to stop)…")
	}
	err = c.Events.Subscribe(ctx, onemind.SubscribeOptions{Types: []string{"action.*"}}, func(e onemind.Event) error {
		id, _ := e.Subject["action_id"].(string)
		if id == "" {
			return nil
		}
		x, err := c.Actions.Get(ctx, id) // events carry ids only; read the object (hydrate)
		if err != nil {
			return nil
		}
		return emit(e.Type, x)
	})
	if errors.Is(err, onemind.ErrNotFound) {
		return a.pollActions(ctx, c, emit)
	}
	if errors.Is(err, context.Canceled) {
		return nil
	}
	return err
}

// pollActions is the fallback for a box without GET /v1/events: GET /v1/actions every 2 s.
func (a *App) pollActions(ctx context.Context, c *onemind.Client, emit func(string, *onemind.Action) error) error {
	seen := map[string]string{}
	first := true
	for {
		all, err := c.Actions.List(ctx)
		if err != nil {
			if ctx.Err() != nil {
				return nil
			}
			return err
		}
		for i := range all {
			x := &all[i]
			prev, ok := seen[x.Id]
			seen[x.Id] = x.State
			if first || prev == x.State {
				continue
			}
			ev := "action.state_changed"
			if !ok {
				ev = "action.requested"
			}
			if err := emit(ev, x); err != nil {
				return err
			}
		}
		first = false
		select {
		case <-ctx.Done():
			return nil
		case <-time.After(2 * time.Second):
		}
	}
}

// approveOrConfirmLicence approves; when the gateway answers licence_unconfirmed (#173: a blocked or
// unknown licence class needs the owner to type the app id) or scan_unconfirmed (alpha item 9: an app whose
// images ship with the OS, installed with the older scan its release shipped) it asks for that confirmation and
// approves again with it. A script passes --accept-licence APP_ID or --accept-scan APP_ID instead.
func (a *App) approveOrConfirmLicence(c *onemind.Client, x *onemind.Action, confirm onemind.ApproveConfirmations, yes bool, actor *target) (*onemind.Action, error) {
	appID, _ := x.Params["app_id"].(string)
	// Bind the approval to the plan this command showed (AIG-04 tainted requests and physical actions
	// refuse an approval without it); an action without a fingerprint approves as before.
	plan := ""
	if x.PlanSha256 != nil {
		plan = *x.PlanSha256
	}
	approve := func(cf onemind.ApproveConfirmations) (*onemind.Action, error) {
		got, err := c.Actions.ApproveConfirmed(bg(), x.Id, plan, cf)
		var e *onemind.Error
		if !errors.As(err, &e) || e.Reason != "step_up_required" {
			return got, err
		}
		if actor == nil || !a.Interactive() {
			return nil, explainGateway(err)
		}
		return a.approveWithAuthenticator(actor, x.Id, plan, cf)
	}
	asks := map[string]struct{ question, flag string }{
		"licence_unconfirmed": {"Accept this licence?", "--accept-licence"},
		"scan_unconfirmed":    {"Install with the scan this OS release shipped?", "--accept-scan"},
	}
	for {
		got, err := approve(confirm)
		var e *onemind.Error
		if err == nil || !errors.As(err, &e) || appID == "" {
			return got, err
		}
		ask, known := asks[e.Reason]
		already := (e.Reason == "licence_unconfirmed" && confirm.AcceptLicence != "") ||
			(e.Reason == "scan_unconfirmed" && confirm.AcceptScan != "")
		if !known || already {
			return got, err
		}
		fmt.Fprintf(a.Stderr, "%s\n", e.Message)
		if yes && !a.Interactive() {
			return nil, exitWith(ExitUsage, "usage", "this needs your own confirmation: pass "+ask.flag+" "+appID)
		}
		ok, cerr := a.confirmTyped(ask.question, appID, ask.flag)
		if cerr != nil {
			return nil, cerr
		}
		if !ok {
			return nil, exitWith(ExitPending, "pending", "not confirmed; the action still waits")
		}
		if e.Reason == "licence_unconfirmed" {
			confirm.AcceptLicence = appID
		} else {
			confirm.AcceptScan = appID
		}
	}
}

func (a *App) approveWithAuthenticator(actor *target, id, plan string, confirm onemind.ApproveConfirmations) (*onemind.Action, error) {
	c, err := a.accountClient(actor)
	if err != nil {
		return nil, err
	}
	var options struct {
		Challenge   string `json:"challenge"`
		Plan        string `json:"plan_sha256"`
		BoxRequired bool   `json:"box_code_required"`
	}
	path := "/v1/actions/" + url.PathEscape(id) + "/approve-options"
	if err := c.Do(bg(), http.MethodPost, path, map[string]any{"method": "password+totp", "at_box": true}, &options); err != nil {
		return nil, err
	}
	if options.Plan != plan || options.Challenge == "" {
		return nil, exitWith(ExitConflict, "conflict", "the approval plan changed or the box did not give a challenge. Review the action again")
	}
	var proof onemind.ApprovalAuthenticator
	proof.Challenge = options.Challenge
	if proof.Password, err = a.accountSecret("Password", false); err != nil {
		return nil, err
	}
	if proof.TOTP, err = a.accountSecret("Fresh authenticator code", false); err != nil {
		return nil, err
	}
	proof.TOTP = strings.TrimSpace(proof.TOTP)
	if options.BoxRequired {
		if proof.BoxCode, err = a.accountSecret("Code on the box's screen", false); err != nil {
			return nil, err
		}
		proof.BoxCode = strings.TrimSpace(proof.BoxCode)
	}
	return c.Actions.ApproveWithAuthenticatorConfirmed(bg(), id, plan, confirm, proof)
}
