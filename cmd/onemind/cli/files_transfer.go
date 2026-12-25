// SPDX-License-Identifier: Apache-2.0

package cli

// The rest of `onemind files` (#1232 S8, alpha worklist #14): deciding file requests, uploading a file
// over the resumable upload protocol (tus 1.0.0, the same one the dashboard and the phone use), the
// downloads held in quarantine, and WebDAV app passwords. Every command calls an existing gateway route
// with the person's own sign-in; the gateway decides who may do what. Approving binds the plan the
// command showed (plan_sha256), and a request that needs fresh proof (step-up) is sent to the dashboard.

import (
	"bytes"
	"crypto/sha256"
	"encoding/base64"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"os"
	"path/filepath"
	"regexp"
	"strconv"
	"strings"
	"time"

	"github.com/spf13/cobra"

	onemind "github.com/onemindos/onemindos/sdk/go"
)

// planItem says what one item of a file request's plan covers, in words.
func planItem(it map[string]any) string {
	if p := str(it["path"]); p != "" {
		root := str(it["root"])
		if root == "" {
			root = "shared"
		}
		return root + ":" + p
	}
	if str(it["kind"]) == "photo" {
		return "a private photo"
	}
	return "a private file"
}

// filesDecideCmd is `files requests approve|deny|cancel`. Approve and deny are an owner's decision and
// ask first (--yes skips the question, never the gateway's own checks); cancel withdraws your own request.
func filesDecideCmd(a *App, verb string) *cobra.Command {
	var yes bool
	var reason string
	short := map[string]string{
		"approve": "Approve a waiting file request exactly as shown (POST /v1/files/requests/ID/approve); owners only",
		"deny":    "Turn down a waiting file request (POST /v1/files/requests/ID/deny); owners only",
		"cancel":  "Withdraw a request you made (POST /v1/files/requests/ID/cancel)",
	}[verb]
	cmd := &cobra.Command{
		Use:   verb + " REQUEST_ID",
		Short: short,
		Args:  cobra.ExactArgs(1),
		RunE: func(_ *cobra.Command, args []string) error {
			id := args[0]
			v, err := a.gwDo(http.MethodGet, "/v1/files/requests/"+pathID(id), nil)
			if err != nil {
				return err
			}
			m := obj(v)
			if !a.G.JSON && !a.G.Quiet {
				what := str(obj(m["plan"])["summary"])
				if what == "" {
					what = str(m["type"])
				}
				fmt.Fprintf(a.Stderr, "%s\n  asked by %s · risk %s · expires %s\n", sanitize(what), sanitize(dash(str(obj(m["requested_by"])["id"]))),
					sanitize(dash(str(m["risk"]))), sanitize(dash(str(m["expires_at"]))))
				for _, it := range list(obj(m["plan"])["items"]) {
					fmt.Fprintf(a.Stderr, "  %s\n", sanitize(planItem(obj(it))))
				}
			}
			if state := str(m["state"]); state != "awaiting_approval" {
				return exitWith(ExitConflict, "conflict", fmt.Sprintf("this request is %s, not waiting for a decision", strings.ReplaceAll(dash(state), "_", " ")))
			}
			plan := str(m["plan_sha256"])
			if verb == "approve" && plan == "" {
				return exitWith(ExitConflict, "conflict", "the box did not give this request's plan fingerprint, so it cannot be approved exactly as shown")
			}
			if !yes && verb != "cancel" {
				ok, err := a.confirm(map[string]string{"approve": "Approve exactly this plan?", "deny": "Turn this request down?"}[verb], "--yes")
				if err != nil {
					return err
				}
				if !ok {
					return exitWith(ExitPending, "pending", "nothing decided; the request still waits")
				}
			}
			var out any
			switch verb {
			case "approve":
				out, err = a.gwDo(http.MethodPost, "/v1/files/requests/"+pathID(id)+"/approve", map[string]any{"plan_sha256": plan})
			case "deny":
				body := map[string]any{}
				if reason != "" {
					body["reason"] = reason
				}
				out, err = a.gwDo(http.MethodPost, "/v1/files/requests/"+pathID(id)+"/deny", body)
			default:
				out, err = a.gwDo(http.MethodPost, "/v1/files/requests/"+pathID(id)+"/cancel", nil)
			}
			if err != nil {
				return err
			}
			done := map[string]string{"approve": "Approved", "deny": "Turned down", "cancel": "Withdrew"}[verb]
			return a.printDone(out, "%s the request · now %s.", done, strings.ReplaceAll(dash(str(obj(out)["state"])), "_", " "))
		},
	}
	if verb != "cancel" {
		cmd.Flags().BoolVar(&yes, "yes", false, "skip the yes/no question; the box's own checks still apply")
	}
	if verb == "deny" {
		cmd.Flags().StringVar(&reason, "reason", "", "why, shown to the person who asked")
	}
	return cmd
}

