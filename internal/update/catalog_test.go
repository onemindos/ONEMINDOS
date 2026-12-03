// SPDX-License-Identifier: Apache-2.0

package update

import (
	"archive/tar"
	"bytes"
	"compress/gzip"
	"context"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"github.com/onemindos/onemindos/internal/update/tuftest"
)

type tarEntry struct {
	name, body string
	typ        byte
	link       string
}

func catalogTar(t *testing.T, es ...tarEntry) []byte {
	t.Helper()
	var buf bytes.Buffer
	gz := gzip.NewWriter(&buf)
	tw := tar.NewWriter(gz)
	for _, e := range es {
		typ := e.typ
		if typ == 0 {
			typ = tar.TypeReg
		}
		h := &tar.Header{Name: e.name, Typeflag: typ, Mode: 0o644, Size: int64(len(e.body)), Linkname: e.link}
		if typ != tar.TypeReg {
			h.Size = 0
		}
		if err := tw.WriteHeader(h); err != nil {
			t.Fatal(err)
		}
		if typ == tar.TypeReg {
			tw.Write([]byte(e.body))
		}
	}
	tw.Close()
	gz.Close()
	return buf.Bytes()
}

const testDigest = "sha256:1875ddcf815c8a3c981d6d78c67a93452d0abba79b1ab9520b1f5f5238902bd7"

// indexJSON is a release's index.json: each app listed with one observed image, unless edit changes it.
func indexJSON(t *testing.T, version string, apps []string, edit func(map[string]any)) string {
	t.Helper()
	entries := map[string]any{}
	for _, a := range apps {
		entries[a] = map[string]any{"state": "listed", "images": []any{map[string]any{
			"ref":            "docker.io/example/" + a,
			"observed":       map[string]any{"tag": "1.0", "index_digest": testDigest, "archs": []string{"amd64", "arm64"}},
			"provenance":     map[string]any{"class": "P3", "cosign": "unsigned"},
			"ci_observation": map[string]any{"result": "pass", "critical_fixable": 0},
		}}}
	}
	doc := map[string]any{"apiVersion": "onemind.catalogue/v1", "version": version, "built_at": "2026-12-02T06:00:00Z", "apps": entries}
	if edit != nil {
		edit(doc)
	}
	b, err := json.Marshal(doc)
	if err != nil {
		t.Fatal(err)
	}
	return string(b)
}

func goodTar(t *testing.T, version string, apps ...string) []byte {
	es := []tarEntry{{name: "index.json", body: indexJSON(t, version, apps, nil)}}
	for _, a := range apps {
		es = append(es, tarEntry{name: "apps/" + a + "/onemind.app.yaml", body: "id: " + a + "\n"},
			tarEntry{name: "apps/" + a + "/scan.json", body: "{}"})
	}
	return catalogTar(t, es...)
}

type catFixture struct {
	t      *testing.T
	dir    string
	served string
	repo   *tuftest.Repo
	cfg    *Config
	hc     *http.Client
}

func newCatFixture(t *testing.T) *catFixture {
	t.Helper()
	f := &catFixture{t: t, dir: t.TempDir()}
	f.served = filepath.Join(f.dir, "repo")
	var err error
	if f.repo, err = tuftest.New(time.Now()); err != nil {
		t.Fatal(err)
	}
	srv := httptest.NewServer(http.FileServer(http.Dir(f.served)))
	t.Cleanup(srv.Close)
	f.hc = srv.Client()
	f.setRoot(f.repo)
	text := "url = " + srv.URL + "\ntuf_root_dir = " + filepath.Join(f.dir, "tuf") + "\nstate_dir = " + filepath.Join(f.dir, "state") + "\n"
	if f.cfg, err = ParseCatalogConfig([]byte(text)); err != nil {
		t.Fatal(err)
	}
	return f
}

func (f *catFixture) setRoot(r *tuftest.Repo) {
	b, err := r.RootJSON()
	if err != nil {
		f.t.Fatal(err)
	}
	p := filepath.Join(f.dir, "tuf", "catalog", "root.json")
	if err := os.MkdirAll(filepath.Dir(p), 0o755); err != nil {
		f.t.Fatal(err)
	}
	if err := os.WriteFile(p, b, 0o644); err != nil {
		f.t.Fatal(err)
	}
}

