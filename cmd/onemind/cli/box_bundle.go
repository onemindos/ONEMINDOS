// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"crypto/sha256"
	"encoding/base64"
	"encoding/hex"
	"fmt"
	"io"
	"net/http"
	"os"
	"regexp"
	"strings"

	"github.com/spf13/cobra"
	"golang.org/x/term"
)

// The largest .omb file the gateway accepts (core/onemind_core/boxbundle/recovery.py MAX_BUNDLE).
const maxBundle = 1 << 20

var exportIDPattern = regexp.MustCompile(`^[A-Za-z0-9-]{1,64}$`)

// boxBundleCommands: recovery bundles (docs/architecture/BOX-EXPORT-IMPORT.md §9). Export and import
// only file requests; the owner approves them, with step-up, in the dashboard or on the phone.
func boxBundleCommands(a *App) []*cobra.Command {
	group := &cobra.Command{Use: "box", Short: "Export, inspect and import encrypted box recovery bundles (owner)"}

	var withPassphrase bool
	var reason string
	export := &cobra.Command{
		Use:   "export",
		Short: "Request an encrypted recovery bundle (kit key on stdin; --passphrase adds a second line)",
		Long: "Files a box.export.download request. The printed recovery key is read from stdin (never echoed) and held " +
			"in the box's memory only until the owner approves. After approval, save the file with `onemind box download`.",
		Args: cobra.NoArgs,
		RunE: func(cmd *cobra.Command, _ []string) error {
			secrets, err := bundleSecrets(cmd, a, withPassphrase)
			if err != nil {
				return err
			}
			body := map[string]any{"recovery_key": secrets[0]}
			if withPassphrase {
				body["passphrase"] = secrets[1]
			}
			if reason != "" {
				body["reason"] = reason
			}
			v, err := a.gwDoKeyed(http.MethodPost, "/v1/box/exports", freshKey(), body)
			if err != nil {
				return err
			}
			return a.printRequested("box export", v)
		},
	}
	export.Flags().BoolVar(&withPassphrase, "passphrase", false, "also let a passphrase open the file (read as a second line)")
	export.Flags().StringVar(&reason, "reason", "", "why, shown to the owner")

	var out string
	download := &cobra.Command{
		Use:   "download EXPORT_ID --out FILE",
		Short: "Save an approved export's encrypted .omb file (once, within an hour)",
		Args:  cobra.ExactArgs(1),
		RunE: func(cmd *cobra.Command, args []string) error {
			if !exportIDPattern.MatchString(args[0]) {
				return usageErr(cmd, "EXPORT_ID is the approved action's id")
			}
			if strings.TrimSpace(out) == "" {
				return usageErr(cmd, "--out is required")
			}
			v, err := a.gwDo(http.MethodGet, "/v1/box/exports/"+args[0]+"/file", nil)
			if err != nil {
				return err
			}
			file := obj(v)
			raw, err := base64.StdEncoding.DecodeString(str(file["bundle"]))
			sum := sha256.Sum256(raw)
			if err != nil || len(raw) == 0 || hex.EncodeToString(sum[:]) != str(file["sha256"]) {
				return fmt.Errorf("the gateway sent a damaged bundle; export again")
			}
			if err := writeFile0600(out, raw); err != nil {
				return err
			}
			if a.G.JSON {
				return printJSON(a.Stdout, map[string]any{"path": out, "sha256": file["sha256"], "size": len(raw)})
			}
			return kv(a.Stdout, [][2]string{{"saved", sanitize(out)}, {"sha256", str(file["sha256"])}})
		},
	}
	download.Flags().StringVar(&out, "out", "", "where to write the .omb file (mode 0600)")

	var root string
	var usePassphrase bool
	openBody := func(cmd *cobra.Command, path string) (map[string]any, error) {
		raw, err := readBundle(path)
		if err != nil {
			return nil, err
		}
		if root != "" && !regexp.MustCompile(`^[a-f0-9]{64}$`).MatchString(root) {
			return nil, usageErr(cmd, "--root is the 64-character fabric root fingerprint printed with the kit")
		}
		secret, err := readCopySecret(cmd, a, map[bool]string{true: "Passphrase", false: "Recovery key"}[usePassphrase], 1100)
		if err != nil {
			return nil, err
		}
		body := map[string]any{"bundle": base64.StdEncoding.EncodeToString(raw)}
		if usePassphrase {
			body["passphrase"] = strings.TrimRight(string(secret), "\r\n")
		} else {
			body["recovery_key"] = strings.TrimSpace(string(secret))
		}
		if root != "" {
			body["root_fingerprint"] = root
		}
		return body, nil
	}
	addOpenFlags := func(cmd *cobra.Command) {
		cmd.Flags().StringVar(&root, "root", "", "fabric root fingerprint from the kit (default: this box's own)")
		cmd.Flags().BoolVar(&usePassphrase, "passphrase", false, "open with the export passphrase instead of the kit key")
	}

	inspect := &cobra.Command{
		Use:   "inspect FILE",
		Short: "Check a bundle and show what an import would change (kit key on stdin; writes nothing)",
		Args:  cobra.ExactArgs(1),
		RunE: func(cmd *cobra.Command, args []string) error {
			body, err := openBody(cmd, args[0])
			if err != nil {
				return err
			}
			v, err := a.gwDo(http.MethodPost, "/v1/box/imports/inspect", body)
			if err != nil {
				return err
			}
			return a.printInspection(v)
		},
	}
	addOpenFlags(inspect)

	var sections []string
	var dryRun bool
	var importReason string
	importCmd := &cobra.Command{
		Use:   "import FILE",
		Short: "Request owner approval to import a bundle's box settings (kit key on stdin)",
		Long: "Files a plan-bound box.import request for the chosen sections (box: name and time zone; updates: the update " +
			"policy). Nothing changes until the owner approves. --dry-run shows the plan and files nothing.",
		Args: cobra.ExactArgs(1),
		RunE: func(cmd *cobra.Command, args []string) error {
			body, err := openBody(cmd, args[0])
			if err != nil {
				return err
			}
			if dryRun {
				v, err := a.gwDo(http.MethodPost, "/v1/box/imports/inspect", body)
				if err != nil {
					return err
				}
				return a.printInspection(v)
			}
			body["sections"] = sections
			if importReason != "" {
				body["reason"] = importReason
			}
			v, err := a.gwDoKeyed(http.MethodPost, "/v1/box/imports", freshKey(), body)
			if err != nil {
				return err
			}
			return a.printRequested("box import", v)
		},
	}
	addOpenFlags(importCmd)
	importCmd.Flags().StringSliceVar(&sections, "sections", []string{"box", "updates"}, "what to import: box, updates")
	importCmd.Flags().BoolVar(&dryRun, "dry-run", false, "show the plan only")
	importCmd.Flags().StringVar(&importReason, "reason", "", "why, shown to the owner")

	group.AddCommand(export, download, inspect, importCmd)
	return []*cobra.Command{group}
}

