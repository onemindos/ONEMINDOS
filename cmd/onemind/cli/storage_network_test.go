// SPDX-License-Identifier: Apache-2.0

package cli

import (
	"bytes"
	"crypto/ecdh"
	"crypto/rand"
	"encoding/base64"
	"encoding/json"
	"io"
	"net/http"
	"strings"
	"testing"

	onemind "github.com/onemindos/onemindos/sdk/go"
)

type networkStorageTransport func(*http.Request) (*http.Response, error)

func (f networkStorageTransport) RoundTrip(r *http.Request) (*http.Response, error) { return f(r) }

func runNetworkStorage(t *testing.T, stdin, hub string, reply func(*http.Request) (int, any), args ...string) (string, error) {
	t.Helper()
	var out bytes.Buffer
	root, app := NewRoot(Env{Stdout: &out, Stderr: &out, Stdin: strings.NewReader(stdin)})
	transport := networkStorageTransport(func(r *http.Request) (*http.Response, error) {
		if r.URL.Host != "gateway.invalid" || r.Header.Get("Authorization") != "Bearer fixture-owner-token" {
			t.Fatal("request did not use the authenticated fixture gateway")
		}
		if reply == nil {
			t.Fatalf("unexpected gateway call: %s %s", r.Method, r.URL.Path)
		}
		status, body := reply(r)
		raw, err := json.Marshal(body)
		if err != nil {
			t.Fatal(err)
		}
		return &http.Response{StatusCode: status, Header: make(http.Header), Body: io.NopCloser(bytes.NewReader(raw))}, nil
	})
	client, err := onemind.New(hub, onemind.WithToken("fixture-owner-token"),
		onemind.WithHTTPClient(&http.Client{Transport: transport}), onemind.WithNoRedirects(), onemind.WithRetries(1))
	if err != nil {
		t.Fatal(err)
	}
	app.gw = client
	root.SetArgs(append([]string{"storage", "network"}, args...))
	err = root.Execute()
	return out.String(), err
}

const (
	storageFixtureHub = "https://gateway.invalid"
	storageFixtureKey = "fixture-attempt-1"
	storageFixtureID  = "net-0123456789abcdef0123456789abcdef"
)

func networkStorageView(protocol string, available bool, message string) map[string]any {
	return map[string]any{"enabled": true, "available": available,
		"protocols": []any{map[string]any{"protocol": protocol, "available": available, "message": message}}}
}

func TestStorageNetworkConnectFilesOrReplaysExactRequest(t *testing.T) {
	connects := 0
	reply := func(r *http.Request) (int, any) {
		switch r.Method + " " + r.URL.Path {
		case "GET /v1/storage/network":
			return 200, networkStorageView("nfs", true, "")
		case "POST /v1/storage/network":
			connects++
			var body map[string]string
			if err := json.NewDecoder(r.Body).Decode(&body); err != nil ||
				len(body) != 3 || body["protocol"] != "nfs" || body["host"] != "nas.invalid" || body["share"] != "/fixture" ||
				r.Header.Get("Idempotency-Key") != storageFixtureKey {
				t.Fatal("wrong connect payload or idempotency key")
			}
			status := http.StatusAccepted
			if connects > 1 {
				status = http.StatusOK
			}
			return status, map[string]any{"id": "fixture-action", "type": "storage.network.connect", "state": "awaiting_approval"}
		default:
			t.Fatalf("unexpected gateway call: %s %s", r.Method, r.URL.Path)
			return 0, nil
		}
	}
	args := []string{"connect", "nfs", "nas.invalid", "/fixture", "--idempotency-key", storageFixtureKey}
	out, err := runNetworkStorage(t, "", storageFixtureHub, reply, args...)
	if err != nil || !strings.Contains(out, "waiting for approval") || !strings.Contains(out, "dashboard Approvals") {
		t.Fatalf("connect: %q, %v", out, err)
	}
	out, err = runNetworkStorage(t, "", storageFixtureHub, reply, append(args, "--json")...)
	var action map[string]any
	if err != nil || json.Unmarshal([]byte(out), &action) != nil ||
		action["state"] != "awaiting_approval" || action["id"] != "fixture-action" || connects != 2 {
		t.Fatalf("replay: %q, %v", out, err)
	}
}

