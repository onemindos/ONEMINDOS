// SPDX-License-Identifier: Apache-2.0

package flatpak

import (
	"bytes"
	"context"
	"encoding/base64"
	"image"
	"image/png"
	"os"
	"path/filepath"
	"testing"
)

func TestSearchReturnsOnlyValidatedLocalAppStreamIcons(t *testing.T) {
	manager, command := box(t)
	command.remote = true
	manager.InstallDir = t.TempDir()
	arch := filepath.Join(manager.InstallDir, "appstream", Remote, appstreamArch())
	icons := filepath.Join(arch, "fixture-checkout", "icons", "64x64")
	if err := os.MkdirAll(icons, 0o755); err != nil {
		t.Fatal(err)
	}
	if err := os.Symlink("fixture-checkout", filepath.Join(arch, "active")); err != nil {
		t.Fatal(err)
	}
	var imageBytes bytes.Buffer
	if err := png.Encode(&imageBytes, image.NewRGBA(image.Rect(0, 0, 64, 64))); err != nil {
		t.Fatal(err)
	}
	valid := imageBytes.Bytes()
	obsidian := filepath.Join(icons, "md.obsidian.Obsidian.png")
	if err := os.WriteFile(obsidian, valid, 0o644); err != nil {
		t.Fatal(err)
	}
	outside := filepath.Join(t.TempDir(), "outside.png")
	if err := os.WriteFile(outside, valid, 0o644); err != nil {
		t.Fatal(err)
	}
	if err := os.Symlink(outside, filepath.Join(icons, "org.example.Notes.png")); err != nil {
		t.Fatal(err)
	}
	ctx := context.Background()
	apps, err := manager.Search(ctx, "obsidian")
	if err != nil || len(apps) != 2 || apps[0].IconPNG != base64.StdEncoding.EncodeToString(valid) || apps[1].IconPNG != "" {
		t.Fatalf("expected only the cached file icon: %+v, %v", apps, err)
	}
	if err := manager.Install(ctx, "md.obsidian.Obsidian"); err != nil {
		t.Fatal(err)
	}
	for _, args := range command.calls {
		if contains(args, "--appstream") {
			t.Fatalf("an existing AppStream cache must not refresh automatically: %v", command.calls)
		}
	}

	var tooWide bytes.Buffer
	if err := png.Encode(&tooWide, image.NewRGBA(image.Rect(0, 0, 65, 64))); err != nil {
		t.Fatal(err)
	}
	for name, contents := range map[string][]byte{
		"oversized bytes":      make([]byte, maxIconBytes+1),
		"oversized dimensions": tooWide.Bytes(),
		"SVG":                  []byte(`<svg xmlns="http://www.w3.org/2000/svg"/>`),
		"truncated PNG":        valid[:len(valid)-10],
	} {
		t.Run(name, func(t *testing.T) {
			if err := os.WriteFile(obsidian, contents, 0o644); err != nil {
				t.Fatal(err)
			}
			apps, err := manager.Search(ctx, "obsidian")
			if err != nil || len(apps) != 2 || apps[0].IconPNG != "" {
				t.Fatalf("expected an app with no icon: %+v, %v", apps, err)
			}
		})
	}
}