func readBundle(path string) ([]byte, error) {
	f, err := os.Open(path)
	if err != nil {
		return nil, err
	}
	defer f.Close()
	raw, err := io.ReadAll(io.LimitReader(f, maxBundle+1))
	if err != nil {
		return nil, err
	}
	if len(raw) > maxBundle {
		return nil, fmt.Errorf("%s is larger than a box accepts (%d bytes)", sanitize(path), maxBundle)
	}
	return raw, nil
}

// bundleSecrets reads the recovery key and, when asked, a passphrase: two no-echo prompts at a
// terminal, or two lines on stdin.
func bundleSecrets(cmd *cobra.Command, a *App, passphrase bool) ([]string, error) {
	if a.G.TokenStdin {
		return nil, usageErr(cmd, "use a signed-in context when stdin carries the recovery key")
	}
	var lines []string
	if file, ok := a.Stdin.(*os.File); ok && a.Interactive() {
		prompts := []string{"Recovery key"}
		if passphrase {
			prompts = append(prompts, "Passphrase (12 characters or more)")
		}
		for _, prompt := range prompts {
			fmt.Fprint(a.Stderr, prompt+": ")
			raw, err := term.ReadPassword(int(file.Fd()))
			fmt.Fprintln(a.Stderr)
			if err != nil {
				return nil, err
			}
			lines = append(lines, string(raw))
		}
	} else {
		raw, err := io.ReadAll(io.LimitReader(a.Stdin, 2048+1))
		if err != nil {
			return nil, err
		}
		if len(raw) > 2048 {
			return nil, usageErr(cmd, "stdin exceeds its size limit")
		}
		lines = strings.Split(strings.TrimRight(string(raw), "\r\n"), "\n")
	}
	want := 1
	if passphrase {
		want = 2
	}
	if len(lines) != want {
		return nil, usageErr(cmd, fmt.Sprintf("stdin must hold %d line(s): the recovery key%s", want,
			map[bool]string{true: ", then the passphrase", false: ""}[passphrase]))
	}
	lines[0] = strings.TrimSpace(lines[0])
	if passphrase {
		lines[1] = strings.TrimRight(lines[1], "\r")
		if len(lines[1]) < 12 {
			return nil, usageErr(cmd, "the passphrase needs 12 characters or more")
		}
	}
	return lines, nil
}

func (a *App) printInspection(v any) error {
	if a.G.JSON {
		return printJSON(a.Stdout, v)
	}
	doc := obj(v)
	source := obj(doc["source"])
	rows := [][2]string{
		{"bundle", str(doc["bundle_sha256"])},
		{"from box", sanitize(str(source["box_name"])) + " (" + sanitize(str(source["instance_id"])) + ")"},
		{"made", str(source["created_at"])},
	}
	if err := kv(a.Stdout, rows); err != nil {
		return err
	}
	fmt.Fprintln(a.Stdout, "\nWhat an import would do:")
	for _, line := range list(doc["plan"]) {
		l := obj(line)
		fmt.Fprintf(a.Stdout, "  %-12s %-28s %s\n", sanitize(str(l["action"])), sanitize(str(l["section"])+" "+str(l["field"])),
			sanitize(fmt.Sprint(l["incoming"])))
	}
	for _, path := range list(doc["skipped"]) {
		fmt.Fprintf(a.Stdout, "  %-12s %s\n", "skipped", sanitize(str(path)))
	}
	return nil
}
