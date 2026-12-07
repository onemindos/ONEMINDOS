// SPDX-License-Identifier: Apache-2.0

//go:build !unix

package datasnap

import "os"

// OneMind boxes are Linux; these let packages that share the request types build elsewhere.
func syncAll() {}

func owner(os.FileInfo) (int, int, bool) { return 0, 0, false }
