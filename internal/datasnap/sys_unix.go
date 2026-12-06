// SPDX-License-Identifier: Apache-2.0

//go:build unix

package datasnap

import (
	"os"
	"syscall"
)

func syncAll() { syscall.Sync() }

// owner returns the uid and gid of fi (ok false when unknown).
func owner(fi os.FileInfo) (int, int, bool) {
	st, ok := fi.Sys().(*syscall.Stat_t)
	if !ok {
		return 0, 0, false
	}
	return int(st.Uid), int(st.Gid), true
}
