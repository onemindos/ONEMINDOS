// SPDX-License-Identifier: Apache-2.0

package update

import (
	"archive/tar"
	"compress/gzip"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"os"
	"path"
	"path/filepath"
	"regexp"
	"sort"
	"strings"
	"time"
)

// The signed Market catalog channel (PLAN gap 6, docs/learning in the PR).
//
// Why: the Market catalog (apps/*) used to ship only inside the read-only OS image, so a new
// app reached a box with the next OS update. Here the catalog is its own small TUF repository
// (own root.json in the image, own keys): a tarball `catalog/catalog-<version>.tar.gz` whose
// length and sha256 are signed in targets.json. The box fetches it into /data, verifies it with
// the same machinery as the OS updater, unpacks it into a private directory and only then swaps
// one symlink. The gateway reads the newest verified catalog and falls back to the image's own.
//
// Every release carries index.json (Market 3.0 task 5, MARKET-3.md §4.2): for each app its state
// (listed, deprecated, incompatible, withdrawn) and, per image, what the nightly catalogue job
// observed (tag, index digest, CPU archs), its provenance class (P1, P2, P3) and the CI scan as a
// hint. Scan results that change every day travel in this signed release, never in git. The box
// refuses a release whose index is missing, names another version than the signed target, or does
// not describe exactly the apps the tarball holds.
//
// Layout under StateDir (default /data/onemind/catalog):
//
//	current              symlink -> releases/<version> (swapped atomically)
//	current.json         {"version","sha256","applied_at","built_at","states"} of the active release
//	releases/<version>/  index.json, [trusted_root.json,] apps/<id>/onemind.app.yaml ... (what the gateway reads)
//	incoming/            verified tarballs, deleted after unpacking
//	tuf/catalog/         go-tuf trusted metadata (rollback and freeze protection)
const (
	catalogTargetDir = "catalog"
	// Hard limits on what a signed bundle may unpack to. A key compromise should not also
	// let the publisher fill the disk of every box.
	catalogMaxBundle = 64 << 20
	catalogMaxFile   = 8 << 20
	catalogMaxTotal  = 256 << 20
	catalogMaxFiles  = 20000
	catalogKeep      = 2 // newest releases kept (the active one and one to fall back to)
	catalogIndex     = "index.json"
	catalogAPI       = "onemind.catalogue/v1"
	// Market 3.0 task 6: the Sigstore trust root the box checks P1 signatures with, offline.
	catalogTrustRoot = "trusted_root.json"
)

var (
	catalogNameRE    = regexp.MustCompile(`^catalog-([0-9]+(\.[0-9]+)*)\.tar\.gz$`)
	catalogVersionRE = regexp.MustCompile(`^[0-9]+(\.[0-9]+)*$`)
	catalogEntryRE   = regexp.MustCompile(`^apps/[a-z0-9][a-z0-9-]{0,58}(/[A-Za-z0-9._@+=-]+)+$`)
	// Market 3.0 task 7: the release also carries the CISA KEV list (kev.json) and mirrored publisher
	// VEX documents (vex/<name>.json); the gateway reads them, the box only unpacks them.
	catalogExtraRE  = regexp.MustCompile(`^(kev\.json|vex/[A-Za-z0-9][A-Za-z0-9._-]{0,80}\.json)$`)
	catalogDigestRE = regexp.MustCompile(`^sha256:[0-9a-f]{64}$`)
	catalogArchRE   = regexp.MustCompile(`^[a-z0-9]{1,16}$`)
	catalogStates   = map[string]bool{"listed": true, "deprecated": true, "incompatible": true, "withdrawn": true}
	catalogClasses  = map[string]bool{"P1": true, "P2": true, "P3": true}
	catalogKinds    = map[string]bool{"cosign": true, "attestation": true}
	catalogHTTPSRE  = regexp.MustCompile(`^https://[^\s*]{1,400}$`)
)

