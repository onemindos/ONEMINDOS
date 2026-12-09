// SPDX-License-Identifier: Apache-2.0
// The approval flow (contract §3): request an action, then an owner approves or
// denies it. The gateway is the authority; these helpers only turn its answers
// into what the screens say, and never decide anything on the phone.
import { Features, OP, type OneMindApi } from '../api/client';
import { ApiError, type Action, type ActionType, type ApproveBody, type ApproveOptions, type PrincipalRef, type RememberChoice, type Risk, type SealedInput } from '../api/types';
import { ApprovalKeyError, approvalKeyMessage, type ApprovalSigner } from '../approvalKey';
import { uuidv4 } from './uuid';
import { PasskeyError, passkeyMessage, requestOptionsFrom, rpIdFor, type Passkeys } from './webauthn';

/** Default approval window for actions created from the phone (same as MCP request_action, §11.3). */
export const REQUEST_TTL_MS = 24 * 3600_000;

const VERB: Record<string, string> = {
  'app.install': 'Install',
  'app.remove': 'Remove',
  'app.start': 'Start',
  'app.stop': 'Stop',
  'app.restart': 'Restart',
  'app.update': 'Update',
  'app.rollback': 'Roll back',
};

export function actionTitle(a: Pick<Action, 'type' | 'params'>): string {
  const verb = VERB[a.type];
  const subject = a.params?.app_id ?? a.params?.node_id ?? a.params?.snapshot_id;
  if (verb) return `${verb} ${a.params?.app_id ?? '(no app)'}`;
  return typeof subject === 'string' ? `${a.type} ${subject}` : a.type;
}

/** §12.3 risk classes in plain words, for the approval card. */
export const RISK_LABEL: Record<Risk, string> = {
  read: 'Read only',
  write: 'Reversible change',
  sensitive: 'Sensitive: widens what runs or who can reach it',
  destructive: 'Destructive: data loss or downtime possible',
  actuate: 'Moves or switches a physical device',
};

/** §12.3: destructive and actuate always need a passkey; once the owner has one, every approval does (F-2). */
export function needsPasskey(a: Pick<Action, 'risk'>, ownerHasPasskey: boolean): boolean {
  return ownerHasPasskey || a.risk === 'destructive' || a.risk === 'actuate';
}

/**
 * Whether the hub takes this phone's approval key for the action under its default policy (#838, F-2):
 * read, write and sensitive only. Destructive and actuate fall back to the passkey (which also takes
 * the screen lock) unless the hub turns on `approver_key_high_risk`; physical actions always do.
 */
export function keyCovers(a: Pick<Action, 'risk'>): boolean {
  return a.risk === 'read' || a.risk === 'write' || a.risk === 'sensitive';
}

/** "agent ops-agent" / "person owner" / "unknown requester". */
export function principalLabel(p: PrincipalRef | null | undefined): string {
  if (!p) return 'unknown requester';
  return `${p.kind} ${p.id}`;
}

export function isPending(a: Action): boolean {
  return a.state === 'awaiting_approval';
}

/** Newest first by updated_at, then created_at; actions without times go last. */
export function sortByRecent(list: Action[]): Action[] {
  const t = (a: Action) => Date.parse(a.updated_at ?? a.created_at ?? '') || 0;
  return [...list].sort((x, y) => t(y) - t(x));
}

/** Create an install/remove request. The same `idempotencyKey` returns the same action (§3). */
export async function requestAction(
  api: OneMindApi,
  type: ActionType,
  appId: string,
  opts: { now?: number; idempotencyKey?: string } = {},
): Promise<Action> {
  const now = opts.now ?? Date.now();
  return api.createAction({
    type,
    params: { app_id: appId },
    idempotency_key: opts.idempotencyKey ?? uuidv4(),
    expires_at: new Date(now + REQUEST_TTL_MS).toISOString(),
  });
}

export type Decision = 'approve' | 'deny';

export type DecideResult =
  | { ok: true; action: Action; message: string }
  | { ok: false; message: string; forbidden: boolean; code: ApiError['code'] | 'passkey' | 'approval_key'; reason?: string };

