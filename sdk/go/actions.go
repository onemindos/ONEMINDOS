// SPDX-License-Identifier: Apache-2.0

package onemind

import (
	"context"
	"crypto/rand"
	"errors"
	"fmt"
	"net/http"
	"net/url"
	"strconv"
	"sync"
	"time"
)

// DefaultExpiry is how long a request waits for the owner unless the caller says otherwise.
const DefaultExpiry = 24 * time.Hour

// ActionsService is /v1/actions: request, list, get, approve, deny, and a Wait helper.
type ActionsService struct{ c *Client }

// ActionRequest is what a caller asks for. The SDK fills the idempotency key and expiry.
type ActionRequest struct {
	Type  string
	AppID string
	// TargetNode is the machine the owner picked for app.install or app.update ("Run on…", Market 3.0
	// task 9); empty lets the hub choose. AllowSDStorage is the owner's yes to app data on that machine's
	// SD card or eMMC, which the hub refuses by default.
	TargetNode     string
	AllowSDStorage bool
	// ToRevision and RestoreData are for app.rollback: the kept release to return to (0 = the one before the
	// running release; GET /v1/apps/{app_id}/releases) and the owner's choice to also put back the data from
	// just before the update.
	ToRevision  int
	RestoreData bool
	// ExpiresIn defaults to 24 h and is counted on the hub's clock.
	ExpiresIn time.Duration
	// IdempotencyKey defaults to a fresh UUIDv4, reused on every retry of this one call.
	IdempotencyKey string
}

type actionBody struct {
	Type           string         `json:"type"`
	Params         map[string]any `json:"params"`
	IdempotencyKey string         `json:"idempotency_key"`
	ExpiresAt      string         `json:"expires_at"`
}

// maxExpiries bounds expiryMemo.
const maxExpiries = 1024

// expiryMemo fixes expires_at once per idempotency key. The hub compares the whole request body when a
// key is replayed, so a retry that recomputed expires_at in a later second would get a 409.
type expiryMemo struct {
	mu    sync.Mutex
	m     map[string]memoEntry
	order []string // keys, oldest first; each key appears once
}

type memoEntry struct {
	text string
	at   time.Time
}

func (e *expiryMemo) get(key string, now time.Time, span time.Duration) string {
	e.mu.Lock()
	defer e.mu.Unlock()
	if h, ok := e.m[key]; ok && h.at.After(now) {
		return h.text
	}
	if e.m == nil {
		e.m = map[string]memoEntry{}
	}
	at := now.Add(span)
	text := at.UTC().Format(time.RFC3339)
	if _, ok := e.m[key]; !ok {
		e.order = append(e.order, key)
	}
	e.m[key] = memoEntry{text: text, at: at}
	live := e.order[:0]
	for _, k := range e.order {
		if e.m[k].at.After(now) {
			live = append(live, k)
		} else { // expired: the hub would refuse a replay anyway
			delete(e.m, k)
		}
	}
	e.order = live
	for len(e.order) > maxExpiries {
		delete(e.m, e.order[0])
		e.order = e.order[1:]
	}
	return text
}

// NewIdempotencyKey returns a random UUIDv4.
func NewIdempotencyKey() string {
	var b [16]byte
	_, _ = rand.Read(b[:])
	b[6] = b[6]&0x0f | 0x40
	b[8] = b[8]&0x3f | 0x80
	return fmt.Sprintf("%x-%x-%x-%x-%x", b[0:4], b[4:6], b[6:8], b[8:10], b[10:16])
}

// Request is operation actions.create: it files the action in awaiting_approval. It is retried
// safely with one idempotency key: a replay returns the original action.
func (s *ActionsService) Request(ctx context.Context, r ActionRequest) (*Action, error) {
	if r.ExpiresIn <= 0 {
		r.ExpiresIn = DefaultExpiry
	}
	fresh := r.IdempotencyKey == ""
	if fresh {
		r.IdempotencyKey = NewIdempotencyKey()
	}
	if _, err := s.c.Instance.Get(ctx); err != nil { // learn the hub clock first (and fail fast)
		return nil, err
	}
	body := actionBody{Type: r.Type, Params: map[string]any{"app_id": r.AppID}, IdempotencyKey: r.IdempotencyKey}
	if r.TargetNode != "" {
		body.Params["target_node"] = r.TargetNode
	}
	if r.AllowSDStorage {
		body.Params["allow_sd_storage"] = true
	}
	if r.ToRevision > 0 {
		body.Params["to_revision"] = r.ToRevision
	}
	if r.RestoreData {
		body.Params["restore_data"] = true
	}
	if fresh {
		body.ExpiresAt = s.c.HubNow().Add(r.ExpiresIn).UTC().Format(time.RFC3339)
	} else { // the caller's key may be replayed: keep expires_at identical (the hub compares the body)
		body.ExpiresAt = s.c.expiries.get(r.IdempotencyKey, s.c.HubNow(), r.ExpiresIn)
	}
	var a Action
	_, err := s.c.do(ctx, request{method: http.MethodPost, path: "/v1/actions", body: body, retry: true}, &a)
	if err != nil {
		return nil, err
	}
	return &a, nil
}

