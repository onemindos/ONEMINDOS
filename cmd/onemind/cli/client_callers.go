// SPDX-License-Identifier: Apache-2.0

package cli

// Commands for the routes the phone and desktop clients landed with (#1661): moments (the calm card
// rail and its settings), pick up where you left off (continuity), reading a Legacy answer aloud, and
// asking a joined phone for a sensor. Nothing here approves anything. A sensor request only asks: the
// phone's owner answers it on the phone, and the box never turns a sensor on by itself.

import (
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"os"
	"regexp"
	"time"

	onemind "github.com/onemindos/onemindos/sdk/go"
	"github.com/spf13/cobra"
)

var deviceIDUnsafe = regexp.MustCompile(`[^A-Za-z0-9_-]+`)

// cliDeviceID is this machine as a continuity device: the flag, else "cli-<hostname>".
func cliDeviceID(flag string) string {
	if flag != "" {
		return flag
	}
	h, _ := os.Hostname()
	id := "cli-" + deviceIDUnsafe.ReplaceAllString(h, "-")
	if len(id) > 64 {
		id = id[:64]
	}
	return id
}

func momentsCommands(a *App) []*cobra.Command {
	root := &cobra.Command{Use: "moments", Short: "The calm card rail: what the box thinks you should see now (GET /v1/me/moments)"}
	var mode string
	ls := &cobra.Command{
		Use: "list", Short: "Your moments now, at most five, and how many are held back", Args: cobra.NoArgs,
		RunE: func(*cobra.Command, []string) error {
			v, err := a.gwDo(http.MethodGet, "/v1/me/moments"+query("mode", mode), nil)
			if err != nil {
				return err
			}
			if a.G.JSON {
				return printJSON(a.Stdout, v)
			}
			m := obj(v)
			rows := [][]string{}
			for _, x := range list(m["moments"]) {
				c := obj(x)
				rows = append(rows, []string{str(c["id"]), str(c["app"]), str(c["class"]), sanitize(str(c["title"])), sanitize(str(c["line"])), sanitize(str(c["why"]))})
			}
			if len(rows) == 0 {
				fmt.Fprintf(a.Stdout, "Nothing needs you in %s mode.\n", str(m["mode"]))
			} else if err := table(a.Stdout, "ID\tAPP\tCLASS\tTITLE\tLINE\tWHY", rows); err != nil {
				return err
			}
			if jnum(m["held"]) != "0" || jnum(m["more"]) != "0" {
				fmt.Fprintf(a.Stdout, "%s held back by the mode, %s more not shown.\n", jnum(m["held"]), jnum(m["more"]))
			}
			return nil
		},
	}
	ls.Flags().StringVar(&mode, "mode", "", "calm, focus, away, night, ops or omni (default: your current mode)")
	var scope string
	dismiss := &cobra.Command{
		Use: "dismiss MOMENT_ID", Short: "Hide a moment; --scope kind mutes that kind, --scope app mutes the app (POST /v1/me/moments/ID/dismiss)", Args: cobra.ExactArgs(1),
		RunE: func(cmd *cobra.Command, args []string) error {
			if scope != "this" && scope != "kind" && scope != "app" {
				return usageErr(cmd, "--scope must be this, kind or app")
			}
			v, err := a.gwDo(http.MethodPost, "/v1/me/moments/"+pathID(args[0])+"/dismiss", map[string]any{"scope": scope})
			if err != nil {
				return err
			}
			return a.printDone(v, "Dismissed %s (%s).", sanitize(args[0]), scope)
		},
	}
	dismiss.Flags().StringVar(&scope, "scope", "this", "this (just this card), kind (Fewer like this) or app (Not from this app)")
	var pushLimit int
	var mute, unmute []string
	settings := &cobra.Command{
		Use: "settings", Short: "Show or change what may reach you (GET and PUT /v1/me/moments/settings)", Args: cobra.NoArgs,
		RunE: func(cmd *cobra.Command, _ []string) error {
			cur, err := a.gwDo(http.MethodGet, "/v1/me/moments/settings", nil)
			if err != nil {
				return err
			}
			v := cur
			if cmd.Flags().Changed("push-limit") || len(mute) > 0 || len(unmute) > 0 {
				c := obj(cur)
				limit := 3
				if f, ok := c["push_limit"].(float64); ok {
					limit = int(f)
				}
				if cmd.Flags().Changed("push-limit") {
					if pushLimit < 0 || pushLimit > 3 {
						return usageErr(cmd, "--push-limit is 0 to 3: the box never pushes more than three a day")
					}
					limit = pushLimit
				}
				muted := []string{}
				for _, x := range list(c["muted"]) {
					s := str(x)
					drop := false
					for _, u := range unmute {
						drop = drop || u == s
					}
					if !drop {
						muted = append(muted, s)
					}
				}
				for _, m := range mute {
					have := false
					for _, s := range muted {
						have = have || s == m
					}
					if !have {
						muted = append(muted, m)
					}
				}
				v, err = a.gwDo(http.MethodPut, "/v1/me/moments/settings", map[string]any{"push_limit": limit, "muted": muted})
				if err != nil {
					return err
				}
			}
			if a.G.JSON {
				return printJSON(a.Stdout, v)
			}
			m := obj(v)
			fmt.Fprintf(a.Stdout, "Pushes today: %s of %s", jnum(m["pushes_used"]), jnum(m["push_limit"]))
			if r := str(m["push_window_resets_at"]); r != "" {
				fmt.Fprintf(a.Stdout, " (resets %s)", r)
			}
			fmt.Fprintf(a.Stdout, "\nMuted: %s\n", joinStrs(m["muted"], 0))
			return nil
		},
	}
	settings.Flags().IntVar(&pushLimit, "push-limit", 3, "pushes a day from attention moments (0 to 3)")
	settings.Flags().StringArrayVar(&mute, "mute", nil, "mute APP, or APP:KIND for one kind (repeatable)")
	settings.Flags().StringArrayVar(&unmute, "unmute", nil, "stop muting APP or APP:KIND (repeatable)")
	root.AddCommand(ls, dismiss, settings)
	return []*cobra.Command{root}
}

