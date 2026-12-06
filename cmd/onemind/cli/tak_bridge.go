// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"encoding/base64"
	"fmt"
	"io"
	"net/http"
	"os"
	"strings"

	"github.com/spf13/cobra"
)

// takBridge is `onemind tak bridge status|connect|off|cert|enroll` and takMarkers is `onemind tak markers`
// (D-032, core/onemind_core/routers/tak.py). Switching the link on and asking a TAK Server to sign a certificate
// only file requests: an owner approves them in the dashboard or the phone app, and nothing connects before that.
// Switching off is immediate. The CLI never approves.
func takBridge(a *App) *cobra.Command {
	bridge := &cobra.Command{Use: "bridge", Short: "The link from this box to a TAK Server (owner; switching on waits for approval)"}

	bridge.AddCommand(&cobra.Command{
		Use:   "status",
		Short: "Whether the TAK link is on and connected, what it sends, its certificate and counters",
		Args:  cobra.NoArgs,
		RunE: func(*cobra.Command, []string) error {
			v, err := a.gwDo(http.MethodGet, "/v1/tak/bridge", nil)
			if err != nil {
				return err
			}
			return a.withJSONOrText(v, func(w io.Writer, _ any) error { return takBridgeText(w, obj(v)) })
		},
	})

	var host, caFile, callsign, reason string
	var port, interval int
	var share []string
	var shareBox, noVerify bool
	connect := &cobra.Command{
		Use:   "connect",
		Short: "Ask to switch the TAK link on; prints the approval id an owner approves",
		Long: "Sends the positions you list (--share CLASS.ID, --share-box) to the TAK Server over TLS, and shows its " +
			"markers on the OneMind map. --ca is the TAK Server's CA certificate (PEM, from its truststore). People " +
			"are refused. Nothing connects until an owner approves the request.",
		Args: cobra.NoArgs,
		RunE: func(cmd *cobra.Command, _ []string) error {
			if host == "" || caFile == "" {
				return usageErr(cmd, "--host and --ca are required")
			}
			ca, err := readSmallFile(caFile, 64<<10)
			if err != nil {
				return err
			}
			body := map[string]any{"host": host, "port": port, "server_ca_pem": string(ca), "share": share,
				"share_box": shareBox, "interval_s": interval, "verify_hostname": !noVerify, "idempotency_key": cliKey()}
			if callsign != "" {
				body["callsign"] = callsign
			}
			if reason != "" {
				body["reason"] = reason
			}
			return a.fileTak(http.MethodPut, "/v1/tak/bridge", body, "TAK link")
		},
	}
	connect.Flags().StringVar(&host, "host", "", "the TAK Server's host name or IP address")
	connect.Flags().IntVar(&port, "port", 8089, "its TLS streaming port")
	connect.Flags().StringVar(&caFile, "ca", "", "the TAK Server's CA certificate, a PEM file")
	connect.Flags().StringArrayVar(&share, "share", nil, "an asset to send, as CLASS.ID (repeat the flag)")
	connect.Flags().BoolVar(&shareBox, "share-box", false, "send this box's own position (needs a GNSS receiver)")
	connect.Flags().StringVar(&callsign, "callsign", "", "the box's name on TAK maps (default: the box name)")
	connect.Flags().IntVar(&interval, "interval", 10, "seconds between position updates (5-300)")
	connect.Flags().BoolVar(&noVerify, "no-verify-hostname", false, "accept a server certificate that does not name the host (the CA is still checked)")
	connect.Flags().StringVar(&reason, "reason", "", "why, shown to the owner on the approval card")

	off := &cobra.Command{
		Use:   "off",
		Short: "Switch the TAK link off now (no approval needed: it only stops sharing)",
		Args:  cobra.NoArgs,
		RunE: func(*cobra.Command, []string) error {
			v, err := a.gwDo(http.MethodDelete, "/v1/tak/bridge", nil)
			if err != nil {
				return err
			}
			return a.withJSONOrText(v, func(w io.Writer, _ any) error {
				_, err := fmt.Fprintln(w, "The TAK link is off, also after a restart.")
				return err
			})
		},
	}

	var boxCA, passStdin bool
	var p12File string
	cert := &cobra.Command{
		Use:   "cert (--box-ca | --p12 FILE)",
		Short: "Give the TAK link its client certificate, made on this box (connects nowhere)",
		Long: "--box-ca issues one from the box CA (the TAK Server's admin then adds the box CA to the server's " +
			"truststore). --p12 imports the .p12 a TAK Server admin made for this box; its password is read from stdin " +
			"with --password-stdin.",
		Args: cobra.NoArgs,
		RunE: func(cmd *cobra.Command, _ []string) error {
			if boxCA == (p12File != "") {
				return usageErr(cmd, "give exactly one of --box-ca or --p12 FILE")
			}
			body := map[string]any{"source": "box_ca"}
			if p12File != "" {
				data, err := readSmallFile(p12File, 64<<10)
				if err != nil {
					return err
				}
				body = map[string]any{"source": "p12", "p12_base64": base64.StdEncoding.EncodeToString(data)}
				if passStdin {
					pw, err := a.secretFromStdin()
					if err != nil {
						return err
					}
					body["password"] = pw
				}
			}
			v, err := a.gwDo(http.MethodPost, "/v1/tak/bridge/certificate", body)
			if err != nil {
				return err
			}
			return a.withJSONOrText(v, func(w io.Writer, _ any) error {
				c := obj(v)
				return kv(w, [][2]string{{"certificate", str(c["subject"])}, {"issuer", str(c["issuer"])},
					{"source", str(c["source"])}, {"sha256", str(c["sha256"])}, {"valid until", str(c["not_after"])}})
			})
		},
	}
	cert.Flags().BoolVar(&boxCA, "box-ca", false, "issue the certificate from the box CA")
	cert.Flags().StringVar(&p12File, "p12", "", "a .p12 file from the TAK Server's admin")
	cert.Flags().BoolVar(&passStdin, "password-stdin", false, "read the .p12 password from stdin")

	var eHost, eUser, eCA string
	var ePort int
	var eNoVerify bool
	enroll := &cobra.Command{
		Use:   "enroll",
		Short: "Ask the TAK Server to sign a certificate for this box; prints the approval id",
		Long: "Your TAK user's password is read from stdin, held in the box's memory until an owner approves (at most an " +
			"hour), sent to the TAK Server's enrollment port once, and never stored.",
		Args: cobra.NoArgs,
		RunE: func(cmd *cobra.Command, _ []string) error {
			if eHost == "" || eUser == "" || eCA == "" {
				return usageErr(cmd, "--host, --user and --ca are required; the password comes on stdin")
			}
			ca, err := readSmallFile(eCA, 64<<10)
			if err != nil {
				return err
			}
			pw, err := a.secretFromStdin()
			if err != nil {
				return err
			}
			return a.fileTak(http.MethodPost, "/v1/tak/bridge/enroll", map[string]any{
				"host": eHost, "port": ePort, "username": eUser, "password": pw, "server_ca_pem": string(ca),
				"verify_hostname": !eNoVerify, "idempotency_key": cliKey()}, "TAK certificate enrollment")
		},
	}
	enroll.Flags().StringVar(&eHost, "host", "", "the TAK Server's host name or IP address")
	enroll.Flags().IntVar(&ePort, "port", 8446, "its enrollment port")
	enroll.Flags().StringVar(&eUser, "user", "", "your TAK user name (the certificate's CN)")
	enroll.Flags().StringVar(&eCA, "ca", "", "the TAK Server's CA certificate, a PEM file")
	enroll.Flags().BoolVar(&eNoVerify, "no-verify-hostname", false, "accept a server certificate that does not name the host")

	bridge.AddCommand(connect, off, cert, enroll)
	return bridge
}

