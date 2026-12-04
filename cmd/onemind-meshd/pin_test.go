// SPDX-License-Identifier: Apache-2.0

package main

import (
	"os"
	"regexp"
	"slices"
	"strings"
	"testing"
)

// lockBlock reads os/versions.lock.yaml onemind_layer.tailscale_source the way build-meshd.sh does.
func lockBlock(t *testing.T) map[string]string {
	t.Helper()
	raw, err := os.ReadFile("../../os/versions.lock.yaml")
	if err != nil {
		t.Fatal(err)
	}
	out := map[string]string{}
	in := false
	for _, line := range strings.Split(string(raw), "\n") {
		switch {
		case strings.HasPrefix(line, "  tailscale_source:"):
			in = true
		case in && strings.HasPrefix(line, "  ") && !strings.HasPrefix(line, "    "):
			return out
		case in && strings.HasPrefix(line, "    "):
			k, v, ok := strings.Cut(strings.TrimSpace(line), ":")
			if !ok {
				continue
			}
			v, _, _ = strings.Cut(v, " #")
			out[k] = strings.TrimSpace(v)
		}
	}
	return out
}

func scriptVar(t *testing.T, script, name string) string {
	t.Helper()
	m := regexp.MustCompile(`(?m)^` + name + `=(\S+)`).FindStringSubmatch(script)
	if m == nil {
		t.Fatalf("%s not set in build-tailscale.sh", name)
	}
	return m[1]
}

// The sidecar builds from the same pin and tags as the box's client: build-tailscale.sh's values equal
// the lock block, and build-meshd.sh takes every value from that block and hard-codes none.
func TestTheSidecarBuildsFromTheSamePinAndTags(t *testing.T) {
	lock := lockBlock(t)
	for _, k := range []string{"repo", "tag", "commit", "go", "patch", "tags"} {
		if lock[k] == "" {
			t.Fatalf("tailscale_source.%s missing from os/versions.lock.yaml", k)
		}
	}
	raw, err := os.ReadFile("../../os/rootfs/build-tailscale.sh")
	if err != nil {
		t.Fatal(err)
	}
	box := string(raw)
	for k, v := range map[string]string{"tag": "TAILSCALE_TAG", "commit": "TAILSCALE_COMMIT", "go": "GO_TAILSCALE_VERSION", "tags": "TAILSCALE_TAGS"} {
		if got := scriptVar(t, box, v); got != lock[k] {
			t.Errorf("build-tailscale.sh %s=%s but versions.lock.yaml tailscale_source.%s=%s", v, got, k, lock[k])
		}
	}
	if got := scriptVar(t, box, "TAILSCALE_REPO"); got != lock["repo"]+".git" {
		t.Errorf("build-tailscale.sh clones %s, the lock pins %s", got, lock["repo"])
	}
	if !strings.Contains(box, "tailscale/onemind-hardening.patch") || lock["patch"] != "os/rootfs/tailscale/onemind-hardening.patch" {
		t.Errorf("both builds must apply os/rootfs/tailscale/onemind-hardening.patch (lock: %s)", lock["patch"])
	}

	raw, err = os.ReadFile("build-meshd.sh")
	if err != nil {
		t.Fatal(err)
	}
	ours := string(raw)
	for _, want := range []string{"TS_REPO=$(pin repo)", "TS_TAG=$(pin tag)", "TS_COMMIT=$(pin commit)", "TS_GO=$(pin go)", "TS_PATCH=$(pin patch)", "TS_TAGS=$(pin tags)",
		`-tags "$TS_TAGS,onemind_meshd"`, `git -C "$T/src" apply --whitespace=nowarn "$ROOT/$TS_PATCH"`, `[ "$got" = "$TS_COMMIT" ]`,
		`check-tailscale-hosts.sh" "$T/out/$EXE"`, "CGO_ENABLED=0", "-trimpath", "-buildvcs=false", "-buildid="} {
		if !strings.Contains(ours, want) {
			t.Errorf("build-meshd.sh lacks %q", want)
		}
	}
	for _, v := range []string{lock["tag"], lock["commit"], lock["go"], "ts_omit_"} {
		if strings.Contains(ours, v) {
			t.Errorf("build-meshd.sh hard-codes %q: it must read it from os/versions.lock.yaml", v)
		}
	}

	var tags []string
	for _, tag := range strings.Split(lock["tags"], ",") {
		name, ok := strings.CutPrefix(tag, "ts_omit_")
		if !ok {
			t.Errorf("tag %s is not an upstream omit tag", tag)
		}
		tags = append(tags, name)
	}
	if !slices.Equal(tags, OmittedFeatures) {
		t.Errorf("the self-test checks %v but the pin omits %v", OmittedFeatures, tags)
	}
}

// The node's control URL comes from the validated config only: main_tsnet.go never leaves it to the
// upstream default or the environment.
func TestTheNodeUsesOnlyTheValidatedControlURL(t *testing.T) {
	raw, err := os.ReadFile("main_tsnet.go")
	if err != nil {
		t.Fatal(err)
	}
	src := string(raw)
	for _, want := range []string{"ControlURL: c.LoginServer", "ScrubEnv()", "SelfTest(discard{}, facts()) != 0", "//go:build onemind_meshd"} {
		if !strings.Contains(src, want) {
			t.Errorf("main_tsnet.go lacks %q", want)
		}
	}
	if regexp.MustCompile(`tailscale\.(com|io|net)["/]|ts\.net`).MatchString(strings.ReplaceAll(src, `"tailscale.com/`, "")) {
		t.Error("main_tsnet.go names a Tailscale company host")
	}
}
