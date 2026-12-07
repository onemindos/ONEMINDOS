// SPDX-License-Identifier: Apache-2.0

//go:build !linux

package backup

// cowFileSystem: app data snapshots need btrfs on Linux (the box); nowhere else.
func cowFileSystem(string) (bool, string, error) {
	return false, "app data snapshots need a Linux box with a btrfs data disk", nil
}
