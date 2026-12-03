// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"errors"
	"fmt"
	"io"
	"net/http"
	"net/url"
	"os"
	"strings"

	"github.com/spf13/cobra"
)

// meshDevice, meshDeviceList and meshDeviceKey are the bodies of /v1/mesh/devices* (core mesh_devices.py).
type meshDevice struct {
	ID       string `json:"id"`
	Label    string `json:"label"`
	PersonID string `json:"person_id"`
	Online   bool   `json:"online"`
	Mine     bool   `json:"mine"`
}

type meshPendingKey struct {
	ActionID  string `json:"action_id"`
	Label     string `json:"label"`
	ExpiresAt string `json:"expires_at"`
}

type meshDeviceList struct {
	Mesh        string           `json:"mesh"`
	Control     string           `json:"control"`
	Devices     []meshDevice     `json:"devices"`
	PendingKeys []meshPendingKey `json:"pending_keys"`
}

type meshDeviceKey struct {
	ActionID   string `json:"action_id"`
	Label      string `json:"label"`
	User       string `json:"user"`
	ControlURL string `json:"control_url"`
	AuthKey    string `json:"auth_key"`
	ExpiresAt  string `json:"expires_at"`
}

type meshDeviceAction struct {
	ID    string `json:"id"`
	State string `json:"state"`
	Plan  *struct {
		Summary string   `json:"summary"`
		Steps   []string `json:"steps"`
	} `json:"plan"`
}

