// SPDX-License-Identifier: Apache-2.0
// Locked out of your account: the recovery steps a person with NO session takes (design 25e, D-028). It is mounted on the
// sign-in page, because nobody here is signed in, and it follows the gateway's flow exactly:
//   1. start (POST /v1/auth/recovery): "contact" needs only your username; "remote" needs your password AND your
//      authenticator code (a password alone never starts one). Every owner and recovery contact is told.
//   2. the gateway answers ONCE with a request key (omr_...). That key reaches only this one recovery's routes. It is held
//      in this browser (localStorage, like the CLI keeps it in a 0600 file) until the recovery ends, so the wait of hours or
//      days survives a closed tab; it is never shown, never put in a URL, and is removed when the recovery completes, is
//      cancelled, expires or the gateway stops accepting it.
//   3. contact path: your contact confirms on their phone (you read them the number shown here, or type the 8-digit code they
//      read to you: GET status, POST code). Then a wait. Remote path: just the wait (72 hours).
//   4. after the wait: remote enrols a new passkey; contact proves your CURRENT password and then sets a new password or enrols
//      a passkey (POST complete/options, POST complete). Completion signs you in.
// Anyone who sees an unexpected recovery can cancel it from here with the same key, or from a signed-in owner session. The CLI
// twin is `onemind recovery`. Nothing here loosens a check: the gateway enforces every wait, code and proof.
import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react';
import { Button } from '@onemind/ui';
import type { components } from '@onemind/sdk';
import { ApiError } from '../api/types';
import { useGateway, viaSdk } from '../lib/gateway';
import { createPasskey, webauthnSupported } from '../lib/webauthn';
import { TextField } from './parts';

type View = components['schemas']['StarterView'];
type Started = components['schemas']['Started'];

const STORE = 'onemind.recovery';
interface Saved { id: string; token: string; path: 'contact' | 'remote' }
function load(): Saved | undefined {
  try {
    const v = JSON.parse(window.localStorage.getItem(STORE) ?? 'null') as Saved | null;
    return v && typeof v.id === 'string' && typeof v.token === 'string' && (v.path === 'contact' || v.path === 'remote') ? v : undefined;
  } catch { return undefined; }
}
/** True while this browser holds a recovery in progress, so the sign-in page can open straight onto it. */
export function hasOpenRecovery(): boolean { return load() !== undefined; }
function save(v: Saved) { try { window.localStorage.setItem(STORE, JSON.stringify(v)); } catch { /* the page still works until it is closed */ } }
function forget() { try { window.localStorage.removeItem(STORE); } catch { /* nothing kept */ } }

/** The gateway's refusals in words a locked-out person can act on. */
export function recoveryError(e: unknown): string {
  if (e instanceof ApiError) {
    if (e.status === 429) return 'Too many tries. Wait a few minutes, then try again.';
    switch (e.reason) {
      case 'owner_proof_required': return 'That current password is not right. Nothing was changed.';
      case 'weak_password': return 'The new password must be at least 12 characters long.';
      case 'password_not_allowed': return 'A remote recovery only adds a new passkey; your password stays as it is.';
      case 'assertion_invalid': return 'The passkey could not be checked. Ask for a new one and try again.';
      case 'account_disabled': return 'This account is switched off. Ask another owner of the box for help.';
      case 'account_changed': return 'The account changed while you were recovering it, so this recovery stopped. Start again if you still need to.';
      case 'contact_ended': return 'The contact who confirmed it no longer counts. Start again.';
      default: break;
    }
    if (e.status === 401) return 'The box did not accept that. Check what you typed and try again.';
    if (e.code === 'network' || e.status === 0) return 'The box did not answer. Nothing was changed; try again.';
    return e.message;
  }
  return e instanceof Error ? e.message : String(e);
}