func continuityCommands(a *App) []*cobra.Command {
	root := &cobra.Command{Use: "continuity", Short: "Pick up where you left off on another device (/v1/me/continuity)"}
	var device, label, kind, link, title string
	devFlag := func(c *cobra.Command) {
		c.Flags().StringVar(&device, "device", "", "this device's id (default: cli-<hostname>)")
	}
	ls := &cobra.Command{
		Use: "list", Short: "What your other devices have open now, newest first", Args: cobra.NoArgs,
		RunE: func(*cobra.Command, []string) error {
			v, err := a.gwDo(http.MethodGet, "/v1/me/continuity"+query("device", cliDeviceID(device)), nil)
			if err != nil {
				return err
			}
			if a.G.JSON {
				return printJSON(a.Stdout, v)
			}
			rows := [][]string{}
			for _, x := range list(obj(v)["items"]) {
				p, d := obj(obj(x)["pointer"]), obj(obj(x)["device"])
				rows = append(rows, []string{sanitize(str(d["label"])), str(p["kind"]), sanitize(str(p["title"])), sanitize(str(p["link"])), str(obj(x)["updated_at"])})
			}
			if len(rows) == 0 {
				fmt.Fprintln(a.Stdout, "None of your other devices has anything open.")
				return nil
			}
			return table(a.Stdout, "DEVICE\tKIND\tTITLE\tLINK\tUPDATED", rows)
		},
	}
	devFlag(ls)
	publish := &cobra.Command{
		Use: "publish", Short: "Tell the box what this device has open, as a pointer only; kept 12 hours (PUT /v1/me/continuity)", Args: cobra.NoArgs,
		RunE: func(cmd *cobra.Command, _ []string) error {
			if title == "" || link == "" {
				return usageErr(cmd, "--title and --link (an onemind:// address) are required")
			}
			id := cliDeviceID(device)
			if label == "" {
				label = id
			}
			v, err := a.gwDo(http.MethodPut, "/v1/me/continuity", map[string]any{
				"device":  map[string]any{"id": id, "label": label, "kind": "other"},
				"pointer": map[string]any{"kind": kind, "link": link, "title": title},
			})
			if err != nil {
				return err
			}
			return a.printDone(v, "Your other devices can now pick up %q from %s.", sanitize(title), sanitize(id))
		},
	}
	devFlag(publish)
	publish.Flags().StringVar(&label, "label", "", "how your other devices name this one (default: its id)")
	publish.Flags().StringVar(&kind, "kind", "space", "space, record, legacy, search, map or move")
	publish.Flags().StringVar(&link, "link", "", "an onemind:// address")
	publish.Flags().StringVar(&title, "title", "", "what it is, in a few words")
	stop := &cobra.Command{
		Use: "stop", Short: "Stop sharing what this device has open; its pointer is deleted now (DELETE /v1/me/continuity)", Args: cobra.NoArgs,
		RunE: func(*cobra.Command, []string) error {
			id := cliDeviceID(device)
			if _, err := a.gwDo(http.MethodDelete, "/v1/me/continuity"+query("device", id), nil); err != nil {
				return err
			}
			return a.printDone(map[string]any{"device": id, "stopped": true}, "%s no longer shares what it has open.", sanitize(id))
		},
	}
	devFlag(stop)
	root.AddCommand(ls, publish, stop)
	return []*cobra.Command{root}
}

