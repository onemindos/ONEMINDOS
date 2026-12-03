// SPDX-License-Identifier: Apache-2.0

package flatpak

import (
	"bytes"
	"context"
	"encoding/base64"
	"errors"
	"image/png"
	"io"
	"os"
	"path/filepath"
	"runtime"
)

const maxIconBytes = 24 * 1024

func appstreamArch() string {
	switch runtime.GOARCH {
	case "amd64":
		return "x86_64"
	case "arm64":
		return "aarch64"
	default:
		return ""
	}
}

// The approved install seeds missing metadata once. An offline or failed seed does not change the install
// result, and later searches never refresh the catalogue.
func (m *Manager) seedAppStream(ctx context.Context) {
	arch := appstreamArch()
	if m.InstallDir == "" || arch == "" {
		return
	}
	if _, err := os.Lstat(filepath.Join(m.InstallDir, "appstream", Remote, arch, "active")); !errors.Is(err, os.ErrNotExist) {
		return
	}
	ctx, cancel := context.WithTimeout(ctx, updateAskTimeout)
	defer cancel()
	_, _ = m.fp(ctx, "update", "--appstream", "--noninteractive", Remote)
}

// Flatpak exports `<component ID>.png` into the 64x64 directory of its AppStream checkout. `active`
// is the Flatpak-managed symlink to the current verified checkout. OpenRoot keeps it inside the cache.
// https://github.com/flatpak/flatpak/blob/1.16.6/common/flatpak-repo-utils.c
func (m *Manager) addCachedIcons(apps []App) {
	arch := appstreamArch()
	if len(apps) == 0 || m.InstallDir == "" || arch == "" {
		return
	}
	installation, err := os.OpenRoot(m.InstallDir)
	if err != nil {
		return
	}
	defer installation.Close()
	cache, err := installation.OpenRoot(filepath.Join("appstream", Remote, arch))
	if err != nil {
		return
	}
	defer cache.Close()
	checkout, err := cache.OpenRoot("active")
	if err != nil {
		return
	}
	defer checkout.Close()
	for i := range apps {
		apps[i].IconPNG = cachedIcon(checkout, apps[i].ID)
	}
}

func cachedIcon(checkout *os.Root, id string) string {
	name := filepath.Join("icons", "64x64", id+".png")
	st, err := checkout.Stat(name)
	if err != nil || !st.Mode().IsRegular() || st.Size() > maxIconBytes {
		return ""
	}
	file, err := checkout.Open(name)
	if err != nil {
		return ""
	}
	defer file.Close()
	raw, err := io.ReadAll(io.LimitReader(file, maxIconBytes+1))
	if err != nil || len(raw) > maxIconBytes {
		return ""
	}
	cfg, err := png.DecodeConfig(bytes.NewReader(raw))
	if err != nil || cfg.Width > 64 || cfg.Height > 64 {
		return ""
	}
	if _, err := png.Decode(bytes.NewReader(raw)); err != nil {
		return ""
	}
	return base64.StdEncoding.EncodeToString(raw)
}
