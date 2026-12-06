// SPDX-License-Identifier: Apache-2.0

package cli

// Owner controls that had a route and no command: one agent's budget, cancel, restore and message-bus
// key; editing an automation rule; the offline library's plan, change and auto-update; revoking a join
// code; the screen switch over the API; turning machines on or off and sending a halted machine its
// disk images; the motion lockout; the SMB password; tips; and resuming a paused app update.
//
// Anything that can be turned into a request that waits for a person is one (printed with how to
// approve it); this file never approves. The rest are direct calls the gateway already limits to an
// owner and records in the history. A fresh passkey sign-in, where the gateway wants one, is named in
// the error (a terminal cannot answer a passkey challenge).

import (
	"fmt"
	"io"
	"net/http"
	"os"
	"strings"

	"github.com/spf13/cobra"
)

func init() {
	extend(agentOwnerCommands, "agents")
	extend(automationRuleUpdateCommands, "automation", "rules")
	extend(libraryContentCommands, "library")
	extend(fabricRevokeCommands, "fabric")
	extend(kioskRemoteCommands, "kiosk")
	extend(machinesOnOffCommands, "machines")
	extend(physicalCommands)
	extend(shareSMBPasswordCommands, "shares")
	extend(tipsMarkCommands, "tips")
	extend(updatePolicyResumeCommands, "update", "policy")
}

func agentOwnerCommands(a *App) []*cobra.Command {
	budget := &cobra.Command{
		Use:   "budget AGENT PER_DAY",
		Short: "Set how many requests one agent may file per day (PUT /v1/agents/NAME/budget)",
		Args:  cobra.ExactArgs(2),
		RunE: func(cmd *cobra.Command, args []string) error {
			var n int
			if _, err := fmt.Sscanf(args[1], "%d", &n); err != nil || n < 0 {
				return usageErr(cmd, "PER_DAY is a whole number of requests, 0 or more")
			}
			v, err := a.gwDo(http.MethodPut, idPath("/v1/agents/{name}/budget", args[0]), map[string]any{"budget_per_day": n})
			if err != nil {
				return err
			}
			m := obj(v)
			return a.printDone(v, "%s may now file %s requests a day (%s used in the last 24 hours).", sanitize(args[0]), jnum(m["budget_per_day"]), jnum(m["used_24h"]))
		},
	}
	var yes bool
	cancel := &cobra.Command{
		Use:   "cancel AGENT --yes",
		Short: "Cut one agent off now: revoke its tokens, drop its waiting requests and its bus connection (POST /v1/agents/NAME/cancel)",
		Args:  cobra.ExactArgs(1),
		RunE: func(cmd *cobra.Command, args []string) error {
			if err := requireYes(cmd, yes, "cancelling "+args[0]+" revokes its tokens and drops its waiting requests"); err != nil {
				return err
			}
			v, err := a.gwDo(http.MethodPost, idPath("/v1/agents/{name}/cancel", args[0]), map[string]any{})
			if err != nil {
				return err
			}
			m := obj(v)
			return a.printDone(v, "Cancelled %s: %s tokens revoked, %s waiting requests dropped. Let it run again with: onemind agents restore %s", sanitize(args[0]), jnum(m["tokens_revoked"]), jnum(m["requests_cancelled"]), sanitize(args[0]))
		},
	}
	cancel.Flags().BoolVar(&yes, "yes", false, "confirm")
	restore := &cobra.Command{
		Use:   "restore AGENT",
		Short: "Let a cancelled agent file requests again (POST /v1/agents/NAME/resume); it needs new tokens",
		Args:  cobra.ExactArgs(1),
		RunE: func(_ *cobra.Command, args []string) error {
			v, err := a.gwDo(http.MethodPost, idPath("/v1/agents/{name}/resume", args[0]), map[string]any{})
			if err != nil {
				return err
			}
			return a.printDone(v, "%s can file requests again.", sanitize(args[0]))
		},
	}
	key := &cobra.Command{Use: "nats-key", Short: "The key an agent uses on the message bus: set or delete (owner only)"}
	var nkey, harness, owner, instance string
	set := &cobra.Command{
		Use:   "set AGENT --nkey PUBLIC_KEY",
		Short: "Register an agent's public message-bus key (PUT /v1/agents/NAME/nats-key)",
		Args:  cobra.ExactArgs(1),
		RunE: func(cmd *cobra.Command, args []string) error {
			if nkey == "" {
				return usageErr(cmd, "--nkey is required: the agent's PUBLIC key (starts with U), never its seed")
			}
			body := map[string]any{"nkey": nkey}
			if harness != "" || owner != "" || instance != "" {
				if harness == "" || owner == "" || instance == "" {
					return usageErr(cmd, "--harness, --owner and --instance go together")
				}
				body["binding"] = map[string]any{"harness": harness, "owner": owner, "instance": instance}
			}
			v, err := a.gwDo(http.MethodPut, idPath("/v1/agents/{name}/nats-key", args[0]), body)
			if err != nil {
				return err
			}
			return a.printDone(v, "Registered the bus key for %s.", sanitize(args[0]))
		},
	}
	set.Flags().StringVar(&nkey, "nkey", "", "the agent's public key")
	set.Flags().StringVar(&harness, "harness", "", "bind the key to this agent program")
	set.Flags().StringVar(&owner, "owner", "", "bind the key to this owner")
	set.Flags().StringVar(&instance, "instance", "", "bind the key to this instance")
	var yesKey bool
	del := &cobra.Command{
		Use:   "delete AGENT --yes",
		Short: "Remove an agent's message-bus key and drop its connection (DELETE /v1/agents/NAME/nats-key)",
		Args:  cobra.ExactArgs(1),
		RunE: func(cmd *cobra.Command, args []string) error {
			if err := requireYes(cmd, yesKey, "removing the key disconnects "+args[0]+" from the bus"); err != nil {
				return err
			}
			v, err := a.gwDo(http.MethodDelete, idPath("/v1/agents/{name}/nats-key", args[0]), nil)
			if err != nil {
				return err
			}
			return a.printDone(v, "Removed the bus key for %s.", sanitize(args[0]))
		},
	}
	del.Flags().BoolVar(&yesKey, "yes", false, "confirm")
	key.AddCommand(set, del)
	return []*cobra.Command{budget, cancel, restore, key}
}

