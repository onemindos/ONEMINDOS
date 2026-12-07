// SPDX-License-Identifier: Apache-2.0

//go:build !unix

package host

// mayCreateIn: chrony runs on Linux boxes only.
func mayCreateIn(string) bool { return false }