// CatalogIndex is the part of index.json the box checks before it activates a release. Other fields
// (the CI observation, provenance details) are carried for the gateway and never trusted alone.
type CatalogIndex struct {
	APIVersion string                     `json:"apiVersion"`
	Version    string                     `json:"version"`
	BuiltAt    string                     `json:"built_at"`
	Apps       map[string]CatalogIndexApp `json:"apps"`
	// "trusted_root.json" when the release carries the Sigstore trust root (required with a P1 image).
	TrustRoot string `json:"sigstore_trusted_root"`
}

// CatalogIndexApp is one app of index.json.
type CatalogIndexApp struct {
	State  string `json:"state"`
	Images []struct {
		Ref      string `json:"ref"`
		Observed struct {
			IndexDigest string   `json:"index_digest"`
			Archs       []string `json:"archs"`
		} `json:"observed"`
		Provenance struct {
			Class string `json:"class"`
			// P1 only: how it is signed (cosign, attestation) and by whom; the box verifies it again.
			Kind     string `json:"kind"`
			Identity string `json:"identity"`
			Issuer   string `json:"issuer"`
		} `json:"provenance"`
	} `json:"images"`
}

// CatalogActive is current.json.
type CatalogActive struct {
	Version   string `json:"version"`
	SHA256    string `json:"sha256"`
	AppliedAt string `json:"applied_at"`
	// From the release's index.json: when the catalogue job built it, and how many apps per state.
	BuiltAt string         `json:"built_at,omitempty"`
	States  map[string]int `json:"states,omitempty"`
}

// CatalogResult is what a sync did.
type CatalogResult struct {
	// Decision is "updated" or "up-to-date".
	Decision string `json:"decision"`
	Version  string `json:"version"`
	Apps     int    `json:"apps"`
}

// CatalogStatus reads current.json; a zero value (and no error) means no channel catalog yet,
// so the gateway uses the image's catalog only.
func CatalogStatus(c *Config) (CatalogActive, error) {
	var a CatalogActive
	b, err := os.ReadFile(filepath.Join(c.StateDir, "current.json"))
	if errors.Is(err, os.ErrNotExist) {
		return a, nil
	}
	if err != nil {
		return a, err
	}
	return a, json.Unmarshal(b, &a)
}

// SyncCatalog checks the catalog channel and, if a newer verified catalog exists, installs it.
// Nothing is activated unless the TUF metadata verified, the tarball matched its signed length
// and sha256, every entry passed the unpack rules and the version is newer than the active one.
func SyncCatalog(ctx context.Context, c *Config, hc *http.Client, now time.Time) (*CatalogResult, error) {
	if c.Channel != ChannelCatalog {
		return nil, fmt.Errorf("not a catalog config (channel %q)", c.Channel)
	}
	if err := os.MkdirAll(c.StateDir, 0o755); err != nil {
		return nil, err
	}
	idx, err := fetchIndex(c, hc, time.Time{})
	if err != nil {
		return nil, err
	}
	best, bestV := pickCatalog(idx)
	active, err := CatalogStatus(c)
	if err != nil {
		return nil, fmt.Errorf("current.json: %w", err)
	}
	if best == nil {
		return nil, errors.New("the catalog channel lists no catalog bundle")
	}
	if active.Version != "" {
		cmp, err := compareVersions(bestV, active.Version)
		if err != nil {
			return nil, err
		}
		if cmp <= 0 { // same or older: rollback to an old signed catalog is refused
			return &CatalogResult{Decision: "up-to-date", Version: active.Version}, nil
		}
	}
	if best.Length <= 0 || best.Length > catalogMaxBundle {
		return nil, fmt.Errorf("catalog %s: signed length %d is outside 1..%d bytes", bestV, best.Length, catalogMaxBundle)
	}
	incoming := filepath.Join(c.StateDir, "incoming")
	file, err := download(ctx, hc, downloadURL(c, idx, best), incoming, best, nil)
	if err != nil {
		return nil, err
	}
	defer os.Remove(file)
	releases := filepath.Join(c.StateDir, "releases")
	if err := os.MkdirAll(releases, 0o755); err != nil {
		return nil, err
	}
	stage, err := os.MkdirTemp(releases, ".unpack-")
	if err != nil {
		return nil, err
	}
	defer os.RemoveAll(stage) // no-op after the rename
	n, index, err := unpackCatalog(file, stage, bestV)
	if err != nil {
		return nil, fmt.Errorf("catalog %s refused: %w", bestV, err)
	}
	final := filepath.Join(releases, bestV)
	if err := os.RemoveAll(final); err != nil {
		return nil, err
	}
	if err := os.Rename(stage, final); err != nil {
		return nil, err
	}
	if err := swapSymlink(filepath.Join(c.StateDir, "current"), filepath.Join("releases", bestV)); err != nil {
		return nil, err
	}
	states := map[string]int{}
	for _, app := range index.Apps {
		states[app.State]++
	}
	rec, _ := json.Marshal(CatalogActive{Version: bestV, SHA256: best.Hashes["sha256"], AppliedAt: now.UTC().Format(time.RFC3339),
		BuiltAt: index.BuiltAt, States: states})
	if err := writeFileAtomic(filepath.Join(c.StateDir, "current.json"), rec); err != nil {
		return nil, err
	}
	pruneReleases(releases, bestV)
	return &CatalogResult{Decision: "updated", Version: bestV, Apps: n}, nil
}