/** What the approval needs besides the action: what the hub serves and how this phone signs. */
export interface StepUp {
  features: Features;
  /** The platform authenticator; undefined in the demo or when the native module is missing. */
  passkeys?: Passkeys;
  /** `/v1/me` passkeys > 0 (F-2: then every approval carries a passkey). */
  ownerHasPasskey: boolean;
  hubUrl?: string;
  /** This phone's enrolled approval key (#703); when set, every approval is signed inside the biometric prompt. */
  approvalKey?: ApprovalSigner;
  /** Deny reason (optional, shown to the requester, §12.4). */
  reason?: string;
  /** #528: the install's secrets form, already sealed on this phone. Sent with every approve attempt. */
  sealed?: SealedInput;
  /**
   * D-045 (founder, 2026-12-06: password-only approvals for now): the account password the owner typed on the card,
   * for an account with no passkey and no authenticator. Sent once, over a challenge bound to this action and plan;
   * never stored. The hub refuses it for anything that needs a proven key.
   */
  password?: string;
}

const NO_STEP_UP: StepUp = { features: Features.none(), ownerHasPasskey: false };

async function sign(a: Action, ctx: StepUp, opts: Awaited<ReturnType<OneMindApi['approveOptions']>>) {
  if (!ctx.passkeys || !ctx.passkeys.supported())
    throw new PasskeyError('not_supported', 'no platform authenticator');
  return ctx.passkeys.get(requestOptionsFrom(opts, rpIdFor(ctx.hubUrl)));
}

/**
 * §12.4 approval: fetch a challenge bound to the action and its plan, check the plan is the one on
 * the card, sign with a passkey when the risk or the owner's setup needs it, and send both.
 * If the hub asks for a passkey that the phone did not expect to need, sign once and retry.
 */
async function approveBound(api: OneMindApi, a: Action, ctx: StepUp): Promise<{ action: Action; usedKey: boolean }> {
  let usedKey = false;
  // The approval key whenever the hub offers device signing (`device_payload`); otherwise a passkey
  // only when one is needed ('key-or-passkey'), never just because this phone has a key ('key-or-none').
  type Step = 'none' | 'key-or-none' | 'key-or-passkey' | 'passkey';
  const once = async (step: Step) => {
    const opts = await api.approveOptions(a.id);
    if (a.plan_sha256 && opts.plan_sha256 !== a.plan_sha256)
      throw new ApiError(409, 'stale_precondition', 'the plan changed since this card was loaded', { reason: 'plan_changed' });
    const body: ApproveBody = { ...(opts.plan_sha256 ? { plan_sha256: opts.plan_sha256 } : {}), ...(ctx.sealed ? { sealed: ctx.sealed } : {}) };
    usedKey = (step === 'key-or-none' || step === 'key-or-passkey') && !!ctx.approvalKey && !!opts.device_payload;
    if (usedKey) body.device_signature = await ctx.approvalKey!.sign(a, opts, keyPrompt(a, opts));
    else if (step === 'key-or-passkey' || step === 'passkey') body.webauthn = await sign(a, ctx, opts);
    return api.approve(a.id, body);
  };
  if (ctx.password !== undefined && !ctx.approvalKey) {
    const opts = await api.approveOptions(a.id, { method: 'password' });
    if (a.plan_sha256 && opts.plan_sha256 !== a.plan_sha256)
      throw new ApiError(409, 'stale_precondition', 'the plan changed since this card was loaded', { reason: 'plan_changed' });
    const body: ApproveBody = { ...(opts.plan_sha256 ? { plan_sha256: opts.plan_sha256 } : {}), ...(ctx.sealed ? { sealed: ctx.sealed } : {}),
      password: { challenge: opts.challenge, password: ctx.password } };
    return { action: await api.approve(a.id, body), usedKey: false };
  }
  const first: Step = needsPasskey(a, ctx.ownerHasPasskey) ? 'key-or-passkey' : ctx.approvalKey ? 'key-or-none' : 'none';
  try {
    return { action: await once(first), usedKey };
  } catch (e) {
    const stepUp = e instanceof ApiError && e.code === 'unauthenticated' && e.reason === 'step_up_required';
    // The key was refused (F-2: destructive and actuate need a passkey): use the passkey.
    // No step-up was sent yet: add one, the key if the hub takes it, else a passkey.
    if (stepUp && usedKey) return { action: await once('passkey'), usedKey: false };
    if (stepUp && first !== 'key-or-passkey') return { action: await once('key-or-passkey'), usedKey };
    throw e;
  }
}