// meshDeviceCommand is `onemind mesh device` (NETWORKING.md §5.5): people's phones and laptops on the mesh.
// `add` files the action mesh.device.add (an owner approves it), `key` collects the approved one-time key
// once, `revoke` expires a key nobody used, `list` and `remove` show and take devices off the mesh.
func meshDeviceCommand(a *App) *cobra.Command {
	d := &cobra.Command{Use: "device", Short: "People's phones and laptops on the mesh: add (needs an owner's approval), list, remove"}
	var person, label, authID string
	add := &cobra.Command{
		Use:   "add --label NAME [--for PERSON] [--auth-id ID]",
		Short: "Ask to add a phone or laptop to the mesh; an owner approves it, then collect its key with `mesh device key`",
		Long: "Files mesh.device.add (POST /v1/mesh/devices). By default the box mints a single-use key valid 10 minutes " +
			"that you collect once after an owner approves. With --auth-id (iPhone, iPad) the owner's approval registers " +
			"the device that shows that id on Headscale's sign-in page instead. An adult adds only their own devices.",
		Args: cobra.NoArgs,
		RunE: func(cmd *cobra.Command, _ []string) error {
			if strings.TrimSpace(label) == "" {
				return exitWith(ExitUsage, "usage", "mesh device add: --label is required (a name for the device)")
			}
			body := map[string]any{"label": label}
			if person != "" {
				body["person_id"] = person
			}
			if authID != "" {
				body["method"] = "register"
				body["auth_id"] = authID
			}
			c, _, err := a.client()
			if err != nil {
				return err
			}
			var act meshDeviceAction
			// one key per run: a dropped connection is retried safely, a second run is a new request
			if err := c.DoIdempotent(bg(), http.MethodPost, "/v1/mesh/devices", freshKey(), body, &act); err != nil {
				return explainGateway(err)
			}
			if a.G.JSON {
				return printJSON(a.Stdout, act)
			}
			fmt.Fprintf(a.Stdout, "request %s: %s\n", sanitize(act.ID), sanitize(act.State))
			if act.Plan != nil {
				fmt.Fprintf(a.Stdout, "plan: %s\n", sanitize(act.Plan.Summary))
				for _, s := range act.Plan.Steps {
					fmt.Fprintf(a.Stdout, "  - %s\n", sanitize(s))
				}
			}
			if authID == "" {
				fmt.Fprintf(a.Stdout, "After an owner approves it, collect the key once: onemind mesh device key %s\n", sanitize(act.ID))
			} else {
				fmt.Fprintln(a.Stdout, "After an owner approves it, the device that shows this auth id joins the mesh.")
			}
			return nil
		},
	}
	add.Flags().StringVar(&label, "label", "", "a name for the device, e.g. Pixel")
	add.Flags().StringVar(&person, "for", "", "the person the device belongs to (owners only; default: you)")
	add.Flags().StringVar(&authID, "auth-id", "", "the auth id an iPhone or iPad shows on Headscale's sign-in page")
	d.AddCommand(add)

	d.AddCommand(&cobra.Command{
		Use:   "list",
		Short: "Devices on the mesh (an owner sees everyone's, you see yours) and keys waiting for you",
		Args:  cobra.NoArgs,
		RunE: func(*cobra.Command, []string) error {
			c, _, err := a.client()
			if err != nil {
				return err
			}
			var v meshDeviceList
			if err := c.Do(bg(), http.MethodGet, "/v1/mesh/devices", nil, &v); err != nil {
				return err
			}
			if a.G.JSON {
				return printJSON(a.Stdout, v)
			}
			return printMeshDevices(a.Stdout, v)
		},
	})

	var keyFile string
	key := &cobra.Command{
		Use:   "key REQUEST_ID [--key-file PATH]",
		Short: "Collect the approved one-time key once (only the person who asked can)",
		Long: "Collects the key of an approved mesh.device.add (POST /v1/mesh/devices/key). The box keeps no copy: " +
			"it is shown once. On a phone, enter the server and the key in the Tailscale app (custom coordination " +
			"server, then auth key). On a laptop, --key-file writes it to a new 0600 file for " +
			"`tailscale up --login-server URL --auth-key file:PATH`, so it never sits in shell history.",
		Args: cobra.ExactArgs(1),
		RunE: func(_ *cobra.Command, args []string) error {
			c, _, err := a.client()
			if err != nil {
				return err
			}
			var f *os.File
			if keyFile != "" { // made before the key is collected: a key shown once must have somewhere to go
				if f, err = newKeyFile(keyFile); err != nil {
					return err
				}
			}
			var k meshDeviceKey
			// sent once, never retried: the answer is the only copy of the key
			headers := map[string]string{"Idempotency-Key": freshKey()}
			if err := c.DoOnceWithHeaders(bg(), http.MethodPost, "/v1/mesh/devices/key", headers, map[string]string{"action_id": args[0]}, &k); err != nil {
				if f != nil {
					f.Close()
					os.Remove(keyFile)
				}
				return err
			}
			if f != nil {
				_, werr := f.WriteString(k.AuthKey)
				if cerr := f.Close(); werr == nil {
					werr = cerr
				}
				if werr != nil {
					return fmt.Errorf("mesh device key: could not write %s (%v); revoke the key with "+
						"`onemind mesh device revoke %s` and ask again", keyFile, werr, args[0])
				}
				k.AuthKey = ""
			}
			if a.G.JSON {
				return printJSON(a.Stdout, k)
			}
			pairs := [][2]string{{"device:", k.Label}, {"joins as:", k.User}, {"server:", k.ControlURL}}
			if keyFile != "" {
				pairs = append(pairs, [2]string{"key:", "written to " + keyFile + " (0600)"})
			} else {
				pairs = append(pairs, [2]string{"key:", k.AuthKey})
			}
			pairs = append(pairs, [2]string{"use by:", k.ExpiresAt + " (single use; shown only this once)"})
			if err := kv(a.Stdout, pairs); err != nil {
				return err
			}
			if keyFile != "" {
				fmt.Fprintf(a.Stdout, "\nOn this laptop: sudo tailscale up --login-server %s --auth-key file:%s\n", sanitize(k.ControlURL), sanitize(keyFile))
			}
			return nil
		},
	}
	key.Flags().StringVar(&keyFile, "key-file", "", "write the key to this new file (mode 0600) instead of printing it")
	d.AddCommand(key)

	d.AddCommand(&cobra.Command{
		Use:   "revoke REQUEST_ID",
		Short: "Expire an approved key that was not used yet (the person who asked, or an owner)",
		Args:  cobra.ExactArgs(1),
		RunE: func(_ *cobra.Command, args []string) error {
			c, _, err := a.client()
			if err != nil {
				return err
			}
			if err := c.DoIdempotent(bg(), http.MethodDelete, "/v1/mesh/devices/key/"+url.PathEscape(args[0]), freshKey(), nil, nil); err != nil {
				return err
			}
			fmt.Fprintf(a.Stdout, "key for request %s revoked\n", sanitize(args[0]))
			return nil
		},
	})
	d.AddCommand(&cobra.Command{
		Use:   "remove DEVICE_ID",
		Short: "Take a device off the mesh at once (an owner, or the device's own person); audited",
		Args:  cobra.ExactArgs(1),
		RunE: func(_ *cobra.Command, args []string) error {
			c, _, err := a.client()
			if err != nil {
				return err
			}
			if err := c.DoIdempotent(bg(), http.MethodDelete, "/v1/mesh/devices/"+url.PathEscape(args[0]), freshKey(), nil, nil); err != nil {
				return err
			}
			fmt.Fprintf(a.Stdout, "device %s removed from the mesh\n", sanitize(args[0]))
			return nil
		},
	})
	return d
}

func printMeshDevices(out io.Writer, v meshDeviceList) error {
	if v.Mesh != "on" {
		fmt.Fprintln(out, "The mesh is off on this box: onemind mesh settings shows how to turn it on.")
	} else if v.Control == "down" {
		fmt.Fprintln(out, "The mesh coordinator is not answering; the device list is unavailable right now.")
	}
	rows := make([][]string, 0, len(v.Devices))
	for _, d := range v.Devices {
		online := "offline"
		if d.Online {
			online = "online"
		}
		rows = append(rows, []string{d.ID, d.Label, d.PersonID, online})
	}
	if err := table(out, "ID\tDEVICE\tPERSON\tSTATE", rows); err != nil {
		return err
	}
	for _, k := range v.PendingKeys {
		fmt.Fprintf(out, "key waiting for you: %s (request %s), collect by %s with: onemind mesh device key %s\n",
			sanitize(k.Label), sanitize(k.ActionID), sanitize(k.ExpiresAt), sanitize(k.ActionID))
	}
	return nil
}

// newKeyFile creates a new 0600 file for the key; it never overwrites an existing file.
func newKeyFile(path string) (*os.File, error) {
	f, err := os.OpenFile(path, os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0o600)
	if errors.Is(err, os.ErrExist) {
		return nil, exitWith(ExitUsage, "usage", "mesh device key: "+path+" already exists; pick a new file")
	}
	return f, err
}
