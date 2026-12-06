// SPDX-License-Identifier: Apache-2.0

package cli

// People, alerts and map writes that had a route and no command: change a person's name or role, file
// an invitation for approval and collect it once approved, read alerts off your inbox, edit or delete
// an alert channel, and add a map site.
//
// An invitation filed here waits for an owner (this command never approves it); whoever approves it
// is the session that can claim it, once, and sees the sign-up link a single time.

import (
	"fmt"
	"net/http"
	"os"

	"github.com/spf13/cobra"
)

func init() {
	extend(usersEditCommands, "users")
	extend(notifyInboxCommands, "notify")
	extend(notifyChannelEditCommands, "notify", "channel")
	extend(mapSiteCreateCommands, "map", "sites")
}

func usersEditCommands(a *App) []*cobra.Command {
	var name, role string
	update := &cobra.Command{
		Use:   "update USER_ID [--name NAME] [--role ROLE]",
		Short: "Change a person's display name or role (PATCH /v1/users/ID); owner only",
		Args:  cobra.ExactArgs(1),
		RunE: func(cmd *cobra.Command, args []string) error {
			body := map[string]any{}
			f := cmd.Flags()
			if f.Changed("name") {
				if name == "" {
					return usageErr(cmd, "--name cannot be empty")
				}
				body["display_name"] = name
			}
			if f.Changed("role") {
				switch role {
				case "owner", "adult", "teen", "child", "guest":
					body["role"] = role
				default:
					return usageErr(cmd, "--role is owner, adult, teen, child or guest")
				}
			}
			if len(body) == 0 {
				return usageErr(cmd, "nothing to change: give --name or --role")
			}
			v, err := a.gwDo(http.MethodPatch, idPath("/v1/users/{user_id}", args[0]), body)
			if err != nil {
				return stepUpHint(err, "changing a person's role")
			}
			u := obj(v)
			return a.printDone(v, "Updated %s: %s (%s).", args[0], sanitize(str(u["display_name"])), dash(str(u["role"])))
		},
	}
	update.Flags().StringVar(&name, "name", "", "new display name")
	update.Flags().StringVar(&role, "role", "", "owner, adult, teen, child or guest")

	var invRole, username string
	request := &cobra.Command{
		Use:   "invite-request NAME [--role ROLE]",
		Short: "File an invitation for an owner to approve (POST /v1/users/invites)",
		Args:  cobra.ExactArgs(1),
		RunE: func(_ *cobra.Command, args []string) error {
			body := map[string]any{"display_name": args[0], "role": invRole}
			if username != "" {
				body["username"] = username
			}
			return a.requestWrite("an invitation for "+sanitize(args[0]), http.MethodPost, "/v1/users/invites", body)
		},
	}
	request.Flags().StringVar(&invRole, "role", "adult", "owner, adult, teen, child or guest")
	request.Flags().StringVar(&username, "username", "", "sign-in name (optional)")

	claim := &cobra.Command{
		Use:   "invite-claim ACTION_ID",
		Short: "Collect the sign-up link of an approved invitation, once (POST /v1/users/invites/ID/claim)",
		Args:  cobra.ExactArgs(1),
		RunE: func(_ *cobra.Command, args []string) error {
			v, err := a.gwDo(http.MethodPost, idPath("/v1/users/invites/{action_id}/claim", args[0]), map[string]any{})
			if err != nil {
				return err
			}
			if a.G.JSON {
				return printJSON(a.Stdout, v)
			}
			u, one := obj(v), obj(obj(v)["one_time"])
			if a.G.Quiet {
				fmt.Fprintln(a.Stdout, str(one["enrolment_url"]))
				return nil
			}
			fmt.Fprintf(a.Stdout, "Invited %s (%s).\nSign-up link, shown once, valid until %s:\n  %s\n", sanitize(str(u["display_name"])), str(u["id"]), str(one["expires_at"]), str(one["enrolment_url"]))
			return nil
		},
	}
	return []*cobra.Command{update, request, claim}
}

