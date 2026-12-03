// SPDX-License-Identifier: Apache-2.0

package cli

// onemind map tak-package and tak-raster-source (TAK-MAPS-1, I5). Both work on local files and change nothing on the
// box: tak-package cuts a region out of an OpenMapTiles PMTiles pack with pmtiles and tile-join and zips it as a TAK
// data package that ATAK imports (the same MANIFEST/manifest.xml layout as the TAK demo kit); tak-raster-source writes
// the customMapSource XML that raster clients (iTAK, WinTAK, older ATAK) use to read the LAN-only tile kit.
// ATAK draws OMT vector MBTiles with its built-in styles (metadata format = pbf); raster clients need the kit.

import (
	"archive/zip"
	"bytes"
	"context"
	"encoding/xml"
	"errors"
	"fmt"
	"io"
	"net/netip"
	"net/url"
	"os"
	"os/exec"
	"path/filepath"
	"regexp"
	"strconv"
	"strings"

	"github.com/spf13/cobra"
)

var (
	takPackageName = regexp.MustCompile(`^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$`)
	takStyleName   = regexp.MustCompile(`^[a-z0-9][a-z0-9-]{0,63}$`)
	takBBox        = regexp.MustCompile(`^-?[0-9]+(\.[0-9]+)?(,-?[0-9]+(\.[0-9]+)?){3}$`)
)

// takRun runs one external tool and returns its stdout. Tests replace it; it never goes through a shell.
var takRun = func(ctx context.Context, name string, args ...string) ([]byte, error) {
	cmd := exec.CommandContext(ctx, name, args...)
	var stderr bytes.Buffer
	cmd.Stderr = &stderr
	out, err := cmd.Output()
	if err != nil {
		return nil, fmt.Errorf("%s failed: %w: %s", name, err, strings.TrimSpace(stderr.String()))
	}
	return out, nil
}

func validBBox(s string) error {
	if !takBBox.MatchString(s) {
		return errors.New("--bbox must be WEST,SOUTH,EAST,NORTH in decimal degrees")
	}
	var v [4]float64
	for i, part := range strings.Split(s, ",") {
		v[i], _ = strconv.ParseFloat(part, 64)
	}
	if v[0] < -180 || v[2] > 180 || v[1] < -90 || v[3] > 90 || v[0] >= v[2] || v[1] >= v[3] {
		return errors.New("--bbox is out of range or empty (WEST < EAST, SOUTH < NORTH, within -180..180 and -90..90)")
	}
	return nil
}

func takManifest(name, uid, entry string) []byte {
	var esc = func(s string) string { var b bytes.Buffer; _ = xml.EscapeText(&b, []byte(s)); return b.String() }
	return []byte(`<MissionPackageManifest version="2">
<Configuration>
<Parameter name="uid" value="` + esc(uid) + `"/>
<Parameter name="name" value="` + esc(name) + `"/>
</Configuration>
<Contents>
<Content ignore="false" zipEntry="` + esc(entry) + `"/>
</Contents>
</MissionPackageManifest>
`)
}

// writeTakPackage zips MANIFEST/manifest.xml and maps/<name>.mbtiles. The target must not exist yet.
func writeTakPackage(target, name, uid, mbtiles string) error {
	entry := "maps/" + name + ".mbtiles"
	f, err := os.OpenFile(target, os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0o644)
	if err != nil {
		return err
	}
	zw := zip.NewWriter(f)
	put := func(path string, r io.Reader) error {
		w, err := zw.Create(path)
		if err != nil {
			return err
		}
		_, err = io.Copy(w, r)
		return err
	}
	src, err := os.Open(mbtiles)
	if err == nil {
		defer src.Close()
		if err = put("MANIFEST/manifest.xml", bytes.NewReader(takManifest(name, uid, entry))); err == nil {
			err = put(entry, src)
		}
	}
	if cerr := zw.Close(); err == nil {
		err = cerr
	}
	if cerr := f.Close(); err == nil {
		err = cerr
	}
	if err != nil {
		_ = os.Remove(target)
	}
	return err
}

