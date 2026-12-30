// SPDX-License-Identifier: Apache-2.0
import { useCallback, useEffect, useState, type FormEvent } from 'react';
import { Button, Dialog } from '@onemind/ui';
import type { StepUpVerification } from '@onemind/sdk';
import { ApiError } from '../api/types';
import { t } from '../i18n';
import { boxCodeWhat } from './boxcode';
import { useOwnedIdentityPrompt } from './identityPrompt';
import { webauthnSupported } from './webauthn';

type Request = Parameters<StepUpVerification>[0];
type Verification = Awaited<ReturnType<StepUpVerification>>;
/** D-045 (founder, 2026-12-06): an approval confirmed with the account password alone, when the gateway offers it. */
export type PasswordVerification = { method: 'password'; password: string };
type Pending = { request: Request; signal?: AbortSignal; allowPassword: boolean; passwordOnly?: boolean; resolve: (value: Verification | PasswordVerification) => void; reject: (error: unknown) => void };
let show: ((ask: Pending) => void) | undefined;

const cancelled = () => new ApiError(400, 'unknown', 'Verification cancelled.', 'cancelled');

export async function chooseVerification(request: Request, allowPassword: boolean, signal?: AbortSignal): Promise<Verification> {
  signal?.throwIfAborted();
  // D-046 password_bootstrap: the owner has no stronger factor yet, so the hub takes the password for this change.
  if (show && request.password_available)
    return new Promise((resolve, reject) => show?.({ request, signal, allowPassword: false, passwordOnly: true, reject,
      resolve: (value) => (value.method === 'password' ? resolve({ method: 'password', password: value.password }) : resolve(value)) }));
  if (!show || request.required_level === 'L3' || (request.required_level === 'L2' && !request.box)) return { method: 'passkey' };
  return new Promise((resolve, reject) => show?.({ request, signal, allowPassword, reject,
    resolve: (value) => (value.method === 'password' ? reject(cancelled()) : resolve(value)) }));
}

export const askVerification: StepUpVerification = (request, signal) => chooseVerification(request, true, signal);

/** D-045: ask for the account password to approve (the account has no passkey or authenticator yet). */
export async function askApprovalPassword(request: Request): Promise<string> {
  if (!show) throw new ApiError(401, 'unauthenticated', 'Approving needs your password, and this page cannot ask for it. Reload and try again.', 'step_up_required');
  const value = await new Promise<Verification | PasswordVerification>((resolve, reject) => show?.({ request, allowPassword: false, passwordOnly: true, resolve, reject }));
  if (value.method !== 'password') throw cancelled();
  return value.password;
}

export function VerificationHost() {
  const [ask, setAsk] = useState<Pending>();
  const [password, setPassword] = useState('');
  const [totp, setTotp] = useState('');
  const showPrompt = useCallback((value?: Pending) => {
    setPassword('');
    setTotp('');
    setAsk(value);
  }, []);
  const { open, done: finish, dispose } = useOwnedIdentityPrompt<Verification | PasswordVerification, Pending>(showPrompt, cancelled);
  useEffect(() => {
    show = open;
    return () => { show = undefined; dispose(); };
  }, [open, dispose]);
  if (!ask) return null;
  const passkey = webauthnSupported();
  const box = ask.request.box;
  const done = (value?: Verification | PasswordVerification) => finish(ask, value);
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (ask.passwordOnly) { if (password) done({ method: 'password', password }); return; }
    if (password && /^\d{6}$/.test(totp)) done({ method: 'password+totp', password, totp, atBox: box === 'alt' });
  };
  if (ask.passwordOnly) {
    return <Dialog open onClose={() => done()} title={t('verify.title')} size="sm"
      description={t('verify.what', { what: boxCodeWhat(ask.request.op) })}
      actions={<Button variant="ghost" onClick={() => done()}>{t('common.cancel')}</Button>}>
      <form className="dash-form" onSubmit={submit}>
        <p className="om-hint">{t('verify.passwordOnly')}</p>
        <label htmlFor="verify-password">{t('signin.password')}</label>
        <input id="verify-password" type="password" autoComplete="current-password" autoFocus value={password} onChange={(e) => setPassword(e.target.value)} />
        <Button type="submit" variant="primary" disabled={!password}>{t('verify.confirmPassword')}</Button>
      </form>
    </Dialog>;
  }
  return <Dialog open onClose={() => done()} title={t('verify.title')} size="sm"
    description={t('verify.what', { what: boxCodeWhat(ask.request.op) })}
    actions={<Button variant="ghost" onClick={() => done()}>{t('common.cancel')}</Button>}>
    <div className="dash-form">
      {passkey && <div className="dash-identity-actions">
        <Button onClick={() => done({ method: 'passkey' })}>{t('signin.passkey')}</Button>
        {box === 'alt' && <Button onClick={() => done({ method: 'passkey', atBox: true })}>{t('verify.passkeyAtBox')}</Button>}
      </div>}
      {box && ask.allowPassword && <p className="om-hint">{t('verify.box')}</p>}
      {!passkey && !ask.allowPassword && <p className="om-hint">{t('account.passkeys.unsupported')}</p>}
      {box && !ask.allowPassword && <p className="om-hint">{t('verify.addAuthenticator')}</p>}
      {ask.allowPassword && <form className="dash-form" onSubmit={submit}>
        <label htmlFor="verify-password">{t('signin.password')}</label>
        <input id="verify-password" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} />
        <label htmlFor="verify-totp">{t('factors.authenticator.code')}</label>
        <input id="verify-totp" autoComplete="one-time-code" inputMode="numeric" maxLength={6} value={totp} onChange={(e) => setTotp(e.target.value)} />
        <Button type="submit" variant="primary" disabled={!password || !/^\d{6}$/.test(totp)}>{t('verify.confirm')}</Button>
      </form>}
    </div>
  </Dialog>;
}