export function RecoverLockedOut({ onBack, onSession }: { onBack: () => void; onSession: (accessToken: string) => Promise<void> | void }) {
  const [saved, setSaved] = useState<Saved | undefined>(load);
  const [ended, setEnded] = useState<string>();
  const end = (message: string) => { forget(); setSaved(undefined); setEnded(message); };
  return <>
    <h1>Recover your account</h1>
    {saved
      ? <Progress key={saved.id} saved={saved} onEnded={end} onSession={onSession} />
      : <Start ended={ended} onStarted={(s) => { setEnded(undefined); save(s); setSaved(s); }} />}
    <Button variant="ghost" onClick={onBack}>Back to sign in</Button>
  </>;
}

function Start({ ended, onStarted }: { ended: string | undefined; onStarted: (s: Saved) => void }) {
  const sdk = useGateway(''); // the hub only: a locked-out person never sends a saved key
  const [path, setPath] = useState<'contact' | 'remote'>('contact');
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [totp, setTotp] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const ready = username.trim() !== '' && (path === 'contact' || (password !== '' && /^\d{6}$/.test(totp.trim())));
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!ready || busy) return;
    setBusy(true); setError('');
    try {
      const body = path === 'contact' ? { path, username: username.trim() } : { path, username: username.trim(), password, totp: totp.trim() };
      const r = await viaSdk(() => sdk.call<Started>({ method: 'POST', path: '/v1/auth/recovery', body: body satisfies components['schemas']['RecoveryStartBody'] }));
      const token = r.one_time?.request_token;
      if (!r.id || !token) throw new Error('The box sent back a reply this page does not understand.');
      setPassword(''); setTotp('');
      onStarted({ id: r.id, token, path });
    } catch (err) { setError(recoveryError(err)); }
    finally { setBusy(false); }
  };
  return <>
    {ended && <p role="status" className="om-note">{ended}</p>}
    <p className="om-hint">Use this only if you cannot sign in at all. Starting a recovery tells every owner and recovery contact of this box, and there is always a wait before you can finish.</p>
    <form className="dash-signin-form" onSubmit={(e) => void submit(e)} aria-label="Start a recovery">
      <fieldset>
        <legend>How will you prove it is you?</legend>
        <label><input type="radio" name="recovery-path" checked={path === 'contact'} onChange={() => setPath('contact')} /> A recovery contact confirms it is me</label>
        <label><input type="radio" name="recovery-path" checked={path === 'remote'} onChange={() => setPath('remote')} /> I have no contact: my password and authenticator code, then a 72-hour wait</label>
      </fieldset>
      <TextField id="rec-user" label="Your username" value={username} autoComplete="username" onChange={setUsername} />
      {path === 'remote' && <>
        <TextField id="rec-pass" label="Your password" type="password" autoComplete="current-password" value={password} onChange={setPassword} />
        <TextField id="rec-totp" label="Your authenticator code (6 digits)" autoComplete="one-time-code" value={totp} onChange={setTotp} />
        <p className="om-hint">A password alone never starts a recovery.</p>
      </>}
      <Button type="submit" variant="primary" disabled={!ready || busy}>{busy ? 'Starting…' : 'Start recovery'}</Button>
    </form>
    {error && <p role="alert" className="om-note om-tone-bad">{error}</p>}
  </>;
}

const SAY: Record<string, string> = { awaiting_contact: 'Waiting for your contact to confirm', waiting: 'Confirmed: waiting out the safety delay', completed: 'Finished', cancelled: 'Cancelled', expired: 'Expired', failed: 'Stopped' };