func newUID() string {
	b := make([]byte, 16)
	f, err := os.Open("/dev/urandom")
	if err == nil {
		defer f.Close()
		_, _ = io.ReadFull(f, b)
	}
	b[6], b[8] = (b[6]&0x0f)|0x40, (b[8]&0x3f)|0x80
	return fmt.Sprintf("%x-%x-%x-%x-%x", b[0:4], b[4:6], b[6:8], b[8:10], b[10:])
}

func takPackageCommand(a *App) *cobra.Command {
	var bbox, name, outDir string
	var maxZoom int
	c := &cobra.Command{
		Use:   "tak-package PACK.pmtiles",
		Short: "Cut a region of an OpenMapTiles pack into a TAK data package (local files, changes nothing on the box)",
		Long: "Cuts the region with pmtiles, converts it to OMT MBTiles with tile-join and zips it as a TAK data package " +
			"(MANIFEST/manifest.xml plus maps/<name>.mbtiles). ATAK draws it with its built-in OMT styles. Needs the pmtiles, " +
			"tile-join (Debian tippecanoe) and sqlite3 programs; run it on the build worker for big regions.",
		Args: cobra.ExactArgs(1),
		RunE: func(cmd *cobra.Command, args []string) error {
			if err := validBBox(bbox); err != nil {
				return err
			}
			if maxZoom < 0 || maxZoom > 15 {
				return errors.New("--max-zoom must be between 0 and 15")
			}
			pack := args[0]
			if info, err := os.Stat(pack); err != nil || info.IsDir() {
				return fmt.Errorf("pack file not found: %s", pack)
			}
			if name == "" {
				name = "onemind-map-" + strings.TrimSuffix(filepath.Base(pack), filepath.Ext(pack))
			}
			if !takPackageName.MatchString(name) {
				return errors.New("--name may use letters, digits, dot, dash and underscore only (64 characters at most)")
			}
			target := filepath.Join(outDir, name+".zip")
			if _, err := os.Lstat(target); err == nil {
				return fmt.Errorf("%s already exists; remove it or pick another --name", target)
			}
			work, err := os.MkdirTemp("", "onemind-tak-")
			if err != nil {
				return err
			}
			defer os.RemoveAll(work)
			region, mbtiles := filepath.Join(work, "region.pmtiles"), filepath.Join(work, "region-omt.mbtiles")
			ctx := cmd.Context()
			if ctx == nil {
				ctx = context.Background()
			}
			if _, err := takRun(ctx, "pmtiles", "extract", pack, region, "--bbox="+bbox, "--maxzoom="+strconv.Itoa(maxZoom)); err != nil {
				return err
			}
			if _, err := takRun(ctx, "tile-join", "--no-tile-size-limit", "-o", mbtiles, region); err != nil {
				return err
			}
			// ATAK recognises vector MBTiles by metadata format = pbf; anything else would import as nothing useful.
			format, err := takRun(ctx, "sqlite3", mbtiles, "select value from metadata where name='format'")
			if err != nil {
				return err
			}
			if got := strings.TrimSpace(string(format)); got != "pbf" {
				return fmt.Errorf("the region MBTiles has format %q, not pbf; this pack is not a vector pack", got)
			}
			if err := os.MkdirAll(outDir, 0o755); err != nil {
				return err
			}
			if err := writeTakPackage(target, name, newUID(), mbtiles); err != nil {
				return err
			}
			return a.withJSONOrText(map[string]any{"package": target, "name": name, "bbox": bbox, "max_zoom": maxZoom}, func(w io.Writer, _ any) error {
				_, err := fmt.Fprintf(w, "wrote %s\nSend it to ATAK as a data package (Import Manager). iTAK and older clients need the raster kit: onemind map tak-raster-source.\n", target)
				return err
			})
		},
	}
	c.Flags().StringVar(&bbox, "bbox", "", "region as WEST,SOUTH,EAST,NORTH (required)")
	c.Flags().IntVar(&maxZoom, "max-zoom", 14, "highest zoom to keep (0 to 15)")
	c.Flags().StringVar(&name, "name", "", "package name (default onemind-map-<pack>)")
	c.Flags().StringVar(&outDir, "out", ".", "folder for the .zip")
	_ = c.MarkFlagRequired("bbox")
	return c
}