// legacySpeakCommand is `onemind legacy speak`: the box's own voice reads a text aloud (POST /v1/legacy/speak).
// The audio is made on the box and never stored there. It is a WAV file, so it goes to a file or to a pipe.
func legacySpeakCommand(a *App) *cobra.Command {
	var outPath string
	c := &cobra.Command{
		Use: "speak TEXT", Short: "Have the box's own voice read a text aloud into a WAV file (POST /v1/legacy/speak)", Args: cobra.ExactArgs(1),
		RunE: func(cmd *cobra.Command, args []string) error {
			if outPath == "" {
				return usageErr(cmd, "--out FILE.wav is required (use - for standard output, for a pipe such as `| aplay`)")
			}
			if outPath == "-" && a.G.JSON {
				return usageErr(cmd, "--json cannot go with --out -")
			}
			body, err := json.Marshal(map[string]string{"text": args[0]})
			if err != nil {
				return err
			}
			cl, _, err := a.client()
			if err != nil {
				return err
			}
			resp, err := cl.Raw(bg(), http.MethodPost, "/v1/legacy/speak", map[string]string{"Content-Type": "application/json", "Accept": "audio/wav"}, body)
			if err != nil {
				return explainGateway(err)
			}
			defer resp.Body.Close()
			audio, err := io.ReadAll(io.LimitReader(resp.Body, 64<<20))
			if err != nil {
				return err
			}
			if resp.StatusCode != http.StatusOK {
				var eb struct {
					Error, Message, Reason string
				}
				_ = json.Unmarshal(audio, &eb)
				code := eb.Error
				if code == "" {
					code = speakCode(resp.StatusCode)
				}
				return explainGateway(&onemind.Error{Status: resp.StatusCode, Code: code, Message: eb.Message, Reason: eb.Reason})
			}
			if outPath == "-" {
				_, err = a.Stdout.Write(audio)
				return err
			}
			if err := os.WriteFile(outPath, audio, 0o600); err != nil {
				return exitWith(ExitError, "error", "cannot write "+outPath+": "+err.Error())
			}
			return a.printDone(map[string]any{"file": outPath, "bytes": len(audio)}, "Wrote %d bytes of speech to %s.", len(audio), outPath)
		},
	}
	c.Flags().StringVarP(&outPath, "out", "o", "", "where to write the WAV file (- for standard output)")
	return c
}

func speakCode(status int) string {
	switch status {
	case http.StatusUnauthorized:
		return "unauthenticated"
	case http.StatusForbidden:
		return "permission_denied"
	case http.StatusNotFound:
		return "not_found"
	case http.StatusServiceUnavailable:
		return "unavailable"
	}
	return "unexpected_response"
}

func phonesCommands(a *App) []*cobra.Command {
	root := &cobra.Command{Use: "phones", Short: "Phones joined to this box as light nodes (/v1/phone-nodes)"}
	root.AddCommand(&cobra.Command{
		Use: "list", Short: "Joined phones, how they are, and what each has agreed to lend", Args: cobra.NoArgs,
		RunE: func(*cobra.Command, []string) error {
			v, err := a.gwDo(http.MethodGet, "/v1/phone-nodes", nil)
			if err != nil {
				return err
			}
			if a.G.JSON {
				return printJSON(a.Stdout, v)
			}
			rows := [][]string{}
			now := time.Now()
			for _, x := range list(v) {
				p := obj(x)
				bat := "-"
				if b := jnum(p["battery_pct"]); b != "-" {
					bat = b + "%"
				}
				rows = append(rows, []string{str(p["id"]), sanitize(str(p["label"])), str(p["status"]), age(str(p["last_seen"]), now), bat, str(p["network"]), joinStrs(p["lends"], 0)})
			}
			if len(rows) == 0 {
				fmt.Fprintln(a.Stdout, "No phone has joined this box yet.")
				return nil
			}
			return table(a.Stdout, "ID\tPHONE\tSTATUS\tLAST SEEN\tBATTERY\tNETWORK\tLENDS", rows)
		},
	})
	var sensor, reason string
	ask := &cobra.Command{
		Use: "request-sensor PHONE_ID", Short: "Ask a phone to lend a sensor; the phone's owner decides on the phone (POST /v1/phone-nodes/ID/sensor-requests)", Args: cobra.ExactArgs(1),
		RunE: func(cmd *cobra.Command, args []string) error {
			if sensor == "" || reason == "" {
				return usageErr(cmd, "--sensor (camera, microphone, gps or notifications) and --reason are required")
			}
			v, err := a.gwDoKeyed(http.MethodPost, "/v1/phone-nodes/"+pathID(args[0])+"/sensor-requests", idemKey("sensor-", args[0], sensor, reason),
				map[string]any{"sensor": sensor, "reason": reason})
			if err != nil {
				return err
			}
			return a.printDone(v, "Asked %s for its %s (%s). Nothing is turned on until the phone's owner allows it on the phone.", sanitize(args[0]), sensor, str(obj(v)["id"]))
		},
	}
	ask.Flags().StringVar(&sensor, "sensor", "", "camera, microphone, gps or notifications")
	ask.Flags().StringVar(&reason, "reason", "", "why, in a sentence the phone's owner will read (up to 200 characters)")
	root.AddCommand(ask)
	return []*cobra.Command{root}
}

func init() { groups = append(groups, momentsCommands, continuityCommands, phonesCommands) }