func TestStorageNetworkConnectSealsSMBSignIn(t *testing.T) {
	box, err := ecdh.X25519().GenerateKey(rand.Reader)
	if err != nil {
		t.Fatal(err)
	}
	const user, password = "fixture-smb-user", " fixture secret "
	steps := []string{"GET /v1/storage/network", "GET /v1/secrets/public-key", "POST /v1/storage/network"}
	out, err := runNetworkStorage(t, `{"user":"`+user+`","password":"`+password+`"}`, storageFixtureHub, func(r *http.Request) (int, any) {
		if len(steps) == 0 || r.Method+" "+r.URL.Path != steps[0] {
			t.Fatalf("unexpected gateway call: %s %s", r.Method, r.URL.Path)
		}
		steps = steps[1:]
		switch r.URL.Path {
		case "/v1/secrets/public-key":
			return 200, map[string]string{"alg": "X25519", "sealed_alg": "X25519-AES256GCM", "key_id": "fixture-key",
				"key": base64.RawURLEncoding.EncodeToString(box.PublicKey().Bytes())}
		case "/v1/storage/network":
			if r.Method == http.MethodGet {
				return 200, networkStorageView("smb", true, "")
			}
		}
		raw, err := io.ReadAll(r.Body)
		var request map[string]any
		if err != nil || bytes.Contains(raw, []byte(user)) || bytes.Contains(raw, []byte(password)) ||
			json.Unmarshal(raw, &request) != nil || len(request) != 4 ||
			request["protocol"] != "smb" || request["host"] != "nas.invalid" || request["share"] != "Fixture/Photos" ||
			r.Header.Get("Idempotency-Key") != storageFixtureKey {
			t.Fatal("wrong SMB request or unsealed sign-in")
		}
		sealed := obj(request["sealed"])
		if sealed["kid"] != "fixture-key" || sealed["alg"] != "X25519-AES256GCM" {
			t.Fatal("wrong sealing envelope")
		}
		form := openSealed(t, box, sealed, "onemind/app-secrets/storage:network")
		got := obj(obj(form["values"])["smb"])
		if got["user"] != user || got["password"] != password {
			t.Fatal("sealed sign-in changed")
		}
		return 202, map[string]any{"id": "fixture-smb-action", "type": "storage.network.connect", "state": "awaiting_approval"}
	}, "connect", "smb", "nas.invalid", "Fixture/Photos", "--idempotency-key", storageFixtureKey, "--smb-credentials-stdin", "--json")
	if err != nil || len(steps) != 0 || strings.Contains(out, user) || strings.Contains(out, password) || strings.Contains(out, "sealed") {
		t.Fatal("SMB request did not finish cleanly")
	}
}

func TestStorageNetworkConnectRefusalAndMissingCapability(t *testing.T) {
	for _, tc := range []struct {
		name, protocol string
		status, code   int
		body           map[string]any
	}{
		{"SMB identity refusal", "smb", 200, ExitRefused, networkStorageView("smb", false, "server identity unavailable")},
		{"NFS identity refusal", "nfs", 200, ExitRefused, networkStorageView("nfs", false, "server identity unavailable")},
		{"missing capability", "nfs", 200, ExitUnsupported, map[string]any{"available": true}},
		{"owner scope", "nfs", 403, ExitPermissionDenied, map[string]any{"error": "permission_denied", "message": "owner only"}},
	} {
		t.Run(tc.name, func(t *testing.T) {
			args := []string{"connect", tc.protocol, "nas.invalid", "/fixture", "--idempotency-key", storageFixtureKey}
			if tc.protocol == "smb" {
				args = append(args, "--smb-credentials-stdin")
			}
			out, err := runNetworkStorage(t, "invalid sign-in must stay unread", storageFixtureHub, func(r *http.Request) (int, any) {
				if r.Method != http.MethodGet || r.URL.Path != "/v1/storage/network" {
					t.Fatal("refusal must happen before any sealing-key or mutation call")
				}
				return tc.status, tc.body
			}, args...)
			if code, _ := exitFor(err); code != tc.code || out != "" {
				t.Fatalf("refusal: output %q, code %d, error %v", out, code, err)
			}
		})
	}
}