// lanHost reports whether a host is a private or link-local address or a local name, so a raster source can only
// point at the LAN kit and never at a public server.
func lanHost(host string) bool {
	if ip, err := netip.ParseAddr(host); err == nil {
		return ip.IsPrivate() || ip.IsLoopback() || ip.IsLinkLocalUnicast()
	}
	h := strings.ToLower(strings.TrimSuffix(host, "."))
	if h == "" {
		return false
	}
	if !strings.Contains(h, ".") {
		return true
	}
	for _, suffix := range []string{".local", ".lan", ".home.arpa", ".internal"} {
		if strings.HasSuffix(h, suffix) {
			return true
		}
	}
	return false
}

func takRasterXML(name, base, style string, minZoom, maxZoom int) []byte {
	var esc = func(s string) string { var b bytes.Buffer; _ = xml.EscapeText(&b, []byte(s)); return b.String() }
	return []byte(`<customMapSource>
  <name>` + esc(name) + `</name>
  <minZoom>` + strconv.Itoa(minZoom) + `</minZoom><maxZoom>` + strconv.Itoa(maxZoom) + `</maxZoom>
  <tileType>png</tileType><tileUpdate>false</tileUpdate>
  <url>` + esc(strings.TrimRight(base, "/")+"/styles/"+style+"/256/") + `{$z}/{$x}/{$y}.png</url>
  <backgroundColor>#000000</backgroundColor>
</customMapSource>
`)
}

func takRasterCommand(a *App) *cobra.Command {
	var base, style, name, out string
	var minZoom, maxZoom int
	c := &cobra.Command{
		Use:   "tak-raster-source",
		Short: "Write the customMapSource XML that raster TAK clients use to read the LAN-only tile kit",
		Args:  cobra.NoArgs,
		RunE: func(*cobra.Command, []string) error {
			u, err := url.Parse(base)
			if err != nil || (u.Scheme != "http" && u.Scheme != "https") || u.Hostname() == "" || u.User != nil || u.RawQuery != "" || u.Fragment != "" {
				return errors.New("--url must be an http(s) address of the tile kit without credentials, for example http://box.local:8080")
			}
			if !lanHost(u.Hostname()) {
				return fmt.Errorf("%s is not a LAN address: the raster kit is LAN-only and is never put on the internet", u.Hostname())
			}
			if !takStyleName.MatchString(style) {
				return errors.New("--style must be a lowercase style id such as onemind-bright")
			}
			if minZoom < 0 || maxZoom > 22 || minZoom > maxZoom {
				return errors.New("zoom range must satisfy 0 <= --min-zoom <= --max-zoom <= 22")
			}
			data := takRasterXML(name, u.String(), style, minZoom, maxZoom)
			if out == "" {
				_, err := a.Stdout.Write(data)
				return err
			}
			if err := os.WriteFile(out, data, 0o644); err != nil {
				return err
			}
			_, err = fmt.Fprintf(a.Stdout, "wrote %s\n", out)
			return err
		},
	}
	c.Flags().StringVar(&base, "url", "", "address of the tile kit on your network (required)")
	c.Flags().StringVar(&style, "style", "onemind-bright", "style id served by the kit")
	c.Flags().StringVar(&name, "name", "OneMind Streets", "name shown in the TAK client")
	c.Flags().StringVar(&out, "out", "", "write to this file instead of the screen")
	c.Flags().IntVar(&minZoom, "min-zoom", 0, "lowest zoom")
	c.Flags().IntVar(&maxZoom, "max-zoom", 17, "highest zoom")
	_ = c.MarkFlagRequired("url")
	return c
}
