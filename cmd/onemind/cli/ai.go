// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"errors"
	"fmt"
	"net/http"

	"github.com/spf13/cobra"
)

// aiCommands is `onemind ai` (Settings > AI, worklist #33 and #34): the model provider and its API key,
// Legacy chat, and the built-in AI's rule. A key travels sealed to the box and is never printed; a
// change waits in Approvals for an owner. Changing the rule to "on" needs the owner's step-up.
func aiCommands(a *App) []*cobra.Command {
	root := &cobra.Command{Use: "ai", Short: "The AI model provider, its API key, Legacy chat and the built-in AI's rule (owner only)"}
	show := &cobra.Command{Use: "show", Short: "Show the provider, model, chat, voice and rule (the key is never shown)", Args: cobra.NoArgs,
		RunE: func(*cobra.Command, []string) error {
			v, err := a.gwDo(http.MethodGet, "/v1/ai", nil)
			if err != nil {
				return err
			}
			return printAI(a, v)
		}}
	var keyStdin, stored bool
	var provider, model string
	test := &cobra.Command{Use: "test", Short: "Try an API key (typed hidden, from --key-stdin, or the stored one with --stored); nothing is saved",
		Args: cobra.NoArgs,
		RunE: func(cmd *cobra.Command, _ []string) error {
			body := map[string]any{"provider": provider}
			if model != "" {
				body["model"] = model
			}
			if !stored {
				sealed, err := a.sealAIKey(cmd, keyStdin, provider)
				if err != nil {
					return err
				}
				body["sealed"] = sealed
			}
			v, err := a.gwDoKeyed(http.MethodPost, "/v1/ai/test", freshKey(), body)
			if err != nil {
				return err
			}
			if a.G.JSON {
				return printJSON(a.Stdout, v)
			}
			fmt.Fprintln(a.Stdout, sanitize(str(obj(v)["message"])))
			for _, m := range list(obj(v)["models"]) {
				fmt.Fprintf(a.Stdout, "  %s\t%s\n", sanitize(str(obj(m)["id"])), sanitize(str(obj(m)["display_name"])))
			}
			if obj(v)["ok"] != true {
				return exitWith(ExitConflict, "conflict", "the key did not connect")
			}
			return nil
		}}
	test.Flags().BoolVar(&keyStdin, "key-stdin", false, "read the API key from standard input")
	test.Flags().BoolVar(&stored, "stored", false, "try the key already stored on the box")
	test.Flags().StringVar(&provider, "provider", "anthropic", "the model provider")
	test.Flags().StringVar(&model, "model", "", "also check that the key may use this model")
	test.MarkFlagsMutuallyExclusive("key-stdin", "stored")

	var setKeyStdin, newKey, clearKey bool
	var setProvider, setModel, chat, idem string
	set := &cobra.Command{Use: "set", Short: "Request a change for owner approval: a new key, the model, Legacy chat on or off",
		Args: cobra.NoArgs,
		RunE: func(cmd *cobra.Command, _ []string) error {
			now, err := a.gwDo(http.MethodGet, "/v1/ai", nil)
			if err != nil {
				return err
			}
			current := obj(now)
			body := map[string]any{"provider": setProvider, "expected_version": current["version"], "key": "keep"}
			body["model"] = nil
			if m := str(current["model"]); m != "" {
				body["model"] = m
			}
			if setModel != "" {
				body["model"] = setModel
			}
			body["chat_enabled"] = current["chat_enabled"] == true
			switch chat {
			case "":
			case "on":
				body["chat_enabled"] = true
			case "off":
				body["chat_enabled"] = false
			default:
				return usageErr(cmd, "--chat is on or off")
			}
			switch {
			case clearKey:
				body["key"] = "clear"
			case newKey || setKeyStdin:
				sealed, err := a.sealAIKey(cmd, setKeyStdin, setProvider)
				if err != nil {
					return err
				}
				body["key"], body["sealed"] = "set", sealed
			}
			if idem == "" {
				idem = freshKey()
			}
			action, err := a.gwDoKeyed(http.MethodPost, "/v1/ai/settings", idem, body)
			if err != nil {
				return err
			}
			return a.printRequested("AI settings change", action)
		}}
	set.Flags().BoolVar(&newKey, "key", false, "enter a new API key (typed hidden)")
	set.Flags().BoolVar(&setKeyStdin, "key-stdin", false, "read a new API key from standard input")
	set.Flags().BoolVar(&clearKey, "clear-key", false, "remove the stored key")
	set.Flags().StringVar(&setProvider, "provider", "anthropic", "the model provider")
	set.Flags().StringVar(&setModel, "model", "", "the provider's model id, for example claude-opus-5-5")
	set.Flags().StringVar(&chat, "chat", "", "turn Legacy chat on or off")
	set.Flags().StringVar(&idem, "idempotency-key", "", "repeat this key to retry the same request")
	set.MarkFlagsMutuallyExclusive("key", "key-stdin", "clear-key")

	var appStart string
	rules := &cobra.Command{Use: "rules", Short: "Let the built-in AI start installed apps without asking (--app-start on|off)", Args: cobra.NoArgs,
		RunE: func(cmd *cobra.Command, _ []string) error {
			if appStart != "on" && appStart != "off" {
				return usageErr(cmd, "--app-start is on or off")
			}
			v, err := a.gwDoKeyed(http.MethodPut, "/v1/ai/rules", freshKey(), map[string]any{"app_start": appStart == "on"})
			if err != nil {
				return err
			}
			if a.G.JSON {
				return printJSON(a.Stdout, v)
			}
			return printAIRule(a, obj(v))
		}}
	rules.Flags().StringVar(&appStart, "app-start", "", "on or off")
	root.AddCommand(show, test, set, rules)
	return []*cobra.Command{root}
}

