// SPDX-License-Identifier: Apache-2.0

package main

import (
	"flag"
	"fmt"
	"net"
	"os"
	"regexp"

	"github.com/onemindos/onemindos/internal/boxterm"
)

// userName is a plain Debian login name; `login -f` is never handed anything else.
var userName = regexp.MustCompile(`^[a-z_][a-z0-9_-]{0,31}$`)

// runTerminal is `onemindd terminal [--user admin]`: one dashboard Terminal session on the connection
// systemd passes as standard input (onemind-terminal@.service, Accept=yes). See internal/boxterm.
func runTerminal(args []string) int {
	fs := flag.NewFlagSet("onemindd terminal", flag.ContinueOnError)
	who := fs.String("user", "admin", "the account the shell logs in as (the box's admin, as for SSH)")
	login := fs.String("login", "/bin/login", "the system login program")
	if err := fs.Parse(args); err != nil || fs.NArg() > 0 || !userName.MatchString(*who) {
		fmt.Fprintln(os.Stderr, "usage: onemindd terminal [--user NAME] [--login /bin/login]   (stdin is the socket connection)")
		return 2
	}
	conn, err := net.FileConn(os.Stdin)
	if err != nil {
		fmt.Fprintln(os.Stderr, "onemindd terminal: standard input is not a socket connection:", err)
		return 2
	}
	// `--` ends login's options, so the name can never be read as one.
	spawn := boxterm.Login([]string{*login, "-f", "--", *who}, []string{"TERM=xterm-256color", "LANG=C.UTF-8"})
	if err := boxterm.Serve(conn, spawn); err != nil {
		fmt.Fprintln(os.Stderr, "onemindd terminal: session ended:", err)
		return 1
	}
	return 0
}
