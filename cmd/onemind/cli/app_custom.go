// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"encoding/json"
	"fmt"
	"net/http"
	"net/url"
	"os"
	"strings"

	"github.com/spf13/cobra"
)

// Custom apps (PLG-GIT-01, D-026; Market 2.0 task 7): an app from a Git repository, a Compose file or a
// Helm chart goes through the same checks as a Market app. `deploy` plans a revision on the gateway (a fetch, the checks, a recorded
// revision; nothing runs), then files the ordinary app.install or app.update request, which waits
// for an owner. `rollback` does the same for the previously deployed revision.

// customPlan is the part of POST /v1/custom-apps/plan the CLI reads. The gateway's full reply is
// printed unchanged with --json.
type customPlan struct {
	AppID      string   `json:"app_id"`
	Source     string   `json:"source"`
	Ref        string   `json:"ref"`
	Warnings   []string `json:"warnings"`
	Name       string   `json:"name"`
	Version    string   `json:"version"`
	Revision   int      `json:"revision"`
	Commit     string   `json:"commit"`
	Verdict    string   `json:"verdict"`
	ActionType string   `json:"action_type"`
	Problems   []string `json:"problems"`
	Notes      []string `json:"notes"`
	Scan       *struct {
		Result string `json:"result"`
	} `json:"scan"`
	Signature *struct {
		Policy string `json:"policy"`
		Status string `json:"status"`
		Detail string `json:"detail"`
	} `json:"signature"`
}

type customRollback struct {
	AppID        string `json:"app_id"`
	FromRevision int    `json:"from_revision"`
	ToRevision   int    `json:"to_revision"`
	Commit       string `json:"commit"`
	Version      string `json:"version"`
	ActionType   string `json:"action_type"`
}

// delegateRequest files and (for an owner) approves the app.install or app.update, with the flags
// the caller was given, by running the same command `onemind apps install` runs.
func delegateRequest(a *App, cmd *cobra.Command, typ, appID string) error {
	req := requestCommand(a, typ, "request APP_ID", "")
	for _, name := range []string{"no-approve", "yes", "wait", "accept-licence"} {
		if f := cmd.Flags().Lookup(name); f != nil && f.Changed {
			if err := req.Flags().Set(name, f.Value.String()); err != nil {
				return err
			}
		}
	}
	return req.RunE(req, []string{appID})
}

func addRequestFlags(cmd *cobra.Command) {
	cmd.Flags().Bool("no-approve", false, "only plan and file the request (scripts, agents, non-owners)")
	cmd.Flags().Bool("yes", false, "approve without asking (owner token approvals)")
	cmd.Flags().Duration("wait", 0, "wait for the outcome (default 10m once approved)")
	cmd.Flags().Lookup("wait").NoOptDefVal = "10m"
	cmd.Flags().String("accept-licence", "", "APP_ID: accept a blocked or unknown licence class for this install (the owner, in person)")
}

// deployInput turns the flags into the plan route and its body: exactly one of a Git repository, a Compose
// file, a Helm chart (Market 2.0 task 7) or an image name (one-step image install). All four answer with the same plan.
func deployInput(gitURL, ref, composePath, chart, version, repo, appID, name, image string, port int) (string, map[string]any, error) {
	given := 0
	for _, v := range []string{gitURL, composePath, chart, image} {
		if v != "" {
			given++
		}
	}
	if given != 1 {
		return "", nil, exitWith(ExitUsage, "usage", "give exactly one of --git, --compose, --helm-chart or --image")
	}
	if port != 0 && image == "" {
		return "", nil, exitWith(ExitUsage, "usage", "--port goes with --image")
	}
	switch {
	case image != "":
		if port < 0 || port > 65535 {
			return "", nil, exitWith(ExitUsage, "usage", "--port must be 1-65535")
		}
		body := map[string]any{"image": image}
		for k, v := range map[string]string{"app_id": appID, "name": name} {
			if v != "" {
				body[k] = v
			}
		}
		if port != 0 {
			body["port"] = port
		}
		return "/v1/deploy/image/plan", body, nil
	case gitURL != "":
		if u, err := url.Parse(gitURL); err != nil || u.Scheme != "https" || u.User != nil || u.RawQuery != "" || u.Host == "" {
			return "", nil, exitWith(ExitUsage, "usage", "--git must be an https:// URL with no user name, password or query")
		}
		if ref == "" {
			return "", nil, exitWith(ExitUsage, "usage", "--git needs --ref")
		}
		return "/v1/custom-apps/plan", map[string]any{"url": gitURL, "ref": ref}, nil
	case appID == "":
		return "", nil, exitWith(ExitUsage, "usage", "--compose and --helm-chart need --app-id")
	case composePath != "":
		text, err := os.ReadFile(composePath)
		if err != nil {
			return "", nil, exitWith(ExitUsage, "usage", "cannot read the Compose file: "+err.Error())
		}
		body := map[string]any{"app_id": appID, "compose": string(text)}
		if name != "" {
			body["name"] = name
		}
		return "/v1/deploy/compose/plan", body, nil
	default:
		if version == "" {
			return "", nil, exitWith(ExitUsage, "usage", "--helm-chart needs --helm-version (one exact version)")
		}
		body := map[string]any{"app_id": appID, "chart": chart, "version": version}
		if repo != "" {
			body["repo"] = repo
		}
		if name != "" {
			body["name"] = name
		}
		return "/v1/deploy/helm/plan", body, nil
	}
}