func automationRuleUpdateCommands(a *App) []*cobra.Command {
	var name, policy, file string
	c := &cobra.Command{
		Use:   "update RULE_ID",
		Short: "Change a rule: name, standing approval, or parts of it from a JSON file (PATCH /v1/automation/rules/ID)",
		Args:  cobra.ExactArgs(1),
		RunE: func(cmd *cobra.Command, args []string) error {
			body := map[string]any{}
			if file != "" {
				m, err := a.readJSONInput(cmd, file)
				if err != nil {
					return err
				}
				body = m
			}
			f := cmd.Flags()
			if f.Changed("name") {
				if name == "" {
					return usageErr(cmd, "--name cannot be empty")
				}
				body["name"] = name
			}
			if f.Changed("policy") {
				if policy == "none" || policy == "" {
					body["approval_policy_id"] = nil
				} else {
					body["approval_policy_id"] = policy
				}
			}
			if len(body) == 0 {
				return usageErr(cmd, "nothing to change: give --name, --policy or --file (trigger, conditions, actions, options as JSON)")
			}
			if _, ok := body["expected_revision"]; !ok {
				cur, err := a.gwDo(http.MethodGet, "/v1/automation/rules/"+pathID(args[0]), nil)
				if err != nil {
					return err
				}
				if rev, ok := obj(cur)["revision"].(float64); ok {
					body["expected_revision"] = int(rev)
				}
			}
			v, err := a.gwDo(http.MethodPatch, idPath("/v1/automation/rules/{rule_id}", args[0]), body)
			if err != nil {
				return err
			}
			return a.printDone(v, "Updated %s. A changed rule is off until it has a fresh dry run: onemind automation rules dry-run %s", args[0], args[0])
		},
	}
	c.Flags().StringVar(&name, "name", "", "new name")
	c.Flags().StringVar(&policy, "policy", "", "standing approval id to use, or none")
	c.Flags().StringVar(&file, "file", "", "JSON with the parts to change (- for standard input)")
	return []*cobra.Command{c}
}