// uploadChunk is the most one PATCH carries: the gateway's default maximum HTTP request body.
const uploadChunk = 256 * 1024

var uploadLocationRE = regexp.MustCompile(`^/v1/files/uploads/(upl_[0-9A-Z]+)$`)

// uploadWait is how long a paced (429) upload step waits; a variable so tests do not sleep.
var uploadWait = func(retryAfter string) {
	s, _ := strconv.Atoi(retryAfter)
	time.Sleep(time.Duration(max(1, min(60, s))) * time.Second)
}

// rawError reads the gateway's JSON error from a raw (non-JSON-call) response.
func rawError(resp *http.Response) error {
	var b struct {
		Error   string `json:"error"`
		Message string `json:"message"`
		Reason  string `json:"reason"`
	}
	raw, _ := io.ReadAll(io.LimitReader(resp.Body, 64<<10))
	_ = json.Unmarshal(raw, &b)
	if b.Message == "" {
		b.Message = http.StatusText(resp.StatusCode)
	}
	return explainGateway(&onemind.Error{Status: resp.StatusCode, Code: b.Error, Message: b.Message, Reason: b.Reason})
}

func uploadOffsetHeader(resp *http.Response, lo, hi int64) (int64, error) {
	n, err := strconv.ParseInt(resp.Header.Get("Upload-Offset"), 10, 64)
	if err != nil || n < lo || n > hi {
		return 0, exitWith(ExitConflict, "conflict", "the box returned an invalid upload offset")
	}
	return n, nil
}