// pickCatalog returns the newest `catalog/catalog-<version>.tar.gz` target whose signed custom
// metadata version agrees with its file name (the name alone is not trusted).
func pickCatalog(idx *Index) (*Target, string) {
	var best *Target
	var bestV string
	for i := range idx.Targets {
		t := &idx.Targets[i]
		if path.Dir(t.Path) != catalogTargetDir {
			continue
		}
		m := catalogNameRE.FindStringSubmatch(path.Base(t.Path))
		if m == nil || t.Meta.Version != m[1] || t.Hashes["sha256"] == "" {
			continue
		}
		if best != nil {
			if cmp, err := compareVersions(m[1], bestV); err != nil || cmp <= 0 {
				continue
			}
		}
		best, bestV = t, m[1]
	}
	return best, bestV
}

// unpackCatalog extracts the verified tarball into dir and returns how many apps it holds and its
// checked index.json. Only index.json and regular files under apps/<id>/ are allowed: no links,
// devices, absolute or .. paths, no oversize files, no duplicates. The tarball is already signed;
// these rules bound the damage of a signing mistake and keep the unpacker simple to audit.
func unpackCatalog(file, dir, version string) (int, *CatalogIndex, error) {
	apps, err := unpackCatalogFiles(file, dir)
	if err != nil {
		return 0, nil, err
	}
	b, err := os.ReadFile(filepath.Join(dir, catalogIndex))
	if err != nil {
		return 0, nil, errors.New("no index.json inside")
	}
	idx, err := checkCatalogIndex(b, version, apps)
	if err == nil {
		err = checkTrustRoot(dir, idx)
	}
	return len(apps), idx, err
}

