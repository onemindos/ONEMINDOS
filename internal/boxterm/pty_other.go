// SPDX-License-Identifier: Apache-2.0

//go:build !linux

package boxterm

import "errors"

// Login is only implemented on Linux, where the OS image runs.
func Login(argv []string, env []string) Spawner {
	return func(uint16, uint16) (Session, error) { return nil, errors.New("the box terminal needs Linux") }
}