func filesUploadCmd(a *App) *cobra.Command {
	var root, dir, resume string
	var overwrite bool
	cmd := &cobra.Command{
		Use:   "upload LOCAL_FILE --root ROOT [--to /folder] [--overwrite] [--resume UPLOAD_ID]",
		Short: "Upload a file, in resumable pieces (POST and PATCH /v1/files/uploads); the box checks every byte",
		Args:  cobra.ExactArgs(1),
		RunE: func(cmd *cobra.Command, args []string) error {
			if root == "" {
				return usageErr(cmd, "--root is required (see `onemind files roots`)")
			}
			f, err := os.Open(args[0])
			if err != nil {
				return exitWith(ExitUsage, "usage", "cannot read "+args[0]+": "+err.Error())
			}
			defer f.Close()
			st, err := f.Stat()
			if err != nil || !st.Mode().IsRegular() {
				return exitWith(ExitUsage, "usage", args[0]+" is not a file")
			}
			size, name := st.Size(), filepath.Base(args[0])
			h := sha256.New()
			if _, err := io.Copy(h, f); err != nil {
				return err
			}
			sum := hex.EncodeToString(h.Sum(nil))
			c, _, err := a.client()
			if err != nil {
				return err
			}
			a.gw = c
			tus := map[string]string{"Tus-Resumable": "1.0.0"}
			var id string
			var offset int64
			if resume != "" {
				v, err := a.gwDo(http.MethodGet, "/v1/files/uploads/"+pathID(resume), nil)
				if err != nil {
					return err
				}
				m := obj(v)
				length, _ := m["length"].(float64)
				if int64(length) != size || (str(m["sha256"]) != "" && str(m["sha256"]) != sum) {
					return exitWith(ExitConflict, "conflict", "that unfinished upload is a different file")
				}
				id = resume
				got, ok := m["offset"].(float64)
				if offset = int64(got); !ok || offset < 0 || offset > size {
					return exitWith(ExitConflict, "conflict", "the box returned an invalid upload offset")
				}
			} else {
				b64 := func(s string) string { return base64.StdEncoding.EncodeToString([]byte(s)) }
				meta := []string{"filename " + b64(name), "root " + b64(root), "path " + b64(dir), "sha256 " + b64(sum)}
				if overwrite {
					meta = append(meta, "overwrite "+b64("1"))
				}
				hdr := map[string]string{"Tus-Resumable": "1.0.0", "Upload-Length": strconv.FormatInt(size, 10), "Upload-Metadata": strings.Join(meta, ",")}
				resp, err := c.Raw(bg(), http.MethodPost, "/v1/files/uploads", hdr, nil)
				if err != nil {
					return err
				}
				if resp.StatusCode != http.StatusCreated {
					defer resp.Body.Close()
					return rawError(resp)
				}
				resp.Body.Close()
				loc := uploadLocationRE.FindStringSubmatch(resp.Header.Get("Location"))
				if loc == nil {
					return exitWith(ExitConflict, "conflict", "the box returned an invalid upload location")
				}
				id = loc[1]
				if offset, err = uploadOffsetHeader(resp, 0, size); err != nil {
					return err
				}
			}
			progress := !a.G.JSON && !a.G.Quiet
			paced := 0
			for offset < size {
				// A fresh buffer per chunk: the HTTP transport may still be reading the previous request's
				// body after its response came back (a 429 answered before the body was read), so a reused
				// buffer would be overwritten under it.
				buf := make([]byte, min(int64(uploadChunk), size-offset))
				n, err := f.ReadAt(buf, offset)
				if err != nil && err != io.EOF {
					return err
				}
				hdr := map[string]string{"Tus-Resumable": tus["Tus-Resumable"], "Upload-Offset": strconv.FormatInt(offset, 10), "Content-Type": "application/offset+octet-stream"}
				resp, err := c.Raw(bg(), http.MethodPatch, "/v1/files/uploads/"+pathID(id), hdr, buf[:n])
				if err != nil {
					return fmt.Errorf("%w\nThe upload stopped at %s of %s. Go on with: onemind files upload %s --root %s --resume %s", err, jbytes(float64(offset)), jbytes(float64(size)), args[0], root, id)
				}
				if resp.StatusCode == http.StatusTooManyRequests && paced < 3 {
					paced++
					resp.Body.Close()
					uploadWait(resp.Header.Get("Retry-After"))
					continue
				}
				if resp.StatusCode != http.StatusNoContent {
					defer resp.Body.Close()
					return rawError(resp)
				}
				resp.Body.Close()
				if offset, err = uploadOffsetHeader(resp, offset+1, offset+int64(n)); err != nil {
					return err
				}
				paced = 0
				if progress {
					fmt.Fprintf(a.Stderr, "\rUploading %s: %s of %s", sanitize(name), jbytes(float64(offset)), jbytes(float64(size)))
				}
			}
			if progress && size > 0 {
				fmt.Fprintln(a.Stderr)
			}
			v, err := a.gwDo(http.MethodGet, "/v1/files/uploads/"+pathID(id), nil)
			if err != nil {
				return err
			}
			m := obj(v)
			if str(m["state"]) != "done" || str(m["sha256"]) != sum {
				return exitWith(ExitConflict, "conflict", "the box has not verified the whole file; see `onemind files uploads status "+id+"`")
			}
			return a.printDone(v, "Uploaded %s (%s) to %s.", sanitize(name), jbytes(float64(size)), sanitize(str(m["root"])+":"+str(m["path"])))
		},
	}
	cmd.Flags().StringVar(&root, "root", "", "the space (see `onemind files roots`)")
	cmd.Flags().StringVar(&dir, "to", "/", "the folder to put it in")
	cmd.Flags().BoolVar(&overwrite, "overwrite", false, "replace a file of the same name")
	cmd.Flags().StringVar(&resume, "resume", "", "go on with an unfinished upload (the id the stopped upload printed)")
	return cmd
}