// checkTrustRoot (Market 3.0 task 6): a release that lists a P1 image carries the Sigstore trust root
// the box verifies that signature with, offline, and index.json names it. A root that is not a Sigstore
// trusted_root.json is refused, so the box never verifies against a file of another kind.
func checkTrustRoot(dir string, idx *CatalogIndex) error {
	p1 := false
	for _, app := range idx.Apps {
		for _, img := range app.Images {
			p1 = p1 || img.Provenance.Class == "P1"
		}
	}
	b, err := os.ReadFile(filepath.Join(dir, catalogTrustRoot))
	held := err == nil
	switch {
	case idx.TrustRoot != "" && idx.TrustRoot != catalogTrustRoot, (idx.TrustRoot != "") != held:
		return fmt.Errorf("index.json sigstore_trusted_root %q does not match the release (holds %s: %v)", idx.TrustRoot, catalogTrustRoot, held)
	case !held && p1:
		return errors.New("a P1 image needs trusted_root.json in the release")
	case !held:
		return nil
	}
	var root struct {
		MediaType string `json:"mediaType"`
	}
	if json.Unmarshal(b, &root) != nil || !strings.HasPrefix(root.MediaType, "application/vnd.dev.sigstore.trustedroot+json") {
		return errors.New("trusted_root.json is not a Sigstore trusted root")
	}
	return nil
}

// checkCatalogIndex refuses an index that is not this release's, or that does not describe exactly
// the apps the tarball holds, each with a known state, sha256 digests and a known provenance class.
func checkCatalogIndex(b []byte, version string, apps map[string]bool) (*CatalogIndex, error) {
	var idx CatalogIndex
	if err := json.Unmarshal(b, &idx); err != nil {
		return nil, fmt.Errorf("index.json: %w", err)
	}
	if idx.APIVersion != catalogAPI {
		return nil, fmt.Errorf("index.json: apiVersion %q is not %s", idx.APIVersion, catalogAPI)
	}
	if idx.Version != version { // the signed target's version is the truth; the index must agree
		return nil, fmt.Errorf("index.json names version %q, the signed target is %s", idx.Version, version)
	}
	if _, err := time.Parse(time.RFC3339, idx.BuiltAt); err != nil {
		return nil, fmt.Errorf("index.json: built_at: %w", err)
	}
	if len(idx.Apps) != len(apps) {
		return nil, fmt.Errorf("index.json lists %d apps, the tarball holds %d", len(idx.Apps), len(apps))
	}
	for id, app := range idx.Apps {
		if !apps[id] {
			return nil, fmt.Errorf("index.json lists %q, which the tarball does not hold", id)
		}
		if !catalogStates[app.State] {
			return nil, fmt.Errorf("%s: state %q is not listed, deprecated, incompatible or withdrawn", id, app.State)
		}
		for _, img := range app.Images {
			o := img.Observed
			if img.Ref == "" || strings.ContainsAny(img.Ref, " @\t\n") || !catalogDigestRE.MatchString(o.IndexDigest) {
				return nil, fmt.Errorf("%s: image %q needs a reference and a sha256 index digest", id, img.Ref)
			}
			for _, a := range o.Archs {
				if !catalogArchRE.MatchString(a) {
					return nil, fmt.Errorf("%s: arch %q is not allowed", id, a)
				}
			}
			if !catalogClasses[img.Provenance.Class] {
				return nil, fmt.Errorf("%s: provenance class %q is not P1, P2 or P3", id, img.Provenance.Class)
			}
			if p := img.Provenance; p.Class == "P1" && (!catalogKinds[p.Kind] || !catalogHTTPSRE.MatchString(p.Identity) || !catalogHTTPSRE.MatchString(p.Issuer)) {
				return nil, fmt.Errorf("%s: a P1 image needs kind cosign or attestation and an https identity and issuer", id)
			}
		}
	}
	return &idx, nil
}