/** What the system biometric prompt says: the action and the plan the signature is bound to. */
function keyPrompt(a: Action, opts: { plan_sha256: string | null }): { title: string; subtitle: string } {
  const plan = opts.plan_sha256 ? `Plan ${opts.plan_sha256.replace(/^sha256:/, '').slice(0, 12)}` : 'No plan';
  return { title: `Approve: ${actionTitle(a)}`, subtitle: a.risk ? `${plan} · ${RISK_LABEL[a.risk]}` : plan };
}

/** v0 approval (no approve-options). A §12 hub that wants the plan hash says `plan_unchecked`; then send it. */
async function approvePlain(api: OneMindApi, a: Action, ctx: StepUp): Promise<Action> {
  try {
    // G-03: name the plan the owner read (the card's own fingerprint); an action with no plan sends none.
    const body: ApproveBody = { ...(a.plan_sha256 ? { plan_sha256: a.plan_sha256 } : {}), ...(ctx.sealed ? { sealed: ctx.sealed } : {}) };
    return await api.approve(a.id, Object.keys(body).length ? body : undefined);
  } catch (e) {
    if (e instanceof ApiError && e.reason === 'plan_unchecked' && ctx.features.has(OP.preview)) {
      const p = await api.preview(a.id);
      if (a.plan_sha256 && p.plan_sha256 !== a.plan_sha256)
        throw new ApiError(409, 'stale_precondition', 'the plan changed since this card was loaded', { reason: 'plan_changed' });
      return api.approve(a.id, { plan_sha256: p.plan_sha256, ...(ctx.sealed ? { sealed: ctx.sealed } : {}) });
    }
    throw e;
  }
}

/** D-046: the hub's refusal says this owner may confirm with the password alone (approval_verification). */
function passwordOffered(e: unknown): boolean {
  if (!(e instanceof ApiError)) return false;
  return (e.details ?? []).some((d) => {
    if (!d || typeof d !== 'object' || !('approval_verification' in d)) return false;
    const v = (d as { approval_verification?: { password_available?: unknown } }).approval_verification;
    return v?.password_available === true;
  });
}

/** Approve or deny one action and say what happened in plain words. Deny never needs a passkey. */
export async function decide(api: OneMindApi, action: Action, decision: Decision, ctx: StepUp = NO_STEP_UP): Promise<DecideResult> {
  const title = actionTitle(action);
  try {
    let usedKey = false;
    let updated: Action;
    if (decision === 'deny') updated = await api.deny(action.id, ctx.reason);
    else if (ctx.features.has(OP.approveOptions)) ({ action: updated, usedKey } = await approveBound(api, action, ctx));
    else updated = await approvePlain(api, action, ctx);
    const how = usedKey
      ? " with this phone's approval key"
      : updated.approval === 'passkey'
        ? ' with your passkey'
        : updated.approval === 'token'
          ? ' (without a passkey)'
          : '';
    const message =
      decision === 'deny'
        ? `Denied: ${title}.`
        : updated.state === 'succeeded'
          ? `Approved${how} and done: ${title}.`
          : updated.state === 'failed'
            ? `Approved${how}, but it failed: ${updated.result?.message ?? 'no details from the hub'}.`
            : `Approved${how}: ${title} (${updated.state.replace(/_/g, ' ')}).`;
    return { ok: true, action: updated, message };
  } catch (e) {
    return explain(e, title, decision, ctx);
  }
}