func filesUploadsCmd(a *App) *cobra.Command {
	g := &cobra.Command{Use: "uploads", Short: "Unfinished uploads: how far one got, or cancel it"}
	g.AddCommand(&cobra.Command{
		Use:   "status UPLOAD_ID",
		Short: "How far an upload got (GET /v1/files/uploads/ID)",
		Args:  cobra.ExactArgs(1),
		RunE: func(_ *cobra.Command, args []string) error {
			return a.read("/v1/files/uploads/"+pathID(args[0]), func(w io.Writer, v any) error {
				m := obj(v)
				return kv(w, [][2]string{{"file", str(m["root"]) + ":" + str(m["path"])}, {"state", str(m["state"])},
					{"received", jbytes(m["offset"]) + " of " + jbytes(m["length"])}, {"gone if unfinished", dash(str(m["expires_at"]))}})
			})
		},
	}, &cobra.Command{
		Use:   "cancel UPLOAD_ID",
		Short: "Stop an unfinished upload and delete what arrived (DELETE /v1/files/uploads/ID)",
		Args:  cobra.ExactArgs(1),
		RunE: func(_ *cobra.Command, args []string) error {
			if _, _, err := a.gwDoHeaders(http.MethodDelete, "/v1/files/uploads/"+pathID(args[0]), map[string]string{"Tus-Resumable": "1.0.0"}, nil); err != nil {
				return err
			}
			return a.printDone(map[string]any{"id": args[0], "cancelled": true}, "Cancelled the upload. What arrived is deleted.")
		},
	})
	return g
}

func filesDownloadsCmd(a *App) *cobra.Command {
	g := &cobra.Command{Use: "downloads", Short: "Browser downloads held in quarantine, before they reach Files"}
	g.AddCommand(&cobra.Command{
		Use:   "list",
		Short: "Held downloads and why each is held (GET /v1/files/downloads)",
		Args:  cobra.NoArgs,
		RunE: func(*cobra.Command, []string) error {
			return a.read("/v1/files/downloads", func(w io.Writer, v any) error {
				var rows [][]string
				for _, x := range list(obj(v)["items"]) {
					m := obj(x)
					rows = append(rows, []string{str(m["id"]), str(m["name"]), jbytes(m["size"]), str(m["verdict"]), strings.ReplaceAll(str(m["state"]), "_", " "), str(m["received_at"])})
				}
				if len(rows) == 0 {
					fmt.Fprintln(w, "No downloads are held.")
					return nil
				}
				return table(w, "ID\tNAME\tSIZE\tHELD BECAUSE\tSTATE\tRECEIVED", rows)
			})
		},
	})
	show := &cobra.Command{
		Use:   "show DOWNLOAD_ID",
		Short: "Where a download is now: held, in Files, or gone (GET /v1/files/downloads/ID); known for a day after it left",
		Args:  cobra.ExactArgs(1),
		RunE: func(_ *cobra.Command, args []string) error {
			return a.read("/v1/files/downloads/"+pathID(args[0]), func(w io.Writer, v any) error {
				m := obj(v)
				name, note := str(m["name"]), ""
				if str(m["verdict"]) == "unscanned" {
					note = " Not checked for viruses."
				}
				switch str(m["state"]) {
				case "in_files":
					fmt.Fprintf(w, "%s is in Files: %s%s.%s\n", name, str(m["root"]), str(m["path"]), note)
				case "gone":
					fmt.Fprintf(w, "%s is no longer there: it was moved, renamed or deleted.\n", name)
				case "waiting_for_space":
					fmt.Fprintf(w, "%s waits until there is room in Files.%s\n", name, note)
				default:
					fmt.Fprintf(w, "%s is held. %s\n", name, str(m["reason"]))
				}
				return nil
			})
		},
	}
	release := &cobra.Command{
		Use:   "release DOWNLOAD_ID",
		Short: "Ask to move a held download into Files (POST /v1/files/downloads/ID/release); owners only, an owner approves",
		Args:  cobra.ExactArgs(1),
		RunE: func(_ *cobra.Command, args []string) error {
			v, err := a.gwDoKeyed(http.MethodPost, "/v1/files/downloads/"+pathID(args[0])+"/release", idemKey("cli-download-release-", args[0]), nil)
			if err != nil {
				return err
			}
			return a.printRequested("moving the held download into Files", v)
		},
	}
	var yes bool
	discard := &cobra.Command{
		Use:   "discard DOWNLOAD_ID --yes",
		Short: "Delete a held download for good (DELETE /v1/files/downloads/ID)",
		Args:  cobra.ExactArgs(1),
		RunE: func(cmd *cobra.Command, args []string) error {
			if !yes {
				return usageErr(cmd, "deleting for good needs --yes")
			}
			v, err := a.gwDo(http.MethodDelete, "/v1/files/downloads/"+pathID(args[0]), nil)
			if err != nil {
				return err
			}
			return a.printDone(v, "Deleted the held download. It never reached Files.")
		},
	}
	discard.Flags().BoolVar(&yes, "yes", false, "confirm")
	g.AddCommand(show, release, discard)
	return g
}

