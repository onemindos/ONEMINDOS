// SPDX-License-Identifier: Apache-2.0

//go:build !onemind_meshd

package main

import (
	"fmt"
	"os"
)

// A plain `go build` in this repo has no Tailscale source, so it has no node. It still parses the command
// line (so the refusals are the same) and then refuses to run; --selftest fails. The real binary comes
// from cmd/onemind-meshd/build-meshd.sh.
func main() {
	c, err := ParseArgs(os.Args[1:], os.Stderr)
	if err != nil {
		fmt.Fprintln(os.Stderr, "onemind-meshd:", err)
		os.Exit(2)
	}
	if c.SelfTest {
		os.Exit(SelfTest(os.Stdout, BuildFacts{}))
	}
	fmt.Fprintln(os.Stderr, "onemind-meshd: this binary was built without the pinned Tailscale source; build it with cmd/onemind-meshd/build-meshd.sh")
	os.Exit(2)
}