// unpackCatalogFiles does the extraction and returns the ids of the apps that carry a manifest.
func unpackCatalogFiles(file, dir string) (map[string]bool, error) {
	f, err := os.Open(file)
	if err != nil {
		return nil, err
	}
	defer f.Close()
	gz, err := gzip.NewReader(f)
	if err != nil {
		return nil, err
	}
	tr := tar.NewReader(gz)
	seen := map[string]bool{}
	apps := map[string]bool{}
	var total int64
	for {
		h, err := tr.Next()
		if err == io.EOF {
			break
		}
		if err != nil {
			return nil, err
		}
		name := strings.TrimSuffix(h.Name, "/")
		if h.Typeflag == tar.TypeDir {
			if name != "apps" && name != "vex" && !strings.HasPrefix(name, "apps/") || path.Clean(name) != name {
				return nil, fmt.Errorf("directory %q is outside apps/", h.Name)
			}
			continue
		}
		if h.Typeflag != tar.TypeReg {
			return nil, fmt.Errorf("%q is not a regular file", h.Name)
		}
		if h.Name != catalogIndex && h.Name != catalogTrustRoot && !catalogEntryRE.MatchString(h.Name) && !catalogExtraRE.MatchString(h.Name) || path.Clean(h.Name) != h.Name {
			return nil, fmt.Errorf("file name %q is not allowed", h.Name)
		}
		if seen[h.Name] {
			return nil, fmt.Errorf("duplicate entry %q", h.Name)
		}
		if seen[h.Name] = true; len(seen) > catalogMaxFiles {
			return nil, errors.New("too many files")
		}
		if h.Size < 0 || h.Size > catalogMaxFile {
			return nil, fmt.Errorf("%q is too large", h.Name)
		}
		if total += h.Size; total > catalogMaxTotal {
			return nil, errors.New("unpacked size is too large")
		}
		dst := filepath.Join(dir, filepath.FromSlash(h.Name))
		if err := os.MkdirAll(filepath.Dir(dst), 0o755); err != nil {
			return nil, err
		}
		out, err := os.OpenFile(dst, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0o644)
		if err != nil {
			return nil, err
		}
		n, err := io.Copy(out, io.LimitReader(tr, h.Size+1))
		if cerr := out.Close(); err == nil {
			err = cerr
		}
		if err != nil {
			return nil, err
		}
		if n != h.Size {
			return nil, fmt.Errorf("%q is larger than its header says", h.Name)
		}
		if parts := strings.Split(h.Name, "/"); len(parts) == 3 && parts[2] == "onemind.app.yaml" {
			apps[parts[1]] = true
		}
	}
	if len(apps) == 0 {
		return nil, errors.New("no app (apps/<id>/onemind.app.yaml) inside")
	}
	for _, id := range sortedKeys(seen) { // every app folder must carry its manifest
		if id == catalogIndex || id == catalogTrustRoot || catalogExtraRE.MatchString(id) {
			continue
		}
		if id2 := strings.Split(id, "/")[1]; !apps[id2] {
			return nil, fmt.Errorf("apps/%s has no onemind.app.yaml", id2)
		}
	}
	return apps, nil
}

func sortedKeys(m map[string]bool) []string {
	out := make([]string, 0, len(m))
	for k := range m {
		out = append(out, k)
	}
	sort.Strings(out)
	return out
}

// swapSymlink points link at target atomically (rename over the old link).
func swapSymlink(link, target string) error {
	tmp := link + ".new"
	_ = os.Remove(tmp)
	if err := os.Symlink(target, tmp); err != nil {
		return err
	}
	return os.Rename(tmp, link)
}

func writeFileAtomic(p string, b []byte) error {
	tmp := p + ".new"
	if err := os.WriteFile(tmp, b, 0o644); err != nil {
		return err
	}
	return os.Rename(tmp, p)
}

// pruneReleases keeps the active release and the newest others, up to catalogKeep in all.
func pruneReleases(dir, active string) {
	ents, err := os.ReadDir(dir)
	if err != nil {
		return
	}
	var olds []string
	for _, e := range ents {
		if e.IsDir() && e.Name() != active && catalogVersionRE.MatchString(e.Name()) {
			olds = append(olds, e.Name())
		}
	}
	sort.Slice(olds, func(i, j int) bool { c, _ := compareVersions(olds[i], olds[j]); return c > 0 })
	for i, name := range olds {
		if i >= catalogKeep-1 {
			_ = os.RemoveAll(filepath.Join(dir, name))
		}
	}
}