func (f *catFixture) add(version string, content []byte) {
	f.repo.AddRaw("catalog/catalog-"+version+".tar.gz", tuftest.Meta{Version: version}, content)
}

func (f *catFixture) publish() {
	if err := f.repo.Publish(f.served, 0); err != nil {
		f.t.Fatal(err)
	}
}

func (f *catFixture) sync() (*CatalogResult, error) {
	return SyncCatalog(context.Background(), f.cfg, f.hc, time.Now())
}

func (f *catFixture) active() string {
	a, err := CatalogStatus(f.cfg)
	if err != nil {
		f.t.Fatal(err)
	}
	return a.Version
}

func (f *catFixture) manifest(app string) string {
	b, err := os.ReadFile(filepath.Join(f.cfg.StateDir, "current", "apps", app, "onemind.app.yaml"))
	if err != nil {
		return ""
	}
	return string(b)
}

func TestCatalogNewAppArrivesWithoutOSUpdate(t *testing.T) {
	f := newCatFixture(t)
	f.add("1.1", goodTar(t, "1.1", "alpha"))
	f.publish()
	res, err := f.sync()
	if err != nil || res.Decision != "updated" || res.Apps != 1 {
		t.Fatalf("sync = %+v, %v", res, err)
	}
	if f.manifest("alpha") == "" || f.manifest("beta") != "" {
		t.Fatal("alpha should be live, beta not yet")
	}
	// Same version again: nothing to do.
	if res, err = f.sync(); err != nil || res.Decision != "up-to-date" {
		t.Fatalf("second sync = %+v, %v", res, err)
	}
	// The channel adds an app; the box gets it on the next sync.
	f.add("1.2", goodTar(t, "1.2", "alpha", "beta"))
	f.publish()
	if res, err = f.sync(); err != nil || res.Decision != "updated" || res.Apps != 2 {
		t.Fatalf("sync = %+v, %v", res, err)
	}
	if f.manifest("beta") == "" || f.active() != "1.2" {
		t.Fatal("beta should be live at 1.2")
	}
}

// Market 3.0 task 7: kev.json and vex/<name>.json travel in the release and land in the release folder;
// anything else outside apps/ is still refused.
func TestCatalogCarriesKevAndVex(t *testing.T) {
	f := newCatFixture(t)
	f.add("1.1", catalogTar(t, tarEntry{name: "index.json", body: indexJSON(t, "1.1", []string{"alpha"}, nil)},
		tarEntry{name: "apps/alpha/onemind.app.yaml", body: "id: alpha\n"},
		tarEntry{name: "kev.json", body: `{"cves":["CVE-2024-0001"]}`},
		tarEntry{typ: tar.TypeDir, name: "vex/"},
		tarEntry{name: "vex/publisher.json", body: "{}"}))
	f.publish()
	if res, err := f.sync(); err != nil || res.Apps != 1 {
		t.Fatalf("sync = %+v, %v", res, err)
	}
	for _, p := range []string{"kev.json", "vex/publisher.json"} {
		if _, err := os.Stat(filepath.Join(f.cfg.StateDir, "current", p)); err != nil {
			t.Fatalf("%s not in the active release: %v", p, err)
		}
	}
	g := newCatFixture(t)
	g.add("1.1", catalogTar(t, tarEntry{name: "index.json", body: indexJSON(t, "1.1", []string{"alpha"}, nil)},
		tarEntry{name: "apps/alpha/onemind.app.yaml", body: "id: alpha\n"}, tarEntry{name: "vex/../evil.json", body: "{}"}))
	g.publish()
	if _, err := g.sync(); err == nil {
		t.Fatal("a vex path outside vex/ was accepted")
	}
}

func TestCatalogTamperedBundleRefused(t *testing.T) {
	f := newCatFixture(t)
	f.add("1.1", goodTar(t, "1.1", "alpha"))
	f.publish()
	if _, err := f.sync(); err != nil {
		t.Fatal(err)
	}
	f.add("1.2", goodTar(t, "1.2", "alpha", "beta"))
	f.publish()
	// A mirror swaps the tarball after signing: same name, other bytes, same length is not needed.
	evil := goodTar(t, "1.2", "alpha", "evil")
	if err := os.WriteFile(filepath.Join(f.served, "catalog-1.2.tar.gz"), evil, 0o644); err != nil {
		t.Fatal(err)
	}
	if _, err := f.sync(); err == nil {
		t.Fatal("tampered catalog was accepted")
	}
	if f.active() != "1.1" || f.manifest("evil") != "" || f.manifest("beta") != "" {
		t.Fatal("a refused catalog must leave the active one untouched")
	}
}