func appDeployCommand(a *App) *cobra.Command {
	var gitURL, ref, composePath, chart, version, repo, appID, name, image string
	var port int
	cmd := &cobra.Command{
		Use:   "deploy (--git URL --ref REF | --compose FILE --app-id ID | --helm-chart CHART --helm-version V [--helm-repo URL] --app-id ID | --image NAME [--port N])",
		Short: "Deploy a custom app from a Git repository, a Compose file, a Helm chart or an image name (checks it, then waits for an owner's approval)",
		Long: "The box fetches the repository, converts the Compose file (pinning tag-only images to the digests it finds), renders " +
			"the Helm chart in a sandboxed job, or turns an image name into a one-service app pinned to its digest (one-step image install), " +
			"then checks the result like a Market app, scans its images and records a revision. " +
			"Nothing is installed until an owner approves the install or update request this files.",
		Args: cobra.NoArgs,
		RunE: func(cmd *cobra.Command, _ []string) error {
			path, body, err := deployInput(gitURL, ref, composePath, chart, version, repo, appID, name, image, port)
			if err != nil {
				return err
			}
			noApprove, _ := cmd.Flags().GetBool("no-approve")
			yes, _ := cmd.Flags().GetBool("yes")
			if !noApprove && !yes && !a.Interactive() {
				return exitWith(ExitUsage, "usage", "stdin is not a terminal: pass --no-approve to only plan and file the request (or --yes to approve it as the owner)")
			}
			c, _, err := a.client()
			if err != nil {
				return err
			}
			var raw map[string]any
			if err := c.Do(bg(), http.MethodPost, path, body, &raw); err != nil {
				return err
			}
			plan := decodeInto[customPlan](raw)
			// With --json the plan goes to stderr so stdout stays one document: the action the request files.
			out := a.Stdout
			if a.G.JSON {
				out = a.Stderr
			}
			for _, w := range plan.Warnings {
				fmt.Fprintf(out, "Warning: %s\n", w)
			}
			if plan.Verdict != "ready" {
				if a.G.JSON {
					_ = printJSON(a.Stdout, raw)
				}
				for _, p := range plan.Problems {
					fmt.Fprintf(a.Stderr, "  - %s\n", p)
				}
				return exitWith(ExitVerifyFailed, "validation_failed", "the app did not pass the checks; nothing was installed")
			}
			fmt.Fprintf(out, "Planned %s %s as revision %d (%s), scan %s.\n", plan.AppID, plan.Version, plan.Revision, sourceLabel(plan), plan.Scan.Result)
			if plan.Signature != nil {
				fmt.Fprintf(out, "Signature: %s (%s). %s\n", plan.Signature.Status, plan.Signature.Policy, plan.Signature.Detail)
			}
			for _, n := range plan.Notes {
				fmt.Fprintf(out, "Note: %s\n", n)
			}
			return delegateRequest(a, cmd, plan.ActionType, plan.AppID)
		},
	}
	cmd.Flags().StringVar(&gitURL, "git", "", "https URL of the Git repository")
	cmd.Flags().StringVar(&ref, "ref", "", "with --git: branch, tag or full commit id to deploy")
	cmd.Flags().StringVar(&composePath, "compose", "", "a Docker Compose file to convert")
	cmd.Flags().StringVar(&chart, "helm-chart", "", "a chart name in --helm-repo, or an oci:// chart reference")
	cmd.Flags().StringVar(&version, "helm-version", "", "with --helm-chart: one exact chart version")
	cmd.Flags().StringVar(&repo, "helm-repo", "", "with --helm-chart: https URL of the chart repository")
	cmd.Flags().StringVar(&image, "image", "", "an image name such as nginx:1.27 (one-step install: pinned to its digest, checked, scanned)")
	cmd.Flags().IntVar(&port, "port", 0, "with --image: the port its web page listens on")
	cmd.Flags().StringVar(&appID, "app-id", "", "with --compose or --helm-chart: the new app's id (with --image: optional, made from the image name)")
	cmd.Flags().StringVar(&name, "name", "", "with --compose, --helm-chart or --image: the app's display name")
	addRequestFlags(cmd)
	return cmd
}

