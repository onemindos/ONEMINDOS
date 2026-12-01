// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"net/http"

	"github.com/spf13/cobra"
)

func projectCreateCommand(a *App) *cobra.Command {
	var place, key string
	cmd := &cobra.Command{
		Use:   "project-create NAME",
		Short: "Create a Work project",
		Args:  cobra.ExactArgs(1),
		RunE: func(_ *cobra.Command, args []string) error {
			body := map[string]string{"name": args[0]}
			if place != "" {
				body["place_id"] = place
			}
			if key == "" {
				key = freshKey()
			}
			v, err := a.gwDoKeyed(http.MethodPost, "/v1/work/projects", key, body)
			if err != nil {
				return err
			}
			project := obj(v)
			return a.printDone(v, "Project %s created (%s)\n", sanitize(str(project["name"])), sanitize(str(project["id"])))
		},
	}
	cmd.Flags().StringVar(&place, "place", "", "OneMap place ID")
	cmd.Flags().StringVar(&key, "idempotency-key", "", "repeat this key to retry the same creation")
	return cmd
}

func (a *App) editProjectPlace(id, name, access, place string) error {
	body := map[string]any{"place_id": nil}
	if place != "" {
		body["place_id"] = place
	}
	if name != "" {
		body["name"] = name
	}
	if access != "" {
		body["ai_access"] = access
	}
	v, err := a.gwDo(http.MethodPatch, "/v1/work/projects/"+pathID(id), body)
	if err != nil {
		return err
	}
	project := obj(v)
	return a.printDone(v, "Project %s saved (place %s)\n", sanitize(str(project["name"])), sanitize(dash(str(project["place_id"]))))
}