function Progress({ saved, onEnded, onSession }: { saved: Saved; onEnded: (message: string) => void; onSession: (accessToken: string) => Promise<void> | void }) {
  const sdk = useGateway(saved.token);
  const [view, setView] = useState<View>();
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [code, setCode] = useState('');
  const [now, setNow] = useState(Date.now());
  const endRef = useRef(onEnded);
  endRef.current = onEnded;
  const refresh = useCallback(async () => {
    try {
      const v = await viaSdk(() => sdk.call<View>({ method: 'GET', path: `/v1/auth/recovery/requests/${encodeURIComponent(saved.id)}` }));
      setView(v); setError('');
      if (['completed', 'cancelled', 'expired', 'failed'].includes(v.state)) endRef.current(v.state === 'cancelled' ? 'This recovery was cancelled.' : v.state === 'completed' ? 'This recovery is finished.' : 'This recovery ended. Start again if you still need to.');
    } catch (e) {
      // The gateway no longer accepts this key (ended, expired or never valid): drop it rather than keep it.
      if (e instanceof ApiError && (e.status === 401 || e.status === 404)) endRef.current('This recovery is no longer open. Start again if you still need to.');
      else setError(recoveryError(e));
    }
  }, [sdk, saved.id]);
  useEffect(() => {
    void refresh();
    const poll = window.setInterval(() => void refresh(), 15_000);
    const tick = window.setInterval(() => setNow(Date.now()), 30_000);
    return () => { window.clearInterval(poll); window.clearInterval(tick); };
  }, [refresh]);
  const act = async (job: () => Promise<void>) => {
    setBusy(true); setError('');
    try { await job(); } catch (e) { setError(recoveryError(e)); } finally { setBusy(false); }
  };
  const sendCode = (e: FormEvent) => {
    e.preventDefault();
    void act(async () => {
      await viaSdk(() => sdk.call<View>({ method: 'POST', path: `/v1/auth/recovery/requests/${encodeURIComponent(saved.id)}/code`, body: { code: code.trim() } satisfies components['schemas']['onemind_core__routers__recovery__CodeBody'] }));
      setCode(''); await refresh();
    });
  };
  const cancel = () => void act(async () => {
    await viaSdk(() => sdk.call<View>({ method: 'POST', path: `/v1/auth/recovery/requests/${encodeURIComponent(saved.id)}/cancel` }));
    onEnded('This recovery was cancelled. Every owner and contact is told.');
  });
  if (!view) return <p role="status">Checking on your recovery…{error && <span className="om-tone-bad"> {error}</span>}</p>;
  const notBefore = view.not_before ? Date.parse(view.not_before) : undefined;
  const open = view.state === 'waiting' && (notBefore === undefined || now >= notBefore);
  return <>
    <p role="status"><strong>{SAY[view.state] ?? view.state}</strong></p>
    <p className="om-hint">Every owner and recovery contact of this box was told. If this was not you, or you changed your mind, cancel it below.</p>
    {view.state === 'awaiting_contact' && <>
      <p>Ask your recovery contact to open their OneMind app and confirm. They will see three numbers and must pick this one:</p>
      {view.matching_number && <p className="dash-bignumber" aria-label="Number your contact must pick"><strong>{view.matching_number}</strong></p>}
      {view.request_code && <p className="om-hint">If their app cannot reach the box, read them this code so they can confirm another way: <strong>{view.request_code}</strong></p>}
      <form className="dash-signin-form" onSubmit={sendCode} aria-label="Type your contact's code">
        <TextField id="rec-code" label="The 8-digit code your contact read to you" autoComplete="one-time-code" value={code} onChange={setCode} />
        <Button type="submit" disabled={busy || !/^\d{8}$/.test(code.trim())}>Send code</Button>
      </form>
    </>}
    {view.state === 'waiting' && <p>{view.vouch_method ? `Your contact confirmed it${view.vouch_method === 'code' ? ' with the code' : ''}. ` : ''}{notBefore !== undefined && !open
      ? `You can finish after ${new Date(notBefore).toLocaleString()}. Come back to this page then; this browser keeps your place.`
      : 'The wait is over. You can finish now.'}{view.liveness_raised ? ' The wait was lengthened because a strong key was used on your account in the last 7 days.' : ''}</p>}
    {open && <Finish key={saved.id} sdk={sdk} saved={saved} onDone={async (token) => { forget(); await onSession(token); }} />}
    {error && <p role="alert" className="om-note om-tone-bad">{error}</p>}
    <Button variant="secondary" disabled={busy} onClick={cancel}>Cancel this recovery</Button>
  </>;
}