// zimArgs turns --add/--remove names ("name" or "name:flavour") into the lists the library routes take.
func zimArgs(cmd *cobra.Command, add, remove []string) (map[string]any, error) {
	conv := func(in []string) ([]any, error) {
		out := []any{}
		for _, s := range in {
			n, fl, _ := strings.Cut(s, ":")
			if strings.TrimSpace(n) == "" {
				return nil, usageErr(cmd, "a library name is NAME or NAME:FLAVOUR")
			}
			e := map[string]any{"name": n}
			if fl != "" {
				e["flavour"] = fl
			}
			out = append(out, e)
		}
		return out, nil
	}
	ad, err := conv(add)
	if err != nil {
		return nil, err
	}
	rm, err := conv(remove)
	if err != nil {
		return nil, err
	}
	if len(ad)+len(rm) == 0 {
		return nil, usageErr(cmd, "give --add NAME and/or --remove NAME")
	}
	return map[string]any{"add": ad, "remove": rm}, nil
}

func libraryContentCommands(a *App) []*cobra.Command {
	var add, remove []string
	plan := &cobra.Command{
		Use:   "plan --add NAME --remove NAME",
		Short: "Show what a change to the offline library would download and stop serving; files nothing (POST /v1/content/plan)",
		Args:  cobra.NoArgs,
		RunE: func(cmd *cobra.Command, _ []string) error {
			body, err := zimArgs(cmd, add, remove)
			if err != nil {
				return err
			}
			v, err := a.gwDo(http.MethodPost, "/v1/content/plan", body)
			if err != nil {
				return err
			}
			return a.withJSONOrText(v, func(w io.Writer, v any) error {
				m := obj(v)
				if m["changed"] != true {
					_, err := fmt.Fprintln(w, "Nothing would change.")
					return err
				}
				fmt.Fprintf(w, "Would download %s in total:\n", jbytes(m["download_bytes"]))
				for _, d := range list(m["downloads"]) {
					e := obj(d)
					fmt.Fprintf(w, "  %s  %s  %s\n", sanitize(str(e["title"])), sanitize(str(e["language"])), jbytes(e["size_bytes"]))
				}
				if rm := joinStrs(m["removed"], 0); rm != "-" {
					fmt.Fprintf(w, "Would stop serving: %s\n", sanitize(rm))
				}
				fmt.Fprintln(w, "Ask for it with: onemind library change (same --add / --remove)")
				return nil
			})
		},
	}
	var downloadBytes int64
	change := &cobra.Command{
		Use:   "change --add NAME --remove NAME",
		Short: "Request the change; an owner approves it, then it downloads (POST /v1/content/changes)",
		Args:  cobra.NoArgs,
		RunE: func(cmd *cobra.Command, _ []string) error {
			body, err := zimArgs(cmd, add, remove)
			if err != nil {
				return err
			}
			// The size is what the plan said, so the approval card shows the real download.
			p, err := a.gwDo(http.MethodPost, "/v1/content/plan", body)
			if err != nil {
				return err
			}
			size := downloadBytes
			if f, ok := obj(p)["download_bytes"].(float64); ok && size == 0 {
				size = int64(f)
			}
			body["download_bytes"] = size
			body["idempotency_key"] = freshKey()
			v, err := a.gwDo(http.MethodPost, "/v1/content/changes", body)
			if err != nil {
				return err
			}
			act := obj(obj(v)["action"])
			if a.G.JSON {
				return printJSON(a.Stdout, v)
			}
			fmt.Fprintf(a.Stdout, "Requested the library change (%s, %s to download). Waiting for an owner: onemind actions approve %s\n", sanitize(str(act["id"])), jbytes(float64(size)), sanitize(str(act["id"])))
			return nil
		},
	}
	for _, c := range []*cobra.Command{plan, change} {
		c.Flags().StringArrayVar(&add, "add", nil, "a library to add: NAME or NAME:FLAVOUR (repeat)")
		c.Flags().StringArrayVar(&remove, "remove", nil, "a library to remove (repeat)")
	}
	change.Flags().Int64Var(&downloadBytes, "download-bytes", 0, "the download size to ask for (default: what the plan says)")
	var window string
	auto := &cobra.Command{
		Use:   "auto-update on|off [--window WINDOW_ID]",
		Short: "Keep the offline library up to date inside a maintenance window (PUT /v1/content/auto-update)",
		Args:  cobra.ExactArgs(1),
		RunE: func(cmd *cobra.Command, args []string) error {
			if args[0] != "on" && args[0] != "off" {
				return usageErr(cmd, "say on or off")
			}
			body := map[string]any{"enabled": args[0] == "on"}
			if window != "" {
				body["window_id"] = window
			}
			v, err := a.gwDo(http.MethodPut, "/v1/content/auto-update", body)
			if err != nil {
				return err
			}
			return a.printDone(v, "Library auto-update is %s.", args[0])
		},
	}
	auto.Flags().StringVar(&window, "window", "", "maintenance window id (see: onemind windows list)")
	return []*cobra.Command{plan, change, auto}
}