var appPasswordScopeRE = regexp.MustCompile(`^(home:rw?|shared:rw?|pim:rw)$`)

func filesAppPasswordsCmd(a *App) *cobra.Command {
	g := &cobra.Command{Use: "app-passwords", Short: "Passwords for Finder, Explorer, calendar and contacts apps (WebDAV, CalDAV, CardDAV)"}
	g.AddCommand(&cobra.Command{
		Use:   "list",
		Short: "Your app passwords, never their secrets (GET /v1/files/app-passwords); an owner sees everyone's",
		Args:  cobra.NoArgs,
		RunE: func(*cobra.Command, []string) error {
			return a.read("/v1/files/app-passwords", func(w io.Writer, v any) error {
				var rows [][]string
				for _, x := range list(obj(v)["app_passwords"]) {
					m := obj(x)
					var scopes []string
					for _, s := range list(m["scopes"]) {
						scopes = append(scopes, str(s))
					}
					rows = append(rows, []string{str(m["id"]), str(m["label"]), strings.Join(scopes, " "), str(m["created_at"]), dash(str(m["last_used_at"]))})
				}
				if len(rows) == 0 {
					fmt.Fprintln(w, "No app passwords yet. Make one with: onemind files app-passwords create --label NAME --scope home:rw")
				} else if err := table(w, "ID\tLABEL\tSCOPES\tCREATED\tLAST USED", rows); err != nil {
					return err
				}
				if dav := obj(obj(v)["webdav"]); dav["enabled"] == true {
					fmt.Fprintf(w, "\nConnect a file app to %s on this box (home network or mesh only).\n", sanitize(str(dav["path"])))
				}
				return nil
			})
		},
	})
	var label string
	var scopes []string
	create := &cobra.Command{
		Use:   "create --label NAME --scope home:rw [--scope shared:r]",
		Short: "Make an app password, shown once (POST /v1/files/app-passwords)",
		Args:  cobra.NoArgs,
		RunE: func(cmd *cobra.Command, _ []string) error {
			if strings.TrimSpace(label) == "" || len(scopes) == 0 {
				return usageErr(cmd, "--label and at least one --scope are required")
			}
			for _, s := range scopes {
				if !appPasswordScopeRE.MatchString(s) {
					return usageErr(cmd, "a scope is home:r, home:rw, shared:r, shared:rw or pim:rw (calendar and contacts)")
				}
			}
			v, err := a.gwDo(http.MethodPost, "/v1/files/app-passwords", map[string]any{"label": strings.TrimSpace(label), "scopes": scopes})
			if err != nil {
				return err
			}
			m := obj(v)
			if a.G.JSON {
				return printJSON(a.Stdout, v)
			}
			if a.G.Quiet {
				fmt.Fprintln(a.Stdout, str(m["password"]))
				return nil
			}
			var out bytes.Buffer
			_ = kv(&out, [][2]string{{"user name", str(m["username"])}, {"password", str(m["password"])}})
			fmt.Fprintf(a.Stdout, "%s\nCopy the password now. It is shown only this once.\n", out.String())
			return nil
		},
	}
	create.Flags().StringVar(&label, "label", "", "which device or app uses it, e.g. \"MacBook Finder\"")
	create.Flags().StringArrayVar(&scopes, "scope", nil, "home:r, home:rw, shared:r, shared:rw, or pim:rw alone")
	var yes bool
	revoke := &cobra.Command{
		Use:   "revoke APP_PASSWORD_ID --yes",
		Short: "Stop an app password working now (POST /v1/files/app-passwords/ID/revoke)",
		Args:  cobra.ExactArgs(1),
		RunE: func(cmd *cobra.Command, args []string) error {
			if !yes {
				return usageErr(cmd, "revoking needs --yes")
			}
			v, err := a.gwDo(http.MethodPost, "/v1/files/app-passwords/"+pathID(args[0])+"/revoke", nil)
			if err != nil {
				return err
			}
			return a.printDone(v, "Revoked. The next sign-in with that password fails.")
		},
	}
	revoke.Flags().BoolVar(&yes, "yes", false, "confirm")
	g.AddCommand(create, revoke)
	return g
}