func takMarkers(a *App) *cobra.Command {
	return &cobra.Command{
		Use:   "markers",
		Short: "What TAK devices reported over the link and is not stale yet (display data only)",
		Args:  cobra.NoArgs,
		RunE: func(*cobra.Command, []string) error {
			v, err := a.gwDo(http.MethodGet, "/v1/tak/markers", nil)
			if err != nil {
				return err
			}
			return a.withJSONOrText(v, func(w io.Writer, _ any) error {
				rows := [][]string{}
				for _, m := range list(obj(v)["markers"]) {
					o := obj(m)
					rows = append(rows, []string{str(o["callsign"]), str(o["type"]), str(o["lat"]) + "," + str(o["lon"]),
						str(o["time"]), str(o["stale"])})
				}
				if len(rows) == 0 {
					_, err := fmt.Fprintln(w, "No TAK markers. They appear here while the TAK link is connected and a TAK device reports.")
					return err
				}
				return table(w, "CALLSIGN\tTYPE\tPOSITION\tREPORTED\tSTALE", rows)
			})
		},
	}
}

func takBridgeText(w io.Writer, v map[string]any) error {
	state := str(v["state"])
	if v["enabled"] != true {
		state = "off (switch on with: onemind tak bridge connect)"
	}
	server := "none"
	if v["server"] != nil {
		s := obj(v["server"])
		server = str(s["host"]) + ":" + str(s["port"])
	}
	cert := "none (onemind tak bridge cert --box-ca, --p12 FILE, or onemind tak bridge enroll)"
	if v["client_cert"] != nil {
		c := obj(v["client_cert"])
		cert = str(c["subject"]) + " (" + str(c["source"]) + ", until " + str(c["not_after"]) + ")"
	}
	shared := []string{}
	if v["share_box"] == true {
		shared = append(shared, "this box")
	}
	for _, s := range list(v["share"]) {
		shared = append(shared, str(s))
	}
	sends := "nothing"
	if len(shared) > 0 {
		sends = strings.Join(shared, ", ")
	}
	c := obj(v["counters"])
	pairs := [][2]string{{"link", state}, {"server", server}, {"sends", sends}, {"certificate", cert},
		{"markers", str(v["markers"])},
		{"counts", "sent " + str(c["sent"]) + ", received " + str(c["received"]) + ", refused " + str(c["refused"]) +
			", tasking ignored " + str(c["tasking_ignored"])}}
	if e := str(v["last_error"]); e != "" {
		pairs = append(pairs, [2]string{"last error", e})
	}
	return kv(w, pairs)
}

