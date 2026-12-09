// SPDX-License-Identifier: Apache-2.0
// "Approve and remember" (gateway permissions design §3.6.1, fix 4; PR 12 on the gateway).
//
// 1. The person picks a lifetime (30 days preselected, 90, 180 or Forever), "end if unused for 14 days"
//    (on), a daily limit, how they are told about uses, and which of this request's details may differ.
//    Those unticked details are sent as explicit open keys (`open`, F-25): every other detail stays pinned to
//    this request's value, and a request carrying a detail this one did not have is never covered.
// 2. POST /v1/actions/{id}/approve-options with those choices: the gateway builds the narrowest rule,
//    binds its hash into the passkey challenge and writes the summary shown here (never this page's text).
// 3. The passkey signs (a rule that is not read-only needs the proven key, L2, and during the box's grace
//    period the code on the box's screen); POST /v1/actions/{id}/approve sends the assertion with the rule exactly as the
//    gateway returned it. A changed rule is refused (rule_changed), and so is remembering without a passkey.
// The gateway also refuses what may not be remembered (physical, tainted, above write, hard-floor items,
// a requester on Locked or Always ask, anything needing a proven key it cannot check yet) and says why.
import { useState } from 'react';
import { Button, Dialog, type ActionSummary } from '@onemind/ui';
import { type components } from '@onemind/sdk';
import { useGateway } from '../../lib/gateway';
import { plainLevelError } from '../../lib/approve';
import { askBoxCode } from '../../lib/boxcode';
import { asApiError, explain, read } from '../../lib/permissions';
import { useSignedIn } from '../../session';
import { getPasskey, webauthnSupported } from '../../lib/webauthn';
import { askApprovalPassword } from '../../lib/verification';

type Choice = components['schemas']['RememberChoice'];
type Challenge = components['schemas']['ApprovalChallenge'];
type ApproveBody = components['schemas']['onemind_core__routers__actions__ApproveBody'];
interface Bound { rule: Record<string, unknown>; summary: string; required_level?: string }

/** The SDK's error as the dashboard's ApiError, which plainLevelError reads. */
const asApi = asApiError;

/** D-046: the hub said this owner may confirm with the password alone (approval_verification.password_available). */
function passwordOffered(e: unknown): boolean {
  return (asApi(e).details ?? []).some((d) => {
    if (!d || typeof d !== 'object' || !('approval_verification' in d)) return false;
    const v = (d as { approval_verification?: { password_available?: unknown } }).approval_verification;
    return v?.password_available === true;
  });
}

const LIFETIMES: Array<[NonNullable<Choice['lifetime']>, string]> = [['30d', '30 days'], ['90d', '90 days'], ['180d', '180 days'], ['forever', 'Forever']];
const MAX_PER_DAY = 1000; // the gateway answers 422 above this
/** The daily limit typed so far, as a number the gateway takes (1 to 1000). */
const perDayOf = (text: string) => Math.min(MAX_PER_DAY, Math.max(1, Math.round(Number(text)) || 1));
const NOTICES: Array<[NonNullable<Choice['notify_after']>, string]> = [['digest', 'In my daily summary'], ['each', 'Every time'], ['silent', 'Never (read-only requests only)']];