// List is operation actions.list: the first page (the gateway's default of 100, newest first).
// Use ListAll to read every page.
func (s *ActionsService) List(ctx context.Context) ([]Action, error) {
	var v []Action
	return v, s.c.Do(ctx, http.MethodGet, "/v1/actions", nil, &v)
}

// ActionsQuery filters GET /v1/actions. Zero values are left out.
type ActionsQuery struct {
	State  string // one lifecycle state, applied by the gateway
	Limit  int    // page size (gateway default 100, at most 500)
	Cursor string // from the previous page's NextCursor
}

// ListPage is operation actions.list with filters: one page, and the cursor of the next ("" at the end).
func (s *ActionsService) ListPage(ctx context.Context, q ActionsQuery) (acts []Action, next string, err error) {
	v := url.Values{}
	if q.State != "" {
		v.Set("state", q.State)
	}
	if q.Limit > 0 {
		v.Set("limit", strconv.Itoa(q.Limit))
	}
	if q.Cursor != "" {
		v.Set("cursor", q.Cursor)
	}
	path := "/v1/actions"
	if enc := v.Encode(); enc != "" {
		path += "?" + enc
	}
	hdr, err := s.c.do(ctx, request{method: http.MethodGet, path: path, retry: true}, &acts)
	if err != nil {
		return nil, "", err
	}
	if m := linkNext.FindStringSubmatch(hdr.Get("Link")); m != nil {
		if u, perr := url.Parse(m[1]); perr == nil {
			next = u.Query().Get("cursor")
		}
	}
	return acts, next, nil
}

// ListAll follows the cursors and returns every action matching q (State), newest first, stopping at
// max when max > 0.
func (s *ActionsService) ListAll(ctx context.Context, q ActionsQuery, max int) ([]Action, error) {
	var all []Action
	for {
		page, next, err := s.ListPage(ctx, q)
		if err != nil {
			return nil, err
		}
		all = append(all, page...)
		if max > 0 && len(all) >= max {
			return all[:max], nil
		}
		if next == "" {
			return all, nil
		}
		q.Cursor = next
	}
}

// Get is operation actions.get.
func (s *ActionsService) Get(ctx context.Context, id string) (*Action, error) {
	var v Action
	return &v, s.c.Do(ctx, http.MethodGet, "/v1/actions/"+url.PathEscape(id), nil, &v)
}

// Approve is operation actions.approve (owner only). Never retried blindly: after an ambiguous
// failure the action is read back (SDK.md §3.7).
func (s *ActionsService) Approve(ctx context.Context, id string) (*Action, error) {
	return s.decide(ctx, id, "approve", nil)
}

// ApproveAcceptingLicence is Approve with accept_licence set to the app id: the owner's typed
// confirmation that a blocked or unknown licence class is accepted (#173). Same read-back rule.
func (s *ActionsService) ApproveAcceptingLicence(ctx context.Context, id, appID string) (*Action, error) {
	return s.decide(ctx, id, "approve", map[string]string{"accept_licence": appID})
}

// ApproveBound approves with the plan fingerprint the approver was shown (Action.PlanSha256), and the
// typed licence confirmation when one is needed (#173). The gateway refuses an approval without the
// fingerprint for a tainted agent's request (AIG-04) or a physical action (#723), so a client that shows
// the plan should always pass it. Either argument may be empty. Same read-back rule as Approve.
func (s *ActionsService) ApproveBound(ctx context.Context, id, planSHA256, acceptLicence string) (*Action, error) {
	return s.ApproveConfirmed(ctx, id, planSHA256, ApproveConfirmations{AcceptLicence: acceptLicence})
}

// ApproveConfirmations are the owner's typed confirmations an approval may need: AcceptLicence for a licence
// class that is not green (#173), AcceptScan for an app whose images ship in the OS image and whose shipped scan
// was more than 7 days old on the release date (reason scan_unconfirmed). Each is the app id, or empty.
type ApproveConfirmations struct {
	AcceptLicence string
	AcceptScan    string
}