func sourceLabel(p customPlan) string {
	switch p.Source {
	case "compose":
		return "from Compose"
	case "helm":
		return "from Helm chart " + p.Ref
	case "image":
		return "from an image name"
	}
	return "commit " + shortCommit(p.Commit)
}

func appRollbackCommand(a *App) *cobra.Command {
	var revision int
	cmd := &cobra.Command{
		Use:   "rollback APP_ID",
		Short: "Roll a custom app back to its previously deployed revision (waits for an owner's approval)",
		Args:  cobra.ExactArgs(1),
		RunE: func(cmd *cobra.Command, args []string) error {
			noApprove, _ := cmd.Flags().GetBool("no-approve")
			yes, _ := cmd.Flags().GetBool("yes")
			if !noApprove && !yes && !a.Interactive() {
				return exitWith(ExitUsage, "usage", "stdin is not a terminal: pass --no-approve to only plan and file the request (or --yes to approve it as the owner)")
			}
			c, _, err := a.client()
			if err != nil {
				return err
			}
			body := map[string]any{}
			if cmd.Flags().Changed("revision") {
				body["revision"] = revision
			}
			var raw map[string]any
			if err := c.Do(bg(), http.MethodPost, "/v1/custom-apps/"+url.PathEscape(args[0])+"/rollback", body, &raw); err != nil {
				return err
			}
			plan := decodeInto[customRollback](raw)
			out := a.Stdout
			if a.G.JSON {
				out = a.Stderr
			}
			fmt.Fprintf(out, "Rolling %s back from revision %d to revision %d (commit %s).\n", plan.AppID, plan.FromRevision, plan.ToRevision, shortCommit(plan.Commit))
			return delegateRequest(a, cmd, plan.ActionType, plan.AppID)
		},
	}
	cmd.Flags().IntVar(&revision, "revision", 0, "roll back to this earlier deployed revision (default: the previous one)")
	addRequestFlags(cmd)
	return cmd
}

func appHistoryCommand(a *App) *cobra.Command {
	return &cobra.Command{
		Use:   "history APP_ID",
		Short: "A custom app's revisions: what was planned and deployed, newest first",
		Args:  cobra.ExactArgs(1),
		RunE: func(_ *cobra.Command, args []string) error {
			c, _, err := a.client()
			if err != nil {
				return err
			}
			var raw map[string]any
			if err := c.Do(bg(), http.MethodGet, "/v1/custom-apps/"+url.PathEscape(args[0]), nil, &raw); err != nil {
				return err
			}
			if a.G.JSON {
				return printJSON(a.Stdout, raw)
			}
			var rows [][]string
			revs, _ := raw["revisions"].([]any)
			for _, r := range revs {
				m, _ := r.(map[string]any)
				scan, _ := m["scan"].(map[string]any)
				mark := ""
				if m["deployed"] == true {
					mark = "running"
				} else if m["current"] == true {
					mark = "next"
				}
				rows = append(rows, []string{fmt.Sprint(m["revision"]), shortCommit(fmt.Sprint(m["commit"])), dash(fmt.Sprint(m["version"])),
					fmt.Sprint(scan["result"]), dash(strings.TrimSpace(fmt.Sprint(valueOr(m["deployed_at"], "")))), mark})
			}
			return table(a.Stdout, "REV\tCOMMIT\tVERSION\tSCAN\tDEPLOYED\tNOW", rows)
		},
	}
}

func shortCommit(commit string) string {
	if len(commit) > 12 {
		return commit[:12]
	}
	return commit
}

func valueOr(v any, d string) any {
	if v == nil {
		return d
	}
	return v
}

// decodeInto reads the fields the CLI needs from a reply it also prints unchanged.
func decodeInto[T any](raw map[string]any) T {
	var out T
	b, _ := json.Marshal(raw)
	_ = json.Unmarshal(b, &out)
	return out
}