func TestCatalogWrongRootRefused(t *testing.T) {
	f := newCatFixture(t)
	other, err := tuftest.New(time.Now())
	if err != nil {
		t.Fatal(err)
	}
	f.setRoot(other) // the image trusts a different key set than the one signing the channel
	f.add("1.1", goodTar(t, "1.1", "alpha"))
	f.publish()
	if _, err := f.sync(); err == nil || f.active() != "" {
		t.Fatalf("a catalog signed by an unknown root was accepted (err=%v)", err)
	}
}

func TestCatalogRollbackRefused(t *testing.T) {
	f := newCatFixture(t)
	f.add("2.0", goodTar(t, "2.0", "alpha"))
	f.publish()
	if _, err := f.sync(); err != nil {
		t.Fatal(err)
	}
	// A channel that now only offers an older (still validly signed) catalog must not downgrade us.
	f.repo.RemoveTarget("catalog/catalog-2.0.tar.gz")
	f.add("1.0", goodTar(t, "1.0", "old"))
	f.publish()
	res, err := f.sync()
	if err != nil || res.Decision != "up-to-date" || f.active() != "2.0" || f.manifest("old") != "" {
		t.Fatalf("sync = %+v, %v, active %s", res, err, f.active())
	}
}

func TestCatalogUnsafeArchivesRefused(t *testing.T) {
	cases := map[string][]tarEntry{
		"symlink":       {{name: "apps/a/onemind.app.yaml", body: "x"}, {name: "apps/a/link", typ: tar.TypeSymlink, link: "/etc/passwd"}},
		"dotdot":        {{name: "apps/../../etc/x", body: "x"}},
		"absolute":      {{name: "/etc/x", body: "x"}},
		"outside apps":  {{name: "evil/onemind.app.yaml", body: "x"}},
		"no manifest":   {{name: "apps/a/scan.json", body: "{}"}},
		"empty":         {},
		"duplicate":     {{name: "apps/a/onemind.app.yaml", body: "x"}, {name: "apps/a/onemind.app.yaml", body: "y"}},
		"hardlink":      {{name: "apps/a/onemind.app.yaml", body: "x"}, {name: "apps/a/h", typ: tar.TypeLink, link: "apps/a/onemind.app.yaml"}},
		"folder escape": {{name: "apps/a/../b/onemind.app.yaml", body: "x"}},
	}
	for name, es := range cases {
		t.Run(name, func(t *testing.T) {
			f := newCatFixture(t)
			f.add("1.1", catalogTar(t, es...))
			f.publish()
			if _, err := f.sync(); err == nil {
				t.Fatal("unsafe catalog accepted")
			}
			if f.active() != "" {
				t.Fatal("nothing may be activated")
			}
			if _, err := os.Lstat(filepath.Join(f.cfg.StateDir, "current")); err == nil {
				t.Fatal("current symlink must not exist")
			}
		})
	}
}

func TestCatalogKeepsTwoReleases(t *testing.T) {
	f := newCatFixture(t)
	for _, v := range []string{"1.1", "1.2", "1.3"} {
		f.add(v, goodTar(t, v, "alpha"))
		f.publish()
		if _, err := f.sync(); err != nil {
			t.Fatal(err)
		}
	}
	ents, _ := os.ReadDir(filepath.Join(f.cfg.StateDir, "releases"))
	var names []string
	for _, e := range ents {
		names = append(names, e.Name())
	}
	if strings.Join(names, ",") != "1.2,1.3" {
		t.Fatalf("releases = %v", names)
	}
}

func TestCatalogConfigRules(t *testing.T) {
	if _, err := ParseCatalogConfig([]byte("channel = stable\nurl = https://x.example\n")); err == nil {
		t.Fatal("catalog.conf must not name an OS channel")
	}
	if _, err := ParseConfig([]byte("channel = catalog\nurl = https://x.example\n")); err == nil {
		t.Fatal("update.conf must not accept the catalog channel")
	}
	if _, err := ParseCatalogConfig([]byte("url = http://example.com\n")); err == nil {
		t.Fatal("plain http to a remote host must be refused")
	}
}