func (a *App) sealAIKey(cmd *cobra.Command, pipe bool, provider string) (map[string]string, error) {
	if pipe && a.G.TokenStdin {
		return nil, usageErr(cmd, "--key-stdin cannot share stdin with --token-stdin")
	}
	public, err := a.gwDo(http.MethodGet, "/v1/secrets/public-key", nil)
	if err != nil {
		return nil, err
	}
	key, err := a.connectorKey(pipe, provider, "API key")
	if err != nil {
		return nil, err
	}
	if len(key) < 16 {
		return nil, errors.New("that does not look like an API key")
	}
	return sealSecret(obj(public), "@ai/"+provider, "provider", key)
}

func printAI(a *App, v any) error {
	if a.G.JSON {
		return printJSON(a.Stdout, v)
	}
	view := obj(v)
	key := "no key stored"
	if view["key_set"] == true {
		key = "key stored, ends in " + sanitize(str(view["key_last4"]))
	}
	fmt.Fprintf(a.Stdout, "Provider: %s (%s)\nModel: %s\n", dash(sanitize(str(view["provider"]))), key, dash(sanitize(str(view["model"]))))
	fmt.Fprintf(a.Stdout, "Chat: %s\n", sanitize(str(obj(view["chat"])["message"])))
	fmt.Fprintf(a.Stdout, "Voice: %s\n", sanitize(str(obj(view["voice"])["message"])))
	if id := str(view["pending_action_id"]); id != "" {
		fmt.Fprintf(a.Stdout, "Waiting for an owner: %s\n", sanitize(id))
	}
	return printAIRule(a, obj(view["rule"]))
}

func printAIRule(a *App, rule map[string]any) error {
	state := "off"
	if rule["on"] == true {
		state = "on until " + sanitize(str(rule["expires_at"]))
	}
	fmt.Fprintf(a.Stdout, "Built-in AI may start apps without asking: %s\n", state)
	for _, line := range list(rule["text"]) {
		fmt.Fprintf(a.Stdout, "  - %s\n", sanitize(str(line)))
	}
	return nil
}