func fabricRevokeCommands(a *App) []*cobra.Command {
	return []*cobra.Command{{
		Use:   "revoke-ticket TICKET_ID",
		Short: "Cancel a join code nobody has used yet (DELETE /v1/fabric/join-tickets/ID)",
		Args:  cobra.ExactArgs(1),
		RunE: func(_ *cobra.Command, args []string) error {
			if _, err := a.gwDo(http.MethodDelete, idPath("/v1/fabric/join-tickets/{ticket_id}", args[0]), nil); err != nil {
				return err
			}
			return a.printDone(map[string]any{"id": args[0], "revoked": true}, "Cancelled join code %s.", sanitize(args[0]))
		},
	}}
}

func kioskRemoteCommands(a *App) []*cobra.Command {
	return []*cobra.Command{{
		Use:   "remote on|off",
		Short: "Switch the box's full-screen dashboard through the API, for an owner with no shell on the box (PUT /v1/instance/kiosk)",
		Args:  cobra.ExactArgs(1),
		RunE: func(cmd *cobra.Command, args []string) error {
			if args[0] != "on" && args[0] != "off" {
				return usageErr(cmd, "say on or off")
			}
			v, err := a.gwDo(http.MethodPut, "/v1/instance/kiosk", map[string]any{"enabled": args[0] == "on"})
			if err != nil {
				return err
			}
			return a.printDone(v, "Full-screen dashboard is %s. %s", args[0], sanitize(str(obj(v)["apply"])))
		},
	}}
}

func machinesOnOffCommands(a *App) []*cobra.Command {
	enable := &cobra.Command{
		Use:   "enable",
		Short: "Request turning virtual machines on for this box (POST /v1/machines/enable), an owner approves it",
		Args:  cobra.NoArgs,
		RunE: func(*cobra.Command, []string) error {
			return a.requestWrite("turning machines on", http.MethodPost, "/v1/machines/enable", map[string]any{})
		},
	}
	disable := &cobra.Command{
		Use:   "disable",
		Short: "Request turning virtual machines off again; refused while any machine exists (POST /v1/machines/disable)",
		Args:  cobra.NoArgs,
		RunE: func(*cobra.Command, []string) error {
			return a.requestWrite("turning machines off", http.MethodPost, "/v1/machines/disable", map[string]any{})
		},
	}
	upload := &cobra.Command{
		Use:   "upload NAME",
		Short: "Send a halted machine the disk images you uploaded to Files and approved; prints their checksums (POST /v1/machines/NAME/upload)",
		Args:  cobra.ExactArgs(1),
		RunE: func(_ *cobra.Command, args []string) error {
			v, err := a.gwDo(http.MethodPost, idPath("/v1/machines/{name}/upload", args[0]), map[string]any{})
			if err != nil {
				return err
			}
			return a.withJSONOrText(v, func(w io.Writer, v any) error {
				var rows [][]string
				for _, m := range list(obj(v)["media"]) {
					e := obj(m)
					rows = append(rows, []string{sanitize(str(e["volume"])), jbytes(e["size_bytes"]), str(e["sha256"])})
				}
				if len(rows) == 0 {
					fmt.Fprintln(w, "No disk images were waiting for this machine.")
					return nil
				}
				return table(w, "VOLUME\tSIZE\tSHA-256", rows)
			})
		},
	}
	return []*cobra.Command{enable, disable, upload}
}