func TestCatalogBadSignatureRefused(t *testing.T) {
	f := newCatFixture(t)
	f.add("1.1", goodTar(t, "1.1", "alpha"))
	f.publish()
	if _, err := f.sync(); err != nil {
		t.Fatal(err)
	}
	f.add("1.2", goodTar(t, "1.2", "alpha", "beta"))
	f.publish()
	// Someone edits the signed targets list after signing (here: points 1.2 at other bytes).
	p := filepath.Join(f.served, "targets.json")
	b, err := os.ReadFile(p)
	if err != nil {
		t.Fatal(err)
	}
	var doc map[string]any
	if err := json.Unmarshal(b, &doc); err != nil {
		t.Fatal(err)
	}
	targets := doc["signed"].(map[string]any)["targets"].(map[string]any)
	targets["catalog/catalog-1.2.tar.gz"].(map[string]any)["hashes"] = map[string]any{"sha256": strings.Repeat("0", 64)}
	b, _ = json.Marshal(doc)
	for _, name := range []string{"targets.json", "2.targets.json", "3.targets.json"} { // every name the client may ask for
		_ = os.WriteFile(filepath.Join(f.served, name), b, 0o644)
	}
	_, err = f.sync()
	if err == nil {
		t.Fatal("a targets.json changed after signing was accepted")
	}
	t.Log("refused:", err)
	if f.active() != "1.1" || f.manifest("beta") != "" {
		t.Fatal("a refused catalog must leave the active one untouched")
	}
}

func TestCatalogIndexRules(t *testing.T) {
	set := func(k string, v any) func(map[string]any) { return func(d map[string]any) { d[k] = v } }
	image := func(edit func(map[string]any)) func(map[string]any) {
		return func(d map[string]any) {
			app := d["apps"].(map[string]any)["alpha"].(map[string]any)
			edit(app["images"].([]any)[0].(map[string]any))
		}
	}
	files := func(index string, apps ...string) []tarEntry {
		es := []tarEntry{{name: "index.json", body: index}}
		for _, a := range apps {
			es = append(es, tarEntry{name: "apps/" + a + "/onemind.app.yaml", body: "id: " + a + "\n"})
		}
		return es
	}
	cases := map[string][]tarEntry{
		"no index":          {{name: "apps/alpha/onemind.app.yaml", body: "x"}},
		"not json":          files("{", "alpha"),
		"other version":     files(indexJSON(t, "1.0", []string{"alpha"}, nil), "alpha"),
		"other apiVersion":  files(indexJSON(t, "1.1", []string{"alpha"}, set("apiVersion", "onemind.catalogue/v0")), "alpha"),
		"no built_at":       files(indexJSON(t, "1.1", []string{"alpha"}, set("built_at", "")), "alpha"),
		"app not indexed":   files(indexJSON(t, "1.1", []string{"alpha"}, nil), "alpha", "beta"),
		"indexed, not held": files(indexJSON(t, "1.1", []string{"alpha", "beta"}, nil), "alpha"),
		"unknown state":     files(indexJSON(t, "1.1", []string{"alpha"}, func(d map[string]any) { d["apps"].(map[string]any)["alpha"].(map[string]any)["state"] = "hidden" }), "alpha"),
		"tag as digest":     files(indexJSON(t, "1.1", []string{"alpha"}, image(func(i map[string]any) { i["observed"].(map[string]any)["index_digest"] = "latest" })), "alpha"),
		"ref with digest":   files(indexJSON(t, "1.1", []string{"alpha"}, image(func(i map[string]any) { i["ref"] = "docker.io/x@" + testDigest })), "alpha"),
		"unknown class":     files(indexJSON(t, "1.1", []string{"alpha"}, image(func(i map[string]any) { i["provenance"] = map[string]any{"class": "P0"} })), "alpha"),
		"odd arch":          files(indexJSON(t, "1.1", []string{"alpha"}, image(func(i map[string]any) { i["observed"].(map[string]any)["archs"] = []string{"../x"} })), "alpha"),
		"index in a folder": append(files(indexJSON(t, "1.1", []string{"alpha"}, nil), "alpha"), tarEntry{name: "apps/index.json", body: "{}"}),
		// Market 3.0 task 6: a P1 claim names who signs, and the release carries the trust root to check it.
		"P1 without identity":   append(files(indexJSON(t, "1.1", []string{"alpha"}, p1(t, false)), "alpha"), trustRoot),
		"P1 without root":       files(indexJSON(t, "1.1", []string{"alpha"}, func(d map[string]any) { p1(t, true)(d); delete(d, "sigstore_trusted_root") }), "alpha"),
		"root not named":        append(files(indexJSON(t, "1.1", []string{"alpha"}, nil), "alpha"), trustRoot),
		"root named, not held":  files(indexJSON(t, "1.1", []string{"alpha"}, set("sigstore_trusted_root", "trusted_root.json")), "alpha"),
		"root of another kind":  append(files(indexJSON(t, "1.1", []string{"alpha"}, p1(t, true)), "alpha"), tarEntry{name: "trusted_root.json", body: `{"mediaType":"application/json"}`}),
		"root in another place": append(files(indexJSON(t, "1.1", []string{"alpha"}, set("sigstore_trusted_root", "../root.json")), "alpha"), trustRoot),
	}
	for name, es := range cases {
		t.Run(name, func(t *testing.T) {
			f := newCatFixture(t)
			f.add("1.1", catalogTar(t, es...))
			f.publish()
			_, err := f.sync()
			if err == nil {
				t.Fatal("a catalog with a bad index was accepted")
			}
			t.Log("refused:", err)
			if f.active() != "" || f.manifest("alpha") != "" {
				t.Fatal("nothing may be activated")
			}
		})
	}
}

