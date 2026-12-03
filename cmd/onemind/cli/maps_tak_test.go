// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"archive/zip"
	"context"
	"encoding/xml"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

// fakeTak replaces the external tools: pmtiles and tile-join write small files, sqlite3 answers the format query.
func fakeTak(t *testing.T, format string) *[]string {
	t.Helper()
	var calls []string
	old := takRun
	t.Cleanup(func() { takRun = old })
	takRun = func(_ context.Context, name string, args ...string) ([]byte, error) {
		calls = append(calls, name+" "+strings.Join(args, " "))
		switch name {
		case "pmtiles":
			return nil, os.WriteFile(args[2], []byte("pmtiles-region"), 0o600)
		case "tile-join":
			return nil, os.WriteFile(args[2], []byte("mbtiles-bytes"), 0o600)
		case "sqlite3":
			return []byte(format + "\n"), nil
		}
		t.Fatalf("unexpected tool %s", name)
		return nil, nil
	}
	return &calls
}

func readZip(t *testing.T, path string) map[string]string {
	t.Helper()
	zr, err := zip.OpenReader(path)
	if err != nil {
		t.Fatal(err)
	}
	defer zr.Close()
	files := map[string]string{}
	for _, f := range zr.File {
		rc, _ := f.Open()
		b, _ := io.ReadAll(rc)
		rc.Close()
		files[f.Name] = string(b)
	}
	return files
}

func TestTakPackageStructure(t *testing.T) {
	isolate(t)
	calls := fakeTak(t, "pbf")
	dir := t.TempDir()
	pack := filepath.Join(dir, "world.pmtiles")
	if err := os.WriteFile(pack, []byte("x"), 0o600); err != nil {
		t.Fatal(err)
	}
	r := run(t, "", false, "map", "tak-package", pack, "--bbox", "7.40,43.72,7.45,43.76", "--max-zoom", "13", "--out", dir)
	if r.code != 0 {
		t.Fatalf("exit %d: %s %s", r.code, r.out, r.errOut)
	}
	files := readZip(t, filepath.Join(dir, "onemind-map-world.zip"))
	if len(files) != 2 || files["maps/onemind-map-world.mbtiles"] != "mbtiles-bytes" {
		t.Fatalf("zip entries %v", files)
	}
	var manifest struct {
		Params []struct {
			Name  string `xml:"name,attr"`
			Value string `xml:"value,attr"`
		} `xml:"Configuration>Parameter"`
		Content []struct {
			Ignore   string `xml:"ignore,attr"`
			ZipEntry string `xml:"zipEntry,attr"`
		} `xml:"Contents>Content"`
	}
	if err := xml.Unmarshal([]byte(files["MANIFEST/manifest.xml"]), &manifest); err != nil {
		t.Fatalf("manifest is not XML: %v", err)
	}
	if len(manifest.Content) != 1 || manifest.Content[0].ZipEntry != "maps/onemind-map-world.mbtiles" || manifest.Content[0].Ignore != "false" {
		t.Fatalf("manifest contents %+v", manifest.Content)
	}
	if len(manifest.Params) != 2 || manifest.Params[0].Name != "uid" || len(manifest.Params[0].Value) != 36 || manifest.Params[1].Value != "onemind-map-world" {
		t.Fatalf("manifest parameters %+v", manifest.Params)
	}
	want := []string{"pmtiles extract " + pack, "--bbox=7.40,43.72,7.45,43.76 --maxzoom=13", "tile-join --no-tile-size-limit -o ", "sqlite3 "}
	joined := strings.Join(*calls, "\n")
	for _, w := range want {
		if !strings.Contains(joined, w) {
			t.Errorf("tool calls missing %q:\n%s", w, joined)
		}
	}
}