export function RememberSheet({ action, onClose, onDone, sign = getPasskey }: {
  action: ActionSummary; onClose: () => void; onDone: (policyId?: string) => void;
  /** Test seam; the browser's WebAuthn by default. */ sign?: (publicKey: Record<string, unknown>) => Promise<Record<string, unknown>>;
}) {
  // A plain client: the signed assertion is single use and this sheet answers its own step-up (the passkey it
  // shows), so the shared client's in-place step-up must never run a second ceremony or resend an approve.
  const { token } = useSignedIn();
  const sdk = useGateway(token);  // the shared client: step-up, verification and box-code handlers (noOwnClient.test)
  const [choice, setChoice] = useState<Choice>({ lifetime: '30d', lapse_unused: true, per_day: 10, notify_after: 'digest', open: [] });
  const [perDay, setPerDay] = useState('10'); // as typed: clamped on blur and when sent, never per keystroke
  const [challenge, setChallenge] = useState<Challenge>();
  // D-046 password_bootstrap: an owner with no passkey or authenticator yet confirms the rule with the password.
  const [withPassword, setWithPassword] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  const params = Object.keys(action.params ?? {}).sort();
  const pick = (next: Partial<Choice>) => {
    setChoice({ ...choice, ...next });
    setChallenge(undefined); // a changed rule needs a new challenge: the passkey signs exactly what is shown
    setError(undefined);
  };
  const path = `/v1/actions/${encodeURIComponent(action.id)}`;
  const preview = async () => {
    const remember = { ...choice, per_day: perDayOf(perDay) };
    setChoice(remember);
    setPerDay(String(remember.per_day));
    setBusy(true);
    setError(undefined);
    const ask = (method?: 'password') => read(sdk.call<Challenge>({ method: 'POST', path: `${path}/approve-options`,
      body: { remember, ...(method ? { method } : {}) } }));
    try {
      let first: Challenge | undefined;
      try { first = await ask(); }
      catch (e) { if (!passwordOffered(e)) throw e; }
      const usePassword = !first || first.password_available === true;
      setWithPassword(usePassword);
      setChallenge(usePassword ? await ask('password') : first);
    } catch (e) {
      setError(explain(plainLevelError(asApi(e))));
    } finally {
      setBusy(false);
    }
  };
  const bound = challenge?.remember as Bound | null | undefined;
  const approve = async () => {
    if (!challenge || !bound) return;
    setBusy(true);
    setError(undefined);
    try {
      const boxCode = challenge.box_code_required ? await askBoxCode(`approve and remember ${action.type}`) : undefined;
      const proof: Pick<ApproveBody, 'webauthn' | 'password'> = withPassword
        ? { password: { challenge: challenge.challenge, password: await askApprovalPassword({ op: `approve ${action.id}`, target: action.id, body: {}, required_level: challenge.required_level ?? 'L1', box: null }) } }
        : { webauthn: await sign(challenge.publicKey) };
      const body: ApproveBody = { ...proof, remember: { rule: bound.rule }, ...(boxCode ? { box_code: boxCode } : {}), ...(challenge.plan_sha256 ? { plan_sha256: challenge.plan_sha256 } : {}) };
      // Never retried: a consumed passkey assertion is single use.
      const out = await read(sdk.call<{ remembered_policy?: string }>({ method: 'POST', path: `${path}/approve`, body, retry: false }));
      onDone(out?.remembered_policy);
    } catch (e) {
      setError(explain(e));
      setChallenge(undefined);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog open role="alertdialog" size="lg" title="Approve and remember" onClose={() => (busy ? undefined : onClose())}
      description="Approve this request and let requests like it go through without asking, within the limits you set. You can see and revoke the rule under Settings, Permissions, Rules."
      actions={<>
        <Button onClick={onClose} disabled={busy}>Cancel</Button>
        {bound
          ? <Button variant="primary" busy={busy} onClick={() => void approve()}>{withPassword ? 'Approve and remember with password' : 'Approve and remember with passkey'}</Button>
          : <Button variant="primary" busy={busy} onClick={() => void preview()}>Show the rule</Button>}
      </>}>
      {!webauthnSupported() && !withPassword && <p className="om-note om-tone-warn" role="status">This needs your passkey, and this browser cannot use one.</p>}
      <fieldset>
        <legend>How long</legend>
        {LIFETIMES.map(([v, label]) => (
          <label key={v}><input type="radio" name="remember-life" checked={choice.lifetime === v} onChange={() => pick({ lifetime: v })} /> {label}</label>
        ))}
      </fieldset>
      {choice.lifetime === 'forever' && (
        <p className="om-note om-tone-warn">This rule never ends by itself. You can see it under Rules and end it with one tap. OneMind reminds you about it every 90 days.</p>
      )}
      <label><input type="checkbox" checked={choice.lapse_unused ?? true} onChange={(e) => pick({ lapse_unused: e.target.checked })} /> End if unused for 14 days</label>
      <label>At most this many a day (1 to {MAX_PER_DAY})
        <input type="number" inputMode="numeric" min={1} max={MAX_PER_DAY} value={perDay}
          onChange={(e) => { setPerDay(e.target.value); pick({}); }}
          onBlur={() => { const n = perDayOf(perDay); setPerDay(String(n)); pick({ per_day: n }); }} />
      </label>
      <label>Tell me when it is used
        <select value={choice.notify_after ?? 'digest'} onChange={(e) => pick({ notify_after: e.target.value as Choice['notify_after'] })}>
          {NOTICES.map(([v, label]) => <option key={v} value={v}>{label}</option>)}
        </select>
      </label>
      {params.length > 0 && (
        <fieldset>
          <legend>Only for these details (untick one to allow any value; a request with other details always asks you)</legend>
          {params.map((k) => (
            <label key={k}>
              <input type="checkbox" checked={!(choice.open ?? []).includes(k)}
                onChange={(e) => pick({ open: e.target.checked ? (choice.open ?? []).filter((x) => x !== k) : [...(choice.open ?? []), k].sort() })} />{' '}
              {k} = {String(action.params[k])}
            </label>
          ))}
        </fieldset>
      )}
      {bound && (
        <section aria-label="The rule your passkey will sign" className="om-note om-tone-info">
          <p><strong>The rule:</strong> {bound.summary}</p>
          <p className="om-hint">Written by your box from the rule itself. Your passkey signs exactly this rule; if anything changes you will be asked again.</p>
          {(bound.required_level ?? challenge?.required_level) && ['L2', 'L3'].includes(String(bound.required_level ?? challenge?.required_level)) && (
            <p className="om-note om-tone-warn">This rule loosens permissions, so it needs your proven key ({String(bound.required_level ?? challenge?.required_level)}): a security key that proves its make and model. If your key is not one, nothing is approved or saved.</p>
          )}
        </section>
      )}
      {error && <p className="om-note om-tone-bad" role="alert">{error}</p>}
    </Dialog>
  );
}
