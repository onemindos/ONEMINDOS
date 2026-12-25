// SPDX-License-Identifier: Apache-2.0
// Approving, end to end (contract §12.4): ask the gateway for a challenge bound to this action and
// its plan, check the plan is the one the owner read, and carry the requested proof and any
// sealed install inputs. The gateway decides which proof is sufficient (D-034).
import type { StepUpVerification } from '@onemind/sdk';
import type { ApproveOptions, OneMindApi } from '../api/client';
import { ApiError, type Action, type ApproveBody } from '../api/types';
import { getPasskey, webauthnSupported } from './webauthn';
import { askBoxCode } from './boxcode';
import { MAX_RETRY_AFTER_S } from './rateLimit';
import { askApprovalPassword, chooseVerification } from './verification';

/** ApiError.reason when the gateway asked for a passkey and the browser did not produce one (none, cancelled, or no tap). */
export const PASSKEY_NOT_USED = 'passkey_not_used';

/** ApiError.reason when the gateway needs a passkey and this browser has no WebAuthn (an insecure page such as plain http, or an old browser). */
export const PASSKEY_UNAVAILABLE = 'passkey_unavailable';

export interface ApproveOpts {
  /** The owner has a passkey (GET /v1/me step_up.passkeys_active): sign every approval (F-2). */
  passkey?: boolean;
  /** A prior request has already shown this approval needs fresh proof. */
  forceProof?: boolean;
  /** The secrets form, already sealed in the browser (never a plain value). */
  sealed?: ApproveBody['sealed'];
  /** #173: the app id the owner typed to accept a licence that is not green (blocked or unknown). */
  acceptLicence?: string;
  /** Alpha item 9: the app id the owner typed to install a preloaded app with the scan its OS release shipped. */
  acceptScan?: string;
  /** The fingerprint rendered on the selected approval card. */
  planSha256?: string;
  /** The Approvals screen can retry a short, explicit gateway pace refusal while the decision is open. */
  retryOnPace?: { signal: AbortSignal; onWait(seconds: number): void };
  /** Hold-to-approve: the measured hold, and the plan fingerprint the owner read (absent when the action has no plan). */
  hold?: { ms: number; plan?: string };
  /** Test seam; defaults to the browser's WebAuthn. */
  sign?: (publicKey: Record<string, unknown>) => Promise<Record<string, unknown>>;
  /** Test seam; defaults to the dialog asking for the code the box's own screen shows (N-1 b). */
  boxCode?: (what: string) => Promise<string>;
  verification?: StepUpVerification;
  /** Test seam; defaults to the dialog asking for the account password (D-045: password-only approvals for now). */
  password?: (request: Parameters<StepUpVerification>[0]) => Promise<string>;
}

/** The level a verification_level_unmet refusal names (D-028), L2 when it names none. */
export function levelOf(e: unknown): 'L2' | 'L3' | undefined {
  if (!(e instanceof ApiError) || e.reason !== 'verification_level_unmet') return undefined;
  return /\bL3\b/.test(e.message) ? 'L3' : 'L2';
}

/** approve-options' 409 verification_level_unmet in plain words: which key is missing and where to add it. */
export function plainLevelError(e: unknown): unknown {
  const level = levelOf(e);
  if (!level) return e;
  const what = level === 'L3' ? 'a biometric-only key (L3)' : 'your proven key (L2): a security key that proves its make and model';
  return new ApiError(409, 'conflict', `This approval needs ${what}. None of your sign-in keys is one yet. Add one under Settings > Security > Sign-in keys, then approve again.`, 'verification_level_unmet');
}

type ApprovalApi<Result> = Pick<OneMindApi, 'approveOptions'> & { approve(id: string, body?: ApproveBody): Promise<Result> };

type Rule = Pick<ApproveOptions, 'required_level' | 'box_available' | 'password_totp_available' | 'password_available'>;

