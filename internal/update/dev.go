// SPDX-License-Identifier: Apache-2.0

package update

import (
	"encoding/json"
	"errors"
	"io"
	"os"
	"path/filepath"
)

const (
	devImageFlag  = "/usr/lib/onemind/dev-update"
	devHostFlag   = "/data/onemind/dev-update/enabled"
	devHostState  = "/data/onemind/firstboot/state.json"
	devConfigPath = "/data/onemind/dev-update/update.conf"
)

func devUpdateAllowed() error {
	return checkDevHost(devImageFlag, devHostFlag, devHostState, devFileOwner)
}

func readDevFile(path string, owned func(os.FileInfo) bool) []byte {
	parent, err := os.Lstat(filepath.Dir(path))
	if err != nil || !parent.IsDir() || parent.Mode().Perm()&0o022 != 0 || !owned(parent) {
		return nil
	}
	info, err := os.Lstat(path)
	if err != nil || !info.Mode().IsRegular() || info.Mode().Perm()&0o022 != 0 ||
		info.Size() > 16<<10 || !owned(info) {
		return nil
	}
	file, err := os.Open(path)
	if err != nil {
		return nil
	}
	defer file.Close()
	opened, err := file.Stat()
	if err != nil || !os.SameFile(info, opened) {
		return nil
	}
	body, err := io.ReadAll(io.LimitReader(file, 16<<10))
	if err != nil {
		return nil
	}
	return body
}

func checkDevHost(image, enabled, state string, owned func(os.FileInfo) bool) error {
	if string(readDevFile(image, owned)) != "lab-dev-v1\n" {
		return errors.New("dev updates require an explicitly built lab image")
	}
	if string(readDevFile(enabled, owned)) != "enabled\n" {
		return errors.New("dev updates are off until enabled on this lab host")
	}
	var firstboot struct {
		Role string `json:"role"`
	}
	if err := json.Unmarshal(readDevFile(state, owned), &firstboot); err != nil || firstboot.Role != "hub" {
		return errors.New("dev updates require a configured lab hub")
	}
	return nil
}
