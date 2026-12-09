// SPDX-License-Identifier: Apache-2.0

//go:build unix

package host

import "syscall"

// mayCreateIn reports whether this process may make a file in dir, asked with access(2): the kernel answers with
// the process's own uid, capabilities and mounts, and AppArmor does not mediate the question, so asking leaves no
// denial in the kernel log (alpha live review E3).
func mayCreateIn(dir string) bool {
	const wOK, xOK = 0x2, 0x1
	return syscall.Access(dir, wOK|xOK) == nil
}