func notifyInboxCommands(a *App) []*cobra.Command {
	read := &cobra.Command{
		Use:   "read NOTIFICATION_ID",
		Short: "Mark one notification read (POST /v1/notifications/ID/read)",
		Args:  cobra.ExactArgs(1),
		RunE: func(_ *cobra.Command, args []string) error {
			v, err := a.gwDo(http.MethodPost, idPath("/v1/notifications/{notification_id}/read", args[0]), map[string]any{})
			if err != nil {
				return err
			}
			return a.printDone(v, "Marked %s read.", sanitize(args[0]))
		},
	}
	all := &cobra.Command{
		Use:   "read-all",
		Short: "Mark every notification read (POST /v1/notifications/read-all)",
		Args:  cobra.NoArgs,
		RunE: func(*cobra.Command, []string) error {
			v, err := a.gwDo(http.MethodPost, "/v1/notifications/read-all", map[string]any{})
			if err != nil {
				return err
			}
			return a.printDone(v, "Marked everything read.")
		},
	}
	return []*cobra.Command{read, all}
}

func notifyChannelEditCommands(a *App) []*cobra.Command {
	var label, level string
	var secretStdin bool
	update := &cobra.Command{
		Use:   "update CHANNEL_ID [--label NAME] [--content-level opaque|title|full] [--secret-stdin]",
		Short: "Rename an alert channel, change how much a message says, or replace its provider token (PATCH /v1/notifications/channels/ID)",
		Args:  cobra.ExactArgs(1),
		RunE: func(cmd *cobra.Command, args []string) error {
			body := map[string]any{}
			f := cmd.Flags()
			if f.Changed("label") {
				if label == "" {
					return usageErr(cmd, "--label cannot be empty")
				}
				body["label"] = label
			}
			if f.Changed("content-level") {
				if level != "opaque" && level != "title" && level != "full" {
					return usageErr(cmd, "--content-level is opaque, title or full")
				}
				body["content_level"] = level
			}
			if secretStdin {
				secret, err := readProviderSecret(a, true)
				if err != nil {
					return err
				}
				body["secret"] = secret
			}
			if len(body) == 0 {
				return usageErr(cmd, "nothing to change: give --label, --content-level or --secret-stdin")
			}
			v, err := a.gwDo(http.MethodPatch, idPath("/v1/notifications/channels/{channel_id}", args[0]), body)
			if err != nil {
				return err
			}
			return a.printDone(v, "Updated channel %s.", sanitize(args[0]))
		},
	}
	update.Flags().StringVar(&label, "label", "", "new name")
	update.Flags().StringVar(&level, "content-level", "", "what a message says: opaque, title or full")
	update.Flags().BoolVar(&secretStdin, "secret-stdin", false, "read a new provider token from standard input")
	var yes bool
	del := &cobra.Command{
		Use:   "delete CHANNEL_ID --yes",
		Short: "Remove an alert channel (DELETE /v1/notifications/channels/ID)",
		Args:  cobra.ExactArgs(1),
		RunE: func(cmd *cobra.Command, args []string) error {
			if err := requireYes(cmd, yes, "deleting channel "+args[0]+" stops alerts reaching it"); err != nil {
				return err
			}
			if _, err := a.gwDo(http.MethodDelete, idPath("/v1/notifications/channels/{channel_id}", args[0]), nil); err != nil {
				return err
			}
			return a.printDone(map[string]any{"id": args[0], "deleted": true}, "Deleted channel %s.", sanitize(args[0]))
		},
	}
	del.Flags().BoolVar(&yes, "yes", false, "confirm")
	return []*cobra.Command{update, del}
}

func mapSiteCreateCommands(a *App) []*cobra.Command {
	var file string
	c := &cobra.Command{
		Use:   "create --file site.json",
		Short: "Add a map site from JSON: id, name, anchors (x, y, lat, lon), floors, areas (POST /v1/sites)",
		Args:  cobra.NoArgs,
		RunE: func(cmd *cobra.Command, _ []string) error {
			body, err := a.readJSONInput(cmd, file)
			if err != nil {
				return err
			}
			for _, k := range []string{"id", "name", "anchors"} {
				if _, ok := body[k]; !ok {
					return usageErr(cmd, "the site JSON needs "+k)
				}
			}
			v, err := a.gwDo(http.MethodPost, "/v1/sites", body)
			if err != nil {
				return err
			}
			return a.printDone(v, "Added site %s (%s).", sanitize(str(obj(v)["name"])), sanitize(str(obj(v)["id"])))
		},
	}
	c.Flags().StringVar(&file, "file", "", "the site as JSON (- for standard input)")
	return []*cobra.Command{c}
}

var _ = os.Stdout