func readSmallFile(path string, limit int64) ([]byte, error) {
	f, err := os.Open(path)
	if err != nil {
		return nil, exitWith(ExitUsage, "usage", "cannot read "+path+": "+err.Error())
	}
	defer f.Close()
	data, err := io.ReadAll(io.LimitReader(f, limit+1))
	if err != nil {
		return nil, exitWith(ExitUsage, "usage", "cannot read "+path+": "+err.Error())
	}
	if int64(len(data)) > limit {
		return nil, exitWith(ExitUsage, "usage", path+" is too large")
	}
	return data, nil
}

// secretFromStdin reads one line (a password) from stdin; it never comes from a flag, so it stays out of the shell history.
func (a *App) secretFromStdin() (string, error) {
	if a.G.TokenStdin {
		return "", exitWith(ExitUsage, "usage", "the password and --token-stdin both read stdin: set ONEMIND_TOKEN instead")
	}
	data, err := io.ReadAll(io.LimitReader(a.Stdin, 4096))
	if err != nil {
		return "", exitWith(ExitUsage, "usage", "cannot read the password from stdin")
	}
	pw := strings.TrimRight(string(data), "\r\n")
	if pw == "" {
		return "", exitWith(ExitUsage, "usage", "no password on stdin")
	}
	return pw, nil
}

// fileTak sends one request that waits for an owner and prints the approval id.
func (a *App) fileTak(method, path string, body map[string]any, what string) error {
	act, err := a.gwDo(method, path, body)
	if err != nil {
		return err
	}
	if a.G.JSON {
		return printJSON(a.Stdout, act)
	}
	id := sanitize(str(obj(act)["id"]))
	if a.G.Quiet {
		fmt.Fprintln(a.Stdout, id)
		return nil
	}
	fmt.Fprintf(a.Stdout, "%s requested. Approval id: %s\nNothing connects until an owner approves it in the dashboard or the phone app; follow it with: onemind actions info %s\n",
		what, id, id)
	return nil
}