func TestStorageNetworkConnectKeepsGatewayPolicyRefusal(t *testing.T) {
	const refusal = "server identity unavailable"
	out, err := runNetworkStorage(t, "", storageFixtureHub, func(r *http.Request) (int, any) {
		switch r.Method + " " + r.URL.Path {
		case "GET /v1/storage/network":
			return 200, networkStorageView("nfs", true, "")
		case "POST /v1/storage/network":
			return 409, map[string]any{"error": "policy_refused", "message": refusal}
		default:
			t.Fatal("unexpected gateway call")
			return 0, nil
		}
	}, "connect", "nfs", "nas.invalid", "/fixture", "--idempotency-key", storageFixtureKey, "--json")
	if err == nil || !strings.Contains(err.Error(), refusal) || out != "" {
		t.Fatalf("gateway refusal: %q, %v", out, err)
	}
	if code, name := exitFor(err); code != ExitRefused || name != "policy_refused" {
		t.Fatalf("gateway refusal: %d %s", code, name)
	}
}

func TestStorageNetworkDisconnectRequiresExactAcknowledgment(t *testing.T) {
	generation := "sha256:" + strings.Repeat("a", 64)
	for _, tc := range []struct {
		name, state, receiptID, receiptGeneration string
		status, code                              int
	}{
		{"confirmed", "disconnected", storageFixtureID, generation, 200, ExitOK},
		{"unconfirmed", "uncertain", storageFixtureID, generation, 200, ExitOutcomeUnknown},
		{"wrong location", "disconnected", "net-other", generation, 200, ExitOutcomeUnknown},
		{"wrong generation", "disconnected", storageFixtureID, "sha256:" + strings.Repeat("b", 64), 200, ExitOutcomeUnknown},
		{"stale", "", "", "", 409, ExitConflict},
		{"denied", "", "", "", 403, ExitPermissionDenied},
	} {
		t.Run(tc.name, func(t *testing.T) {
			out, err := runNetworkStorage(t, "", storageFixtureHub, func(r *http.Request) (int, any) {
				var body map[string]string
				if r.Method != http.MethodPost || r.URL.Path != "/v1/storage/network/"+storageFixtureID+"/disconnect" ||
					json.NewDecoder(r.Body).Decode(&body) != nil || len(body) != 1 || body["generation"] != generation ||
					r.Header.Get("Idempotency-Key") != "" {
					t.Fatal("disconnect must send only the exact location and generation")
				}
				if tc.status == 409 {
					return tc.status, map[string]any{"error": "stale_precondition", "message": "location changed"}
				}
				if tc.status == 403 {
					return tc.status, map[string]any{"error": "permission_denied", "message": "owner required"}
				}
				return tc.status, map[string]any{"id": tc.receiptID, "generation": tc.receiptGeneration, "state": tc.state}
			}, "disconnect", storageFixtureID, "--generation", generation, "--json")
			if err != nil || tc.code != ExitOK {
				if err == nil {
					t.Fatal("expected a disconnect error")
				}
				if code, _ := exitFor(err); code != tc.code {
					t.Fatalf("disconnect exit %d, error %v", code, err)
				}
			}
			if tc.receiptID != storageFixtureID || tc.receiptGeneration != generation {
				if out != "" {
					t.Fatalf("unexpected output %q", out)
				}
			} else if !strings.Contains(out, `"state": "`+tc.state+`"`) {
				t.Fatalf("missing exact state: %q", out)
			}
		})
	}
}