func physicalCommands(a *App) []*cobra.Command {
	root := &cobra.Command{Use: "physical", Short: "Controls for things that move: the motion lockout (owner only)"}
	lock := &cobra.Command{Use: "lockout", Short: "The motion lockout: while on, nothing physical can be approved"}
	show := &cobra.Command{
		Use:   "status",
		Short: "Whether the motion lockout is on (GET /v1/physical/lockout)",
		Args:  cobra.NoArgs,
		RunE: func(*cobra.Command, []string) error {
			return a.read("/v1/physical/lockout", lockoutText)
		},
	}
	var reason string
	setter := func(use, short string, locked bool, done string) *cobra.Command {
		c := &cobra.Command{
			Use:   use,
			Short: short,
			Args:  cobra.NoArgs,
			RunE: func(*cobra.Command, []string) error {
				body := map[string]any{"locked": locked}
				if reason != "" {
					body["reason"] = reason
				}
				v, err := a.gwDo(http.MethodPut, "/v1/physical/lockout", body)
				if err != nil {
					return err
				}
				return a.printDone(v, "%s", done)
			},
		}
		c.Flags().StringVar(&reason, "reason", "", "why, kept in the history")
		return c
	}
	lock.AddCommand(show,
		setter("on", "Turn the lockout on (PUT /v1/physical/lockout)", true, "Motion lockout is ON. Nothing physical can be approved until you turn it off."),
		setter("off", "Turn the lockout off (PUT /v1/physical/lockout)", false, "Motion lockout is off."))
	root.AddCommand(lock)
	return []*cobra.Command{root}
}

func lockoutText(w io.Writer, v any) error {
	m := obj(v)
	state := "off"
	if m["locked"] == true {
		state = "ON"
	}
	return kv(w, [][2]string{{"motion lockout", state}, {"changed at", dash(str(m["changed_at"]))}, {"reason", dash(sanitize(str(m["reason"])))}})
}

func shareSMBPasswordCommands(a *App) []*cobra.Command {
	return []*cobra.Command{{
		Use:   "password",
		Short: "Make a new password for your network share, shown once (POST /v1/shares/smb/password); the old one stops working",
		Args:  cobra.NoArgs,
		RunE: func(_ *cobra.Command, _ []string) error {
			v, err := a.gwDo(http.MethodPost, "/v1/shares/smb/password", map[string]any{})
			if err != nil {
				return stepUpHint(err, "a new network share password")
			}
			if a.G.JSON {
				return printJSON(a.Stdout, v)
			}
			m := obj(v)
			pw := str(m["password"])
			if a.G.Quiet {
				fmt.Fprintln(a.Stdout, pw)
				return nil
			}
			fmt.Fprintf(a.Stdout, "Your new share password (shown once, the old one no longer works):\n  %s\n", pw)
			if u := str(m["username"]); u != "" {
				fmt.Fprintf(a.Stdout, "Sign in as: %s\n", sanitize(u))
			}
			return nil
		},
	}}
}

func tipsMarkCommands(a *App) []*cobra.Command {
	return []*cobra.Command{{
		Use:   "mark TIP_ID new|seen|dismissed|done",
		Short: "Say what you did with a tip, so it is not shown again (POST /v1/tips/ID/state)",
		Args:  cobra.ExactArgs(2),
		RunE: func(cmd *cobra.Command, args []string) error {
			switch args[1] {
			case "new", "seen", "dismissed", "done":
			default:
				return usageErr(cmd, "the state is new, seen, dismissed or done")
			}
			v, err := a.gwDo(http.MethodPost, idPath("/v1/tips/{tip_id}/state", args[0]), map[string]any{"state": args[1]})
			if err != nil {
				return err
			}
			return a.printDone(v, "Tip %s is now %s.", sanitize(args[0]), args[1])
		},
	}}
}

func updatePolicyResumeCommands(a *App) []*cobra.Command {
	return []*cobra.Command{{
		Use:   "resume APP_ID",
		Short: "Let an app that was paused after failed updates update on its own again (POST /v1/update-policy/resume)",
		Args:  cobra.ExactArgs(1),
		RunE: func(_ *cobra.Command, args []string) error {
			v, err := a.gwDo(http.MethodPost, "/v1/update-policy/resume", map[string]any{"app_id": args[0]})
			if err != nil {
				return err
			}
			return a.printDone(v, "%s will update on its own again.", sanitize(args[0]))
		},
	}}
}

var _ = os.Stdout