// ApproveConfirmed is ApproveBound with any typed confirmations. Same read-back rule as Approve.
func (s *ActionsService) ApproveConfirmed(ctx context.Context, id, planSHA256 string, c ApproveConfirmations) (*Action, error) {
	body := approvalBody(planSHA256, c)
	if len(body) == 0 {
		return s.decide(ctx, id, "approve", nil)
	}
	return s.decide(ctx, id, "approve", body)
}

// ApprovalAuthenticator is the proof of password and authenticator code bound to
// a specific approval challenge. BoxCode is used for an L2 approval at the box.
type ApprovalAuthenticator struct {
	Challenge string
	Password  string
	TOTP      string
	BoxCode   string
}

// ApproveWithAuthenticator submits the proof for one pending action and plan.
// A lost reply follows the same read-back rule as Approve.
func (s *ActionsService) ApproveWithAuthenticator(ctx context.Context, id, planSHA256, acceptLicence string, proof ApprovalAuthenticator) (*Action, error) {
	return s.ApproveWithAuthenticatorConfirmed(ctx, id, planSHA256, ApproveConfirmations{AcceptLicence: acceptLicence}, proof)
}

// ApproveWithAuthenticatorConfirmed is ApproveWithAuthenticator with any typed confirmations.
func (s *ActionsService) ApproveWithAuthenticatorConfirmed(ctx context.Context, id, planSHA256 string, c ApproveConfirmations, proof ApprovalAuthenticator) (*Action, error) {
	body := approvalBody(planSHA256, c)
	body["password_totp"] = map[string]string{"challenge": proof.Challenge, "password": proof.Password, "totp": proof.TOTP}
	if proof.BoxCode != "" {
		body["box_code"] = proof.BoxCode
	}
	return s.decideRequest(ctx, id, "approve", request{body: body, noRedirects: true})
}

func approvalBody(planSHA256 string, c ApproveConfirmations) map[string]any {
	body := map[string]any{}
	if planSHA256 != "" {
		body["plan_sha256"] = planSHA256
	}
	if c.AcceptLicence != "" {
		body["accept_licence"] = c.AcceptLicence
	}
	if c.AcceptScan != "" {
		body["accept_scan"] = c.AcceptScan
	}
	return body
}

// Deny is operation actions.deny (owner only), with the same read-back rule as Approve.
func (s *ActionsService) Deny(ctx context.Context, id string) (*Action, error) {
	return s.decide(ctx, id, "deny", nil)
}

func (s *ActionsService) decide(ctx context.Context, id, verb string, body any) (*Action, error) {
	return s.decideRequest(ctx, id, verb, request{body: body})
}

func (s *ActionsService) decideRequest(ctx context.Context, id, verb string, req request) (*Action, error) {
	var a Action
	req.method = http.MethodPost
	req.path = "/v1/actions/" + url.PathEscape(id) + "/" + verb
	_, err := s.c.do(ctx, req, &a)
	if err == nil {
		return &a, nil
	}
	var e *Error
	if !errors.As(err, &e) || (e.Status != 0 && e.Status < 500) {
		return nil, err // a clear answer from the gateway
	}
	// Sent, then lost: read back. Only a decision recorded for this very principal is success.
	got, rerr := s.Get(ctx, id)
	if rerr != nil {
		return nil, &Error{Code: "ambiguous_result", Message: verb + " may or may not have been applied; check the action", cause: err}
	}
	if got.State != "awaiting_approval" && got.DecidedBy != nil && s.c.principal != "" && got.DecidedBy.Id == s.c.principal {
		return got, nil
	}
	return nil, &Error{Code: "ambiguous_result", Message: fmt.Sprintf("%s may or may not have been applied; the action is now %s", verb, got.State), Action: got, cause: err}
}

// Wait polls the action until it is terminal or ctx ends, calling onChange on each new state.
func (s *ActionsService) Wait(ctx context.Context, id string, every time.Duration, onChange func(*Action)) (*Action, error) {
	if every <= 0 {
		every = 2 * time.Second
	}
	last := ""
	for {
		a, err := s.Get(ctx, id)
		if err != nil {
			return nil, err
		}
		if a.State != last {
			last = a.State
			if onChange != nil {
				onChange(a)
			}
		}
		if Terminal(a.State) {
			return a, nil
		}
		if err := s.c.sleep(ctx, every); err != nil {
			return a, err
		}
	}
}