func TestStorageNetworkDisconnectServerErrorLeavesOutcomeUnknown(t *testing.T) {
	generation := "sha256:" + strings.Repeat("a", 64)
	const detail = "fixture acknowledgment error"
	for _, tc := range []struct {
		name   string
		status int
		flags  []string
	}{
		{"text", http.StatusInternalServerError, nil},
		{"json", http.StatusServiceUnavailable, []string{"--json"}},
	} {
		t.Run(tc.name, func(t *testing.T) {
			calls := 0
			out, err := runNetworkStorage(t, "", storageFixtureHub, func(r *http.Request) (int, any) {
				calls++
				var body map[string]string
				if r.Method != http.MethodPost || r.URL.Path != "/v1/storage/network/"+storageFixtureID+"/disconnect" ||
					json.NewDecoder(r.Body).Decode(&body) != nil || len(body) != 1 || body["generation"] != generation ||
					r.Header.Get("Idempotency-Key") != "" {
					t.Fatal("disconnect must send only the exact location and generation")
				}
				return tc.status, map[string]any{"error": "internal", "message": detail}
			}, append([]string{"disconnect", storageFixtureID, "--generation", generation}, tc.flags...)...)
			if calls != 1 || out != "" {
				t.Fatalf("expected one request and no success output: calls=%d output=%q", calls, out)
			}
			code, name := exitFor(err)
			if code != ExitOutcomeUnknown || name != "outcome_unknown" {
				t.Fatalf("disconnect result: %d %s", code, name)
			}
			if err.Error() != "disconnect is unconfirmed; check onemind storage network list" {
				t.Fatal("expected readback guidance without the server detail")
			}
		})
	}
}

func TestStorageNetworkListShowsExactDisconnectIdentity(t *testing.T) {
	generation := "sha256:" + strings.Repeat("a", 64)
	out, err := runNetworkStorage(t, "", storageFixtureHub, func(r *http.Request) (int, any) {
		if r.Method != http.MethodGet || r.URL.Path != "/v1/storage/network" {
			t.Fatal("network list must use the owner gateway read")
		}
		view := networkStorageView("nfs", false, "server identity unavailable")
		view["locations"] = []any{map[string]any{"id": storageFixtureID, "generation": generation,
			"protocol": "nfs", "host": "nas.invalid", "share": "/fixture", "state": "unknown"}}
		return 200, view
	}, "list")
	if err != nil || !strings.Contains(out, storageFixtureID) || !strings.Contains(out, generation) ||
		!strings.Contains(out, "unknown") || !strings.Contains(out, "server identity unavailable") {
		t.Fatalf("list: %q, %v", out, err)
	}
}

func TestStorageNetworkHelpAndInvalidRequestsStayOffline(t *testing.T) {
	out, err := runNetworkStorage(t, "", storageFixtureHub, nil, "connect", "--help")
	if err != nil || !strings.Contains(out, "--idempotency-key") || !strings.Contains(out, "--smb-credentials-stdin") {
		t.Fatalf("connect help: %q, %v", out, err)
	}
	for _, args := range [][]string{
		{"disconnect", storageFixtureID},
		{"disconnect", "../" + storageFixtureID, "--generation", "sha256:" + strings.Repeat("a", 64)},
		{"connect", "nfs", "nas.invalid", "/fixture"},
		{"connect", "nfs", "nas.invalid", "/fixture", "--idempotency-key", storageFixtureKey, "--smb-credentials-stdin"},
		{"connect", "smb", "nas.invalid", "Fixture", "--idempotency-key", storageFixtureKey, "--smb-credentials-stdin", "--token-stdin"},
	} {
		if _, err := runNetworkStorage(t, "", storageFixtureHub, nil, args...); err == nil {
			t.Fatal("invalid request did not fail")
		}
	}
	if _, err := runNetworkStorage(t, "", "http://gateway.invalid", nil, "list"); err == nil {
		t.Fatal("remote cleartext gateway did not fail")
	}
}