/** A failed approve or deny in plain words: what the hub or the phone refused, and that nothing changed. */
function explain(e: unknown, title: string, decision: Decision, ctx: StepUp): DecideResult & { ok: false } {
  if (e instanceof ApprovalKeyError)
    return { ok: false, message: approvalKeyMessage(e), forbidden: false, code: 'approval_key', reason: e.kind };
  if (e instanceof PasskeyError)
    return { ok: false, message: passkeyMessage(e, rpIdFor(ctx.hubUrl)), forbidden: false, code: 'passkey', reason: e.kind };
  const err = e instanceof ApiError ? e : new ApiError(0, 'unknown', String(e));
  const fail = (message: string) => ({ ok: false as const, message, forbidden: err.code === 'permission_denied', code: err.code, reason: err.reason });
  if (err.reason === 'plan_changed') return fail(`${title} changed since you opened it. Nothing was approved; check the new version.`);
  if (err.reason === 'licence_unconfirmed') return fail(`${title} has a licence that needs you to read and accept it by typing the app id. Nothing was approved; do that on the dashboard or with the onemind command.`);
  if (err.reason === 'password_approval_refused') return fail(`${err.message}. Nothing was approved.`);
  if (err.reason === 'bad_credentials' && ctx.password !== undefined) return fail('That password is not right. Nothing was approved; type it again.');
  if (err.reason === 'too_many_failures') return fail(`Too many wrong passwords. Approvals and sign-in pause for a while${err.retryAfterS ? `; try again in ${Math.ceil(err.retryAfterS / 60)} min` : ''}.`);
  if (err.reason === 'step_up_required') return fail('The hub needs your passkey for this, and this phone could not give one. Approve on the dashboard.');
  switch (err.code) {
    case 'policy_refused':
      return fail(`The install sandbox refused this plan: ${err.message}`);
    case 'rate_limited':
      return fail(`The hub asks to slow down${err.retryAfterS ? `; try again in ${err.retryAfterS} s` : ''}.`);
    case 'unavailable':
      return fail(`The hub cannot do this right now: ${err.message}. Nothing was changed.`);
    case 'permission_denied':
      return fail('Only an owner can approve or deny. This token is not an owner.');
    case 'expired':
      return fail(`${title} expired before it was approved. Ask again if it is still needed.`);
    case 'stale_precondition':
      return fail(`The hub refused: ${err.message}`);
    case 'conflict':
      return fail(`${title} was already decided elsewhere. The list is refreshed.`);
    case 'not_found':
      return fail(`${title} no longer exists on the hub.`);
    case 'network':
      return fail(`Could not reach the hub: ${err.message}. Nothing was changed.`);
    default:
      return fail(`Could not ${decision}: ${err.message}`);
  }
}

/**
 * "Approve and remember", step 1: ask the hub for its narrowest rule for this request. The hub writes the rule, its
 * words and the proof it takes, and binds the rule's hash into the challenge; the phone only shows them.
 */
export async function rememberOffer(api: OneMindApi, a: Action, choice: RememberChoice = {}): Promise<
  { ok: true; opts: ApproveOptions & { remember: NonNullable<ApproveOptions['remember']> } } | { ok: false; message: string }
> {
  try {
    let opts: ApproveOptions;
    try {
      opts = await api.approveOptions(a.id, { remember: choice });
      // D-046: an owner with no stronger factor confirms the rule with the password, over a password challenge.
      if (opts.password_available) opts = await api.approveOptions(a.id, { remember: choice, method: 'password' });
    } catch (e) {
      if (!passwordOffered(e)) throw e;
      opts = await api.approveOptions(a.id, { remember: choice, method: 'password' });
    }
    if (!opts.remember) return { ok: false, message: 'This hub cannot remember approvals yet. Approve once instead.' };
    if (a.plan_sha256 && opts.plan_sha256 !== a.plan_sha256)
      return { ok: false, message: `${actionTitle(a)} changed since you opened it. Nothing was approved; check the new version.` };
    return { ok: true, opts: opts as ApproveOptions & { remember: NonNullable<ApproveOptions['remember']> } };
  } catch (e) {
    const err = e instanceof ApiError ? e : new ApiError(0, 'unknown', String(e));
    if (err.reason === 'remember_refused' || err.reason === 'mode_ignores_rules') return { ok: false, message: err.message };
    return { ok: false, message: `Could not ask the hub for a rule: ${err.message}. Nothing was approved.` };
  }
}