function approvalRule(error: unknown): Rule | undefined {
  if (!(error instanceof ApiError)) return undefined;
  for (const detail of error.details ?? []) {
    if (!detail || typeof detail !== 'object' || !('approval_verification' in detail)) continue;
    const rule = detail.approval_verification;
    if (!rule || typeof rule !== 'object' || !('required_level' in rule) || typeof rule.required_level !== 'string') continue;
    if (!['L0', 'L1', 'L2', 'L3'].includes(rule.required_level)) continue;
    return {
      required_level: rule.required_level as Rule['required_level'],
      box_available: 'box_available' in rule && rule.box_available === true,
      password_totp_available: 'password_totp_available' in rule && rule.password_totp_available === true,
      password_available: 'password_available' in rule && rule.password_available === true,
    };
  }
}

/** Design 25b (data-first recovery): types that only reach the owner's own data. The gateway approves them with the
 * everyday sign-in of the person who asked for them, even when a passkey is registered, so an owner who lost every
 * passkey is not sent to a passkey prompt they cannot answer. Anyone else's approval still needs the usual proof: the
 * page then asks for it when the gateway says so (step_up_required below). */
export const DATA_ACCESS_TYPES: ReadonlySet<string> = new Set(['backup.restore.copy']);

export async function approveWithStepUp<Result>(api: ApprovalApi<Result>, action: Pick<Action, 'id' | 'plan_sha256'> & { type?: string }, opts: ApproveOpts = {}): Promise<Result> {
  const pace = opts.retryOnPace;
  let retried = false;
  async function send<T>(request: () => Promise<T>): Promise<T> {
    pace?.signal.throwIfAborted();
    try {
      return await request();
    } catch (error) {
      // The gateway's pace guard refuses before the approval route receives the request or uses its proof.
      if (!pace || retried || !(error instanceof ApiError) || error.status !== 429
        || error.code !== 'rate_limited' || error.reason !== 'rate') throw error;
      const seconds = error.retryAfterS;
      if (seconds === undefined || !Number.isSafeInteger(seconds) || seconds < 1 || seconds > MAX_RETRY_AFTER_S) throw error;
      pace.signal.throwIfAborted();
      retried = true;
      pace.onWait(seconds);
      pace.signal.throwIfAborted();
      await new Promise<void>((resolve) => {
        const finish = () => {
          clearTimeout(timer);
          pace.signal.removeEventListener('abort', finish);
          resolve();
        };
        const timer = setTimeout(finish, seconds * 1000);
        pace.signal.addEventListener('abort', finish, { once: true });
      });
      pace.signal.throwIfAborted();
      return request();
    }
  }
  const submit = (body?: ApproveBody) => send(() => api.approve(action.id, body));
  const reviewed = opts.planSha256 ?? action.plan_sha256;
  const extra: ApproveBody = { ...(opts.sealed ? { sealed: opts.sealed } : {}), ...(opts.acceptLicence ? { accept_licence: opts.acceptLicence } : {}),
    ...(opts.acceptScan ? { accept_scan: opts.acceptScan } : {}),
    ...(opts.planSha256 ? { plan_sha256: opts.planSha256 } : {}),
    ...(opts.hold ? { hold_ms: opts.hold.ms } : {}) };
  // The hold is bound to the plan only when the action has one; many destructive actions have none.
  if (opts.hold && reviewed && reviewed !== opts.hold.plan)
    throw new ApiError(409, 'stale_precondition', 'Review the current plan before approving.', 'plan_changed');
  if (opts.hold && !api.approveOptions)
    throw new ApiError(400, 'unknown', 'Passkey approval is not available on this client.', 'approve_options_unavailable');
  if (!api.approveOptions) {
    // No approve-options on this client: still name the plan the owner read (G-03).
    const body: ApproveBody = { ...extra, ...(reviewed ? { plan_sha256: reviewed } : {}) };
    return submit(Object.keys(body).length ? body : undefined);
  }
  const approveOptions = api.approveOptions.bind(api);
  const options: typeof approveOptions = (id, body) => send(() => approveOptions(id, body));
  const sign = async (publicKey: ApproveOptions['publicKey']) => {
    try { return await (opts.sign ?? getPasskey)(publicKey); }
    catch (e) {
      // Only a cancel, a timeout or no tap (the browser's NotAllowedError) is "not used": the owner can try again.
      // Anything else (wrong host for the RP ID, bad options, no WebAuthn) passes through with its own message.
      // Duck-typed: a DOMException is not always an `instanceof Error` across realms.
      // With no WebAuthn (plain http, old browser) there is no navigator.credentials and signing dies with a TypeError:
      // say that in words instead of showing the raw error.
      if (!opts.sign && !webauthnSupported())
        throw new ApiError(401, 'unauthenticated', 'This browser cannot use a passkey.', PASSKEY_UNAVAILABLE);
      const err = e as { name?: unknown; message?: unknown } | null;
      if (err && err.name === 'NotAllowedError') throw new ApiError(401, 'unauthenticated', typeof err.message === 'string' && err.message ? err.message : 'Your passkey was not used.', PASSKEY_NOT_USED);
      throw e;
    }
  };
  const checkedBody = (challenge: ApproveOptions): ApproveBody => {
    if (reviewed && challenge.plan_sha256 !== reviewed) {
      throw new ApiError(409, 'stale_precondition', 'The plan changed since you opened this request. Review it again before approving.', 'plan_changed');
    }
    const fingerprint = reviewed ?? challenge.plan_sha256;
    return { ...extra, ...(fingerprint ? { plan_sha256: fingerprint } : {}) };
  };
  const proof = async (rule: Rule, initial?: ApproveOptions, refusal?: unknown) => {
    const request = { op: `approve ${action.id}`, target: action.id, body: extra,
      required_level: rule.required_level ?? 'L1', box: rule.box_available ? 'alt' as const : null };
    if (rule.password_available) {
      // D-045: no passkey or authenticator on the account, an L1 tier, at home: the password, typed for this approval.
      const password = await (opts.password ?? askApprovalPassword)(request);
      const challenge = await options(action.id, { method: 'password' });
      const body = checkedBody(challenge);
      body.password = { challenge: challenge.challenge, password };
      return submit(body);
    }
    const selected = opts.verification ? await opts.verification(request)
      : rule.password_totp_available || rule.box_available ? await chooseVerification(request, !!rule.password_totp_available)
        : { method: 'passkey' as const };
    if (!initial && selected.method === 'passkey' && !selected.atBox) throw plainLevelError(refusal);
    const challenge = selected.method === 'password+totp' || selected.atBox || !initial
      ? await options(action.id, { method: selected.method, ...(selected.atBox ? { at_box: true } : {}) }) : initial;
    const body = checkedBody(challenge);
    if (challenge.box_code_required) body.box_code = await (opts.boxCode ?? askBoxCode)(`approve ${action.id}`);
    if (selected.method === 'password+totp') body.password_totp = { challenge: challenge.challenge, password: selected.password, totp: selected.totp };
    else body.webauthn = await sign(challenge.publicKey);
    return submit(body);
  };
  let challenge: ApproveOptions;
  try { challenge = await options(action.id); }
  catch (error) {
    const rule = approvalRule(error);
    if (rule && (rule.password_totp_available || rule.box_available || rule.password_available)) return proof(rule, undefined, error);
    throw plainLevelError(error);
  }
  const body = checkedBody(challenge);
  const dataAccess = !!action.type && DATA_ACCESS_TYPES.has(action.type);
  if (opts.forceProof || (opts.passkey && !dataAccess && challenge.password_totp_available === undefined) || challenge.box_code_required) return proof(challenge, challenge);
  try {
    return await submit(body);
  } catch (e) {
    if (e instanceof ApiError && e.code === 'unauthenticated' && e.reason === 'step_up_required') return proof(approvalRule(e) ?? challenge, challenge);
    throw e;
  }
}
