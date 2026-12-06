// SPDX-License-Identifier: Apache-2.0

//go:build linux

package backup

import (
	"fmt"

	"golang.org/x/sys/unix"
)

// btrfsMagic is BTRFS_SUPER_MAGIC (linux/magic.h).
const btrfsMagic = 0x9123683E

// cowFileSystem: only btrfs, the OneMind data disk, clones a folder without copying its data.
func cowFileSystem(path string) (bool, string, error) {
	var s unix.Statfs_t
	if err := unix.Statfs(path, &s); err != nil {
		return false, "", err
	}
	if uint32(s.Type) == btrfsMagic {
		return true, "", nil
	}
	return false, fmt.Sprintf("the data disk is not btrfs (file system type 0x%x), so it cannot keep instant copy-on-write snapshots", uint32(s.Type)), nil
}