/** Whether this phone's approval key will sign this rule: the hub allows it and the key is in secure hardware. */
export function keyMayRemember(opts: Pick<ApproveOptions, 'remember' | 'device_payload'>, ctx: Pick<StepUp, 'approvalKey'>, keyInHardware: boolean): boolean {
  return !!opts.remember?.phone_key.allowed && !!opts.device_payload && !!ctx.approvalKey && keyInHardware;
}

/**
 * "Approve and remember", step 2: approve this request and make the rule shown, with one key proof over the same
 * challenge. The approval key signs the rule's hash and the summary's hash inside the biometric prompt when the hub
 * allows it (a dated read-only rule, D-028); otherwise the passkey signs. If the hub refuses the key before using the
 * challenge, the passkey signs the same challenge, so the rule approved is still the one on screen.
 */
export async function approveAndRemember(
  api: OneMindApi, a: Action, opts: ApproveOptions & { remember: NonNullable<ApproveOptions['remember']> }, ctx: StepUp, keyInHardware: boolean,
): Promise<DecideResult & { usedKey?: boolean }> {
  const title = actionTitle(a);
  const base: ApproveBody = { ...(opts.plan_sha256 ? { plan_sha256: opts.plan_sha256 } : {}), remember: { rule: opts.remember.rule } };
  const withPasskey = async () => api.approve(a.id, { ...base, webauthn: await sign(a, ctx, opts) });
  try {
    let usedKey = keyMayRemember(opts, ctx, keyInHardware);
    let updated: Action;
    if (ctx.password !== undefined && opts.password_available && !usedKey) {
      // D-046 password_bootstrap: opts came from approve-options with method "password" (rememberOffer).
      updated = await api.approve(a.id, { ...base, password: { challenge: opts.challenge, password: ctx.password } });
      const rule = updated.remembered_policy ? ' The rule is saved; you can end it under Settings > Permissions.' : '';
      return { ok: true, usedKey: false, action: updated, message: `Approved and remembered with your password: ${title}.${rule}` };
    }
    if (usedKey) {
      const prompt = { title: `Approve and remember: ${title}`, subtitle: opts.remember.summary.slice(0, 200) };
      try {
        updated = await api.approve(a.id, { ...base, device_signature: await ctx.approvalKey!.sign(a, opts, prompt) });
      } catch (e) {
        if (!(e instanceof ApiError && e.code === 'unauthenticated' && e.reason === 'step_up_required')) throw e;
        usedKey = false;
        updated = await withPasskey();
      }
    } else updated = await withPasskey();
    const how = usedKey ? " with this phone's approval key" : ' with your passkey';
    const rule = updated.remembered_policy ? ' The rule is saved; you can end it under Settings > Permissions.' : '';
    return { ok: true, usedKey, action: updated, message: `Approved and remembered${how}: ${title}.${rule}` };
  } catch (e) {
    if (e instanceof ApiError && e.reason === 'rule_changed')
      return { ok: false, message: 'The rule changed after it was shown. Nothing was approved or remembered; try again.', forbidden: false, code: e.code, reason: e.reason };
    return explain(e, title, 'approve', ctx);
  }
}

/**
 * Which fresh biometric check an approval needs before it is sent (lock/deepAction.ts), or undefined when the
 * approval already asks inside the system biometric prompt (the hardware approval key signs only after one).
 * A physical action always gets the strict check, even with the key, because a person must be present.
 * Denying never asks.
 */
export function deepCheckFor(a: Pick<Action, 'approval'>, signedByKey: boolean): 'physical' | 'approve' | undefined {
  if (typeof a.approval === 'object' && a.approval?.physical === true) return 'physical';
  return signedByKey ? undefined : 'approve';
}