var trustRoot = tarEntry{name: "trusted_root.json", body: `{"mediaType":"application/vnd.dev.sigstore.trustedroot+json;version=0.1","tlogs":[]}`}

// p1 makes alpha's image a P1 claim (with or without who signs it) and names the trust root.
func p1(t *testing.T, signer bool) func(map[string]any) {
	return func(d map[string]any) {
		d["sigstore_trusted_root"] = "trusted_root.json"
		img := d["apps"].(map[string]any)["alpha"].(map[string]any)["images"].([]any)[0].(map[string]any)
		img["provenance"] = map[string]any{"class": "P1", "kind": "cosign"}
		if signer {
			img["provenance"] = map[string]any{"class": "P1", "kind": "cosign", "issuer": "https://token.actions.githubusercontent.com",
				"identity": "https://github.com/example/alpha/.github/workflows/release.yml@refs/tags/"}
		}
	}
}

func TestCatalogP1CarriesTrustRoot(t *testing.T) {
	f := newCatFixture(t)
	f.add("1.1", catalogTar(t, tarEntry{name: "index.json", body: indexJSON(t, "1.1", []string{"alpha"}, p1(t, true))},
		trustRoot, tarEntry{name: "apps/alpha/onemind.app.yaml", body: "x"}))
	f.publish()
	if _, err := f.sync(); err != nil {
		t.Fatal(err)
	}
	if b, err := os.ReadFile(filepath.Join(f.cfg.StateDir, "current", "trusted_root.json")); err != nil || string(b) != trustRoot.body {
		t.Fatal("the gateway reads trusted_root.json next to index.json:", err)
	}
}

func TestCatalogIndexSummaryInStatus(t *testing.T) {
	f := newCatFixture(t)
	index := indexJSON(t, "1.1", []string{"alpha", "beta"}, func(d map[string]any) {
		d["apps"].(map[string]any)["beta"].(map[string]any)["state"] = "withdrawn"
	})
	f.add("1.1", catalogTar(t, tarEntry{name: "index.json", body: index},
		tarEntry{name: "apps/alpha/onemind.app.yaml", body: "x"}, tarEntry{name: "apps/beta/onemind.app.yaml", body: "x"}))
	f.publish()
	if _, err := f.sync(); err != nil {
		t.Fatal(err)
	}
	a, err := CatalogStatus(f.cfg)
	if err != nil || a.BuiltAt != "2026-12-02T06:00:00Z" || a.States["listed"] != 1 || a.States["withdrawn"] != 1 {
		t.Fatalf("status = %+v, %v", a, err)
	}
	if _, err := os.Stat(filepath.Join(f.cfg.StateDir, "current", "index.json")); err != nil {
		t.Fatal("the gateway reads index.json next to apps/:", err)
	}
}