function Finish({ sdk, saved, onDone }: { sdk: ReturnType<typeof useGateway>; saved: Saved; onDone: (accessToken: string) => Promise<void> }) {
  const [current, setCurrent] = useState('');
  const [next, setNext] = useState('');
  const [again, setAgain] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const contact = saved.path === 'contact';
  const run = async (job: () => Promise<{ access_token?: string }>) => {
    setBusy(true); setError('');
    try {
      const r = await job();
      if (!r.access_token) throw new Error('The box did not sign you in. Try again.');
      setCurrent(''); setNext(''); setAgain('');
      await onDone(r.access_token);
    } catch (e) { setError(recoveryError(e)); setBusy(false); }
  };
  const withPassword = (e: FormEvent) => {
    e.preventDefault();
    void run(() => viaSdk(() => sdk.call<{ access_token?: string }>({ method: 'POST', path: `/v1/auth/recovery/requests/${encodeURIComponent(saved.id)}/complete`, body: { current_password: current, new_password: next, client: 'app' } satisfies components['schemas']['CompleteBody'] })));
  };
  const withPasskey = () => void run(async () => {
    const options = await viaSdk(() => sdk.call<{ publicKey: Record<string, unknown> }>({ method: 'POST', path: `/v1/auth/recovery/requests/${encodeURIComponent(saved.id)}/complete/options` }));
    const credential = await createPasskey(options.publicKey);
    return viaSdk(() => sdk.call<{ access_token?: string }>({ method: 'POST', path: `/v1/auth/recovery/requests/${encodeURIComponent(saved.id)}/complete`, body: { credential, label: 'Recovered passkey', client: 'app', ...(contact ? { current_password: current } : {}) } satisfies components['schemas']['CompleteBody'] }));
  });
  const passkeyOk = webauthnSupported();
  const mismatch = again !== '' && next !== again;
  const passwordReady = current !== '' && [...next].length >= 12 && next === again;
  return <section aria-label="Finish recovering">
    <h2>Finish</h2>
    {contact ? <>
      <p>Prove it is you with your current password, then choose how you will sign in from now on.</p>
      <form className="dash-signin-form" onSubmit={withPassword} aria-label="Set a new password">
        <TextField id="fin-current" label="Your current password" type="password" autoComplete="current-password" value={current} onChange={setCurrent} />
        <TextField id="fin-new" label="A new password (at least 12 characters)" type="password" autoComplete="new-password" value={next} onChange={setNext} />
        <TextField id="fin-again" label="The new password again" type="password" autoComplete="new-password" value={again} onChange={setAgain} />
        {mismatch && <p className="om-hint om-tone-bad">The two new passwords are not the same.</p>}
        <Button type="submit" variant="primary" disabled={busy || !passwordReady}>{busy ? 'Finishing…' : 'Set the new password and sign in'}</Button>
      </form>
      {passkeyOk && <Button variant="secondary" disabled={busy || current === ''} onClick={withPasskey}>Add a passkey instead and sign in</Button>}
    </> : <>
      <p>A remote recovery adds a new passkey to your account; your password stays as it is.</p>
      {passkeyOk
        ? <Button variant="primary" disabled={busy} onClick={withPasskey}>{busy ? 'Finishing…' : 'Add a new passkey and sign in'}</Button>
        : <p role="alert" className="om-note om-tone-bad">This browser cannot create a passkey. Open this page in a browser or on a device that can, and finish there.</p>}
    </>}
    {error && <p role="alert" className="om-note om-tone-bad">{error}</p>}
  </section>;
}