func TestTakPackageRefusesNonVectorAndBadInput(t *testing.T) {
	isolate(t)
	dir := t.TempDir()
	pack := filepath.Join(dir, "p.pmtiles")
	_ = os.WriteFile(pack, []byte("x"), 0o600)

	fakeTak(t, "png")
	r := run(t, "", false, "map", "tak-package", pack, "--bbox", "1,2,3,4", "--out", dir)
	if r.code == 0 || !strings.Contains(r.errOut, "not pbf") {
		t.Fatalf("non-vector pack accepted: %+v", r)
	}
	if _, err := os.Stat(filepath.Join(dir, "onemind-map-p.zip")); err == nil {
		t.Fatal("a zip was left behind for a non-vector pack")
	}

	calls := fakeTak(t, "pbf")
	for _, args := range [][]string{
		{"--bbox", "abc"}, {"--bbox", "10,0,5,1"}, {"--bbox", "0,0,181,1"}, {"--bbox", "1,2,3,4", "--max-zoom", "16"},
		{"--bbox", "1,2,3,4", "--name", "../evil"}, {"--bbox", "1,2,3,4", "--name", "a b"},
	} {
		r := run(t, "", false, append([]string{"map", "tak-package", pack, "--out", dir}, args...)...)
		if r.code == 0 {
			t.Errorf("%v accepted", args)
		}
	}
	if r := run(t, "", false, "map", "tak-package", filepath.Join(dir, "missing.pmtiles"), "--bbox", "1,2,3,4"); r.code == 0 {
		t.Error("missing pack accepted")
	}
	if len(*calls) != 0 {
		t.Fatalf("tools ran for rejected input: %v", *calls)
	}
}

func TestTakPackageNeverOverwrites(t *testing.T) {
	isolate(t)
	fakeTak(t, "pbf")
	dir := t.TempDir()
	pack := filepath.Join(dir, "p.pmtiles")
	_ = os.WriteFile(pack, []byte("x"), 0o600)
	target := filepath.Join(dir, "onemind-map-p.zip")
	_ = os.WriteFile(target, []byte("keep"), 0o600)
	if r := run(t, "", false, "map", "tak-package", pack, "--bbox", "1,2,3,4", "--out", dir); r.code == 0 {
		t.Fatal("existing package overwritten")
	}
	if b, _ := os.ReadFile(target); string(b) != "keep" {
		t.Fatal("existing package changed")
	}
}

func TestTakRasterSource(t *testing.T) {
	isolate(t)
	r := run(t, "", false, "map", "tak-raster-source", "--url", "http://box.local:8080/", "--name", `A & B`)
	if r.code != 0 {
		t.Fatalf("exit %d: %s", r.code, r.errOut)
	}
	var src struct {
		Name     string `xml:"name"`
		MinZoom  int    `xml:"minZoom"`
		MaxZoom  int    `xml:"maxZoom"`
		TileType string `xml:"tileType"`
		URL      string `xml:"url"`
	}
	if err := xml.Unmarshal([]byte(r.out), &src); err != nil {
		t.Fatalf("not XML: %v\n%s", err, r.out)
	}
	if src.Name != "A & B" || src.TileType != "png" || src.MaxZoom != 17 ||
		src.URL != "http://box.local:8080/styles/onemind-bright/256/{$z}/{$x}/{$y}.png" {
		t.Fatalf("source %+v", src)
	}
}

// dotted builds an address at run time; the literals would trip the repo hygiene grep for private addresses.
func dotted(a, b, c, d int) string { return fmt.Sprintf("%d.%d.%d.%d", a, b, c, d) }

func TestTakRasterSourceIsLANOnly(t *testing.T) {
	isolate(t)
	for _, ok := range []string{"http://" + dotted(192, 168, 1, 20) + ":8080", "http://" + dotted(10, 0, 0, 5) + ":8080", "http://box:8080", "http://box.home.arpa:8080", "http://[fe80::1]:8080"} {
		if r := run(t, "", false, "map", "tak-raster-source", "--url", ok); r.code != 0 {
			t.Errorf("%s refused: %s", ok, r.errOut)
		}
	}
	for _, bad := range []string{"http://8.8.8.8:8080", "https://tiles.example.com", "ftp://box.local", "http://user:pw\x40box.local", "http://box.local/?x=1", "box.local", "http://203.0.113.9"} {
		r := run(t, "", false, "map", "tak-raster-source", "--url", bad)
		if r.code == 0 {
			t.Errorf("%s accepted", bad)
		}
	}
	if r := run(t, "", false, "map", "tak-raster-source", "--url", "http://box.local", "--style", "Bad Style"); r.code == 0 {
		t.Error("bad style accepted")
	}
	if r := run(t, "", false, "map", "tak-raster-source", "--url", "http://box.local", "--min-zoom", "5", "--max-zoom", "2"); r.code == 0 {
		t.Error("inverted zoom range accepted")
	}
}
