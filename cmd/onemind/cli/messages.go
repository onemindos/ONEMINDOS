// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"fmt"
	"io"
	"net/http"

	onemind "github.com/onemindos/onemindos/sdk/go"
	"github.com/spf13/cobra"
)

func messagesCommand(a *App) *cobra.Command {
	group := &cobra.Command{Use: "messages", Short: "Read the signed-in person's private conversations"}
	group.AddCommand(&cobra.Command{
		Use:   "list",
		Short: "List conversations and invitations",
		Args:  cobra.NoArgs,
		RunE: func(*cobra.Command, []string) error {
			return a.read("/v1/messages/chat", func(w io.Writer, value any) error {
				chat := obj(value)
				if str(chat["state"]) != "ready" {
					_, err := fmt.Fprintln(w, str(chat["state"]))
					return err
				}
				rows := [][]string{}
				for _, record := range list(chat["rooms"]) {
					room := obj(record)
					rows = append(rows, []string{str(room["id"]), str(room["name"]), fmt.Sprint(room["invited"])})
				}
				return table(w, "ID\tNAME\tINVITED", rows)
			})
		},
	})
	group.AddCommand(&cobra.Command{
		Use:   "read ROOM_ID",
		Short: "Read recent messages in a conversation",
		Args:  cobra.ExactArgs(1),
		RunE: func(_ *cobra.Command, args []string) error {
			return a.read("/v1/messages/chat"+query("room", args[0]), func(w io.Writer, value any) error {
				chat := obj(value)
				if str(chat["state"]) != "ready" {
					_, err := fmt.Fprintln(w, str(chat["state"]))
					return err
				}
				for _, record := range list(chat["messages"]) {
					message := obj(record)
					if _, err := fmt.Fprintf(w, "%q: %q\n", str(message["sender"]), str(message["text"])); err != nil {
						return err
					}
				}
				return nil
			})
		},
	})
	group.AddCommand(&cobra.Command{
		Use:   "request JSON_FILE",
		Short: "Propose a Messages change for owner approval",
		Args:  cobra.ExactArgs(1),
		RunE: func(cmd *cobra.Command, args []string) error {
			body, err := a.readJSONInput(cmd, args[0])
			if err != nil {
				return err
			}
			value, err := a.gwDoKeyed(http.MethodPost, "/v1/messages/chat?approval=true",
				onemind.NewIdempotencyKey(), body)
			if err != nil {
				return err
			}
			return a.withJSONOrText(value, func(w io.Writer, value any) error {
				_, err := fmt.Fprintf(w, "Awaiting owner approval: %s\n", str(obj(value)["action_id"]))
				return err
			})
		},
	})
	return group
}
