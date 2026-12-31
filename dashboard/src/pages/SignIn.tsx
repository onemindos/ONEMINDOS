// SPDX-License-Identifier: Apache-2.0
// The one sign-in page (WO-77): a name, a password, "Sign in". A code from the person's phone is asked for in a second
// step, and only when the hub asks for it, which it does after the password was right. Everything a person needs now and
// then (a forgotten password, an invite code, the box's certificate, an access token, first setup) is under "Need help?".
// Owner setup at the box and accepting an invite (D-034) are views of this page too.
import { useEffect, useId, useRef, useState, type FormEvent, type ReactNode, type Ref } from 'react';
import { BrandMark, Button, WallpaperSurface, wallpaperLayers } from '@onemind/ui';
import type { components } from '@onemind/sdk';
import type { WiringApi } from '../api/wiring';
import { ApiError } from '../api/types';
import type { LoginResult } from '../api/wiring';
import { brand } from '../brand.generated';
import { t } from '../i18n';
import { hubWords, toWait, unanswered } from '../lib/refusal';
import { ownerUsername, signInUsername } from '../lib/username';
import { getPasskey, webauthnSupported } from '../lib/webauthn';
import { useSession } from '../session';
import { requestNativeScreenLock, useTellLockShown } from '../shell/lock/state';
import { PasswordRecovery } from './PasswordRecovery';
import { RecoverLockedOut, hasOpenRecovery } from './RecoverLockedOut';
import { SignInHelp, type HelpView } from './SignInHelp';
import { TrustThisBox } from './TrustThisBox';

/** 'code' and 'away' are the second step: the hub took the password and wants more. */
type View = 'signin' | 'code' | 'screen-code' | 'away' | 'help' | HelpView;
/** How a person got in, when the page should offer them a passkey or an authenticator next. */
export type Arrival = 'invite' | 'boxcode';

function Field(props: { label: string; name: string; type?: string; value: string; onChange: (v: string) => void; autoComplete?: string; inputMode?: 'numeric'; maxLength?: number; describedBy?: string; invalid?: boolean }) {
  return (
    <>
      <label htmlFor={props.name}>{props.label}</label>
      <input
        id={props.name}
        name={props.name}
        type={props.type ?? 'text'}
        autoComplete={props.autoComplete}
        autoCapitalize={props.autoComplete === 'name' ? undefined : 'none'}
        spellCheck={false}
        inputMode={props.inputMode}
        maxLength={props.maxLength}
        value={props.value}
        onChange={(e) => props.onChange(e.target.value)}
        aria-invalid={props.invalid ? true : undefined}
        aria-describedby={props.describedBy}
      />
    </>
  );
}

/** One look with the box's own sign-in screen (WO-72): the mark, plain colours, nothing else. A locked page keeps the lock
 *  screen's picture behind it. */
export function SignInCard({ children, locked, ref }: { children: ReactNode; locked?: boolean; ref?: Ref<HTMLDivElement> }) {
  const layers = locked ? wallpaperLayers('contour', null) : null;
  return <main id="main" className="dash-signin">
    {layers && <WallpaperSurface layers={layers} className="dash-signin-wp" />}
    <div ref={ref} className={locked ? 'dash-signin-card' : 'dash-signin-card dash-signin-plain'}>
      <BrandMark className="om-brand-mark dash-signin-mark" />
      {children}
    </div>
  </main>;
}

/** undefined while loading, null for a gateway that does not offer identity setup status. */
function useSetupStatus(api: WiringApi, enabled: boolean, round: number) {
  const [status, setStatus] = useState<components['schemas']['SetupStatus'] | null>();
  useEffect(() => {
    if (!enabled || !api.setupStatus) return;
    let live = true;
    void api.setupStatus().then(
      (data) => { if (live) setStatus(data); },
      () => { if (live) setStatus((s) => s ?? null); },
    );
    return () => { live = false; };
  }, [api, enabled, round]);
  return status;
}

const HUB_CHECK_MS = 1_000;
const HUB_CHECK_LONGEST_MS = 10_000;

export function SignIn({ mock, lockedBox, onReturnToLock, switchPerson, onlyFor, invite, onInviteDone, onArrived, desktopFallback }: {
  mock: boolean; desktopFallback?: boolean; lockedBox?: string; onReturnToLock?: () => void; switchPerson?: boolean;
  /** The one sign-in name this form takes: whoever locked the page at the box's own screen. */
  onlyFor?: string;
  /** The code of the invite link this page was opened with (lib/invite.ts). */
  invite?: string; onInviteDone?: () => void; onArrived?: (how: Arrival) => void;
}) {
  const { signIn, signedIn, anon } = useSession();
  const [round, setRound] = useState(0); // the hub answers again: ask it the page's first questions once more
  const setupStatus = useSetupStatus(anon, !lockedBox, round);
  const [view, setView] = useState<View>(() => {
    if (!mock && !lockedBox && ['localhost', '127.0.0.1', '[::1]'].includes(window.location.hostname)
      && new URLSearchParams(window.location.search).get('screen-factor') === '1') return 'screen-code';
    return lockedBox ? 'signin' : invite ? 'enrol' : hasOpenRecovery() ? 'recover' : 'signin';
  });
  useTellLockShown(view === 'screen-code');
  const [fallbackError, setFallbackError] = useState(false);
  const [error, setError] = useState<string>();
  const [errorFor, setErrorFor] = useState<string>();
  const [notice, setNotice] = useState<string>();
  const [down, setDown] = useState(false);
  const [until, setUntil] = useState<number>();
  const [now, setNow] = useState(() => Date.now());
  const [busy, setBusy] = useState(false);
  const errId = useId();
  const hintId = useId();
  const [token, setToken] = useState('');
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [totp, setTotp] = useState('');
  const [spare, setSpare] = useState(false); // a recovery code in place of the code from the phone
  const [setupToken, setSetupToken] = useState('');
  const [challengeId, setChallengeId] = useState<string>();
  const [boxCode, setBoxCode] = useState('');
  const [codeEntered, setCodeEntered] = useState(false);
  const [displayName, setDisplayName] = useState('');
  const [code, setCode] = useState(invite ?? '');
  const [fromLink, setFromLink] = useState(!!invite);
  const [rescueCode, setRescueCode] = useState('');
  const [chipGone, setChipGone] = useState(false);
  const legacySetup = !anon.setupAtBox || (setupStatus != null && !setupStatus.screen);
  const setupAvailable = setupStatus?.state === 'unclaimed' || (!anon.setupStatus && !lockedBox);
  const recoveryAvailable = !!anon.recoveryOptions && !!setupStatus?.screen && setupStatus.state === 'ready';
  const passkeyOk = webauthnSupported();
  // A box nobody owns yet opens on "Set up this box", not on a sign-in form no one can pass (onboarding pass
  // 2026-12-08). Once: "Back to sign in" stays where the person put it.
  const openedSetup = useRef(false);
  useEffect(() => {
    if (openedSetup.current || lockedBox || setupStatus?.state !== 'unclaimed' || !setupStatus.screen || !anon.setupAtBox) return;
    openedSetup.current = true;
    setView((v) => (v === 'signin' ? 'setup' : v));
  }, [anon.setupAtBox, lockedBox, setupStatus]);

  // The box's own name, read before sign-in (GET /v1/instance/name). The page never waits on it.
  const [boxName, setBoxName] = useState<string>();
  useEffect(() => {
    if (lockedBox) return;
    let live = true;
    void anon.instanceName?.().then(
      (r) => { if (live) setBoxName(r.name); },
      (e: unknown) => { if (live && unanswered(e)) setDown(true); },
    );
    return () => { live = false; };
  }, [anon, lockedBox, round]);

  // A hub that does not answer: ask it for its name until it does. The password is never sent again by itself; it stays in
  // its field, so the person presses the button once more.
  useEffect(() => {
    if (!down) return;
    let live = true;
    let timer = 0;
    const askLater = (wait: number) => {
      timer = window.setTimeout(() => {
        void Promise.resolve(anon.instanceName?.()).then(() => false, unanswered).then((still) => {
          if (!live) return;
          if (still) return askLater(Math.min(HUB_CHECK_LONGEST_MS, wait * 2));
          setDown(false);
          setNotice(t('signin.up'));
          setRound((n) => n + 1);
        });
      }, wait);
    };
    askLater(HUB_CHECK_MS);
    return () => { live = false; window.clearTimeout(timer); };
  }, [anon, down]);

  // Too many tries: say how long is left, and stop saying it when the time is over.
  useEffect(() => {
    if (until === undefined) return;
    const tick = () => { setNow(Date.now()); if (Date.now() >= until) setUntil(undefined); };
    tick();
    const timer = window.setInterval(tick, 1_000);
    return () => window.clearInterval(timer);
  }, [until]);

  // Another view: the keyboard and a screen reader go along, to its title or to the one field of the code step.
  const card = useRef<HTMLDivElement>(null);
  const seen = useRef(view);
  useEffect(() => {
    if (seen.current === view) return;
    seen.current = view;
    const title = card.current?.querySelector('h1');
    if (title) title.tabIndex = -1;
    (view === 'code' || view === 'screen-code' ? card.current?.querySelector('input') : title)?.focus();
  }, [view]);

  const fail = (field: string, msg: string) => {
    setError(msg);
    setErrorFor(field);
  };
  const quiet = () => { setError(undefined); setErrorFor(undefined); setUntil(undefined); setNotice(undefined); };

  /** `onApi` gives the words for a refusal, or nothing when it moved the person on. */
  async function run(field: string, job: () => Promise<void>, onApi: (e: ApiError) => string | undefined, onOther?: string) {
    setBusy(true);
    quiet();
    try {
      await job();
    } catch (err) {
      const wait = err instanceof ApiError ? toWait(err) : undefined;
      if (unanswered(err)) setDown(true);
      else if (wait === 'busy') fail(field, t('signin.rushed'));
      else if (wait !== undefined) { setNow(Date.now()); setUntil(Date.now() + wait * 1000); }
      else if (err instanceof ApiError) {
        const words = onApi(err);
        if (words) fail(field, words);
      } else fail(field, onOther ?? t('signin.unreachable', { detail: err instanceof Error ? ` (${err.message})` : '' }));
    } finally {
      setBusy(false);
    }
  }
  // Whether the first-run wizard opens is the gateway's call (/v1/onboarding/state), not a browser flag.
  const finish = (r: LoginResult) => signedIn(r);

  /** To another view. What was typed for this one goes, the password first. */
  const go = (v: View) => {
    if (view === 'enrol' && fromLink) { setFromLink(false); onInviteDone?.(); }
    setView(v);
    quiet();
    setPassword('');
    setTotp('');
    setSpare(false);
    setToken('');
    setRescueCode('');
    setSetupToken('');
    setChallengeId(undefined);
    setBoxCode('');
    setCodeEntered(false);
  };

  const onToken = (e: FormEvent) => {
    e.preventDefault();
    if (!token.trim()) return fail('token', t('signin.token.empty'));
    void run('token', () => signIn(token), (er) => (er.code === 'unauthenticated' ? t('signin.token.bad') : hubWords(er)));
  };
  const login = (second?: string) => run(second ? 'totp' : 'username', async () => finish(await anon.loginPassword({ username: signInUsername(username), password, ...(second ? { totp: second } : {}) })), (er) => {
    if (er.reason === 'totp_required') {
      setView('code');
      return undefined;
    }
    if (er.reason === 'totp_invalid') {
      setView('code');
      setTotp('');
      card.current?.querySelector('input')?.focus();
      return spare ? t('signin.code.spare.bad') : t('signin.code.bad');
    }
    // The password was right, and no code can help: this account has no authenticator (core identity/service.py,
    // login_password). So this step has no field, and the page forgets the password at once. Nothing went wrong, so no
    // alert either: the step itself says what works here.
    if (er.reason === 'remote_factor_required') {
      go('away');
      return undefined;
    }
    const words = er.code === 'unauthenticated' ? t('signin.account.bad') : hubWords(er);
    if (!second) return words;
    go('signin'); // the password is not right any more
    fail('username', words);
    return undefined;
  });
  const onAccount = (e: FormEvent) => {
    e.preventDefault();
    if (!username.trim() || !password) return fail('username', t('signin.account.empty'));
    if (onlyFor && signInUsername(username).toLowerCase() !== onlyFor.toLowerCase()) return fail('username', t('lock.onlyWhoLocked'));
    void login();
  };
  const onCode = (e: FormEvent) => {
    e.preventDefault();
    if (!totp.trim()) return fail('totp', spare ? t('signin.code.spare.empty') : t('signin.code.empty'));
    void login(totp.trim());
  };
  const onScreenCode = (event: FormEvent) => {
    event.preventDefault();
    if (!/^[0-9]{6}$/.test(totp.trim())) return fail('totp', t('signin.code.bad'));
    void run('totp', async () => {
      const response = await fetch('/v1/auth/screen/handoff/factor', {
        method: 'POST', body: new URLSearchParams({ code: totp.trim() }), credentials: 'same-origin',
      });
      if (response.ok && response.redirected) {
        window.location.assign('/?kiosk=1&desktop=1');
      } else {
        setTotp('');
        fail('totp', t('signin.code.bad'));
      }
    }, () => t('signin.code.bad'));
  };
  const onPasskey = () =>
    void run(
      'passkey',
      async () => {
        const o = await anon.loginOptions();
        const credential = await getPasskey(o.publicKey);
        await finish(await anon.loginPasskey(credential));
      },
      (er) => (er.code !== 'unauthenticated' ? hubWords(er) : view === 'away' ? t('signin.away.passkey.bad') : t('signin.passkey.bad')),
      view === 'away' ? t('signin.away.passkey.unused') : t('signin.passkey.unused'),
    );
  const onRescueCode = (e: FormEvent) => {
    e.preventDefault();
    if (!rescueCode.trim()) return fail('rescue-code', t('signin.boxCode.empty'));
    void run('rescue-code', async () => {
      if (!anon.redeemBoxCode) return;
      await finish(await anon.redeemBoxCode(rescueCode.trim()));
      onArrived?.('boxcode');
    }, (er) => (er.reason === 'home_network_required' ? hubWords(er) : er.code === 'unauthenticated' || er.status === 422 ? t('signin.boxCode.bad') : hubWords(er)));
  };
  const onSetup = (e: FormEvent) => {
    e.preventDefault();
    if ([...password].length < 12) return fail('password', t('setup.short'));
    if (!legacySetup && !displayName.trim()) return fail('display-name', t('setup.nameRequired'));
    void run(
      legacySetup ? 'setup-token' : 'box-setup-code',
      async () => {
        if (legacySetup) return finish(await anon.setup(setupToken.trim(), { username: username.trim(), display_name: displayName.trim() || username.trim(), password }));
        if (anon.setupAtBox && challengeId) return finish(await anon.setupAtBox({
          challenge_id: challengeId, box_code: boxCode, username: ownerUsername(displayName), display_name: displayName.trim(), password,
        }));
      },
      (er) => {
        if (er.reason === 'already_set_up' || (legacySetup && er.status === 409)) return t('setup.done');
        if (er.code === 'unauthenticated' && legacySetup) return t('setup.badToken');
        if (er.code === 'unauthenticated') { setChallengeId(undefined); setCodeEntered(false); setBoxCode(''); }
        return hubWords(er);
      },
    );
  };
  const requestSetupCode = () => void run('box-setup-code', async () => {
    const options = await anon.setupOptions?.();
    setChallengeId(options?.challenge_id);
    setBoxCode('');
    setCodeEntered(false);
  }, hubWords);
  const onEnrol = (e: FormEvent) => {
    e.preventDefault();
    if ([...password].length < 12) return fail('password', t('setup.short'));
    void run('code', async () => {
      const joined = await anon.enrol({ code: code.trim(), username: username.trim() ? signInUsername(username) : undefined, password });
      onInviteDone?.(); // used, whatever comes next
      await finish(joined);
      if (!mock) onArrived?.('invite');
    }, (er) => {
      if (er.code === 'unauthenticated' || er.code === 'not_found') return t('enrol.bad');
      if (er.reason === 'home_network_required') return t('enrol.home');
      if (er.reason === 'username_taken') fail('username', t('enrol.taken'));
      else if (er.reason === 'weak_password') fail('password', hubWords(er));
      else if (er.status === 422) fail('username', t('enrol.badName'));
      else return hubWords(er);
      return undefined;
    });
  };

  const minutes = until === undefined ? 0 : Math.max(1, Math.ceil((until - now) / 60_000));
  const said = down ? t('signin.down') : until !== undefined ? (minutes === 1 ? t('signin.wait.one') : t('signin.wait', { n: minutes })) : error;
  const describe = (field: string, extra?: string) => [extra ?? '', said && errorFor === field ? errId : ''].filter(Boolean).join(' ') || undefined;
  const bad = (field: string) => !!error && !down && errorFor === field;
  const alert: ReactNode = <>
    {said && <p id={errId} className={error && !down ? 'om-note om-tone-bad' : 'om-note om-tone-warn'} role="alert">{said}</p>}
    {!said && notice && <p className="om-note" role="status">{notice}</p>}
  </>;
  const back = <Button variant="ghost" onClick={() => go('signin')}>{t('signin.back')}</Button>;
  const passkey = passkeyOk && <Button onClick={onPasskey} disabled={busy}>{t('signin.passkey')}</Button>;
  const demo = mock && !lockedBox && !chipGone && (
    <p id={hintId} className="dash-chip">
      <span>{t('signin.mockHint')}</span>
      <button type="button" className="dash-chip-x" aria-label={t('signin.mockHint.dismiss')} onClick={() => setChipGone(true)}>
        <span aria-hidden="true">×</span>
      </button>
    </p>
  );
  const box = !lockedBox && boxName && boxName !== brand.shortName && <p className="dash-signin-box">{boxName}</p>;
  const typedName = signInUsername(username);

  return (
    <SignInCard locked={!!lockedBox} ref={card}>
        {view === 'signin' && (
          <>
            <h1>{lockedBox ? (switchPerson ? t('lock.switchPerson') : t('lock.unlockTitle', { name: lockedBox })) : t('signin.title', { name: brand.shortName })}</h1>
            {box}
            {desktopFallback && (
              <aside aria-label={t('signin.desktopRecovery.title')}>
                <p>{t('signin.desktopRecovery.warning')}</p>
                <p>{t('signin.desktopRecovery.window')}</p>
                <Button type="button" onClick={() => {
                  setFallbackError(false);
                  void requestNativeScreenLock().then((ok) => setFallbackError(!ok), () => setFallbackError(true));
                }}>{t('signin.desktopRecovery.lock')}</Button>
                {fallbackError && <p role="alert">{t('signin.desktopRecovery.refused')}</p>}
              </aside>
            )}
            <form onSubmit={onAccount} noValidate className="dash-signin-form">
              <Field label={t('signin.username')} name="username" autoComplete="username" value={username} onChange={setUsername} invalid={bad('username')} describedBy={describe('username')} />
              <Field label={t('signin.password')} name="password" type="password" autoComplete="current-password" value={password} onChange={setPassword} invalid={bad('username')} describedBy={describe('username')} />
              <Button type="submit" variant="primary" disabled={busy}>{t('signin.account.submit')}</Button>
            </form>
            {alert}
            {/* D-034: passkeys are optional; the password form comes first and the passkey is the other choice. */}
            {/* `onlyFor` goes by the typed name, which a passkey and an access token do not have. */}
            {!onlyFor && passkey}
            {!onlyFor && <Button variant="ghost" onClick={() => go('help')}>{t('signin.help')}</Button>}
            {lockedBox && <Button variant="ghost" onClick={onReturnToLock}>{t('lock.return')}</Button>}
            {demo}
          </>
        )}
        {view === 'code' && (
          <>
            <h1>{spare ? t('signin.code.spare.title') : t('signin.code.title')}</h1>
            <p id={hintId} className="om-hint">{spare ? t('signin.code.spare.hint') : t('signin.code.hint')}</p>
            <form onSubmit={onCode} noValidate className="dash-signin-form">
              {spare
                ? <Field key="spare" label={t('signin.code.spare.label')} name="totp" autoComplete="off" value={totp} onChange={setTotp} invalid={bad('totp')} describedBy={describe('totp', hintId)} />
                : <Field key="phone" label={t('signin.code.label')} name="totp" autoComplete="one-time-code" inputMode="numeric" value={totp} onChange={setTotp} invalid={bad('totp')} describedBy={describe('totp', hintId)} />}
              <Button type="submit" variant="primary" disabled={busy}>{t('signin.code.submit')}</Button>
            </form>
            {alert}
            {!spare && <Button variant="ghost" onClick={() => { setSpare(true); setTotp(''); quiet(); }}>{t('signin.code.lost')}</Button>}
            {back}
          </>
        )}
        {view === 'screen-code' && (
          <>
            <h1>{t('signin.code.title')}</h1>
            <p id={hintId} className="om-hint">{t('signin.code.hint')}</p>
            <form onSubmit={onScreenCode} noValidate className="dash-signin-form">
              <Field label={t('signin.code.label')} name="totp" autoComplete="one-time-code" inputMode="numeric"
                value={totp} onChange={setTotp} invalid={bad('totp')} describedBy={describe('totp', hintId)} />
              <Button type="submit" variant="primary" disabled={busy}>{t('signin.code.submit')}</Button>
            </form>
            {alert}
            {back}
          </>
        )}
        {view === 'away' && (
          <>
            <h1>{t('signin.away.title')}</h1>
            {alert}
            <p>{t('signin.away.hint')}</p>
            {passkey}
            {back}
          </>
        )}
        {view === 'help' && (
          <>
            <h1>{t('signin.help')}</h1>
            <SignInHelp onPick={go} locked={!!lockedBox} setup={setupAvailable} forgot={recoveryAvailable} boxCode={!!anon.redeemBoxCode} />
            {passkeyOk && <p className="om-hint">{t('signin.lede')}</p>}
            {back}
          </>
        )}
        {view === 'token' && (
          <>
            <h1>{t('signin.help.token')}</h1>
            {demo}
            <form onSubmit={onToken} noValidate className="dash-signin-form">
              <Field label={t('signin.token.label')} name="token" type="password" autoComplete="off" value={token} onChange={setToken} invalid={bad('token')} describedBy={describe('token', demo ? hintId : undefined)} />
              <Button type="submit" variant="primary" disabled={busy}>
                {busy ? t('signin.busy') : t('signin.token.submit')}
              </Button>
            </form>
            {alert}
            {!lockedBox && <p className="om-hint">{t('signin.expiry')}</p>}
            {back}
          </>
        )}
        {view === 'trust' && (
          <>
            <h1>{t('signin.help.trust')}</h1>
            <TrustThisBox />
            {back}
          </>
        )}
        {view === 'boxcode' && (
          <>
            <h1>{t('signin.boxCode.title')}</h1>
            <p id={hintId} className="om-hint">{t('signin.boxCode.how')}</p>
            <form onSubmit={onRescueCode} noValidate className="dash-signin-form">
              <Field label={t('signin.boxCode.label')} name="rescue-code" autoComplete="one-time-code" maxLength={32} value={rescueCode} onChange={setRescueCode} invalid={bad('rescue-code')} describedBy={describe('rescue-code', hintId)} />
              <Button type="submit" variant="primary" disabled={busy}>{t('signin.account.submit')}</Button>
            </form>
            {alert}
            {back}
          </>
        )}
        {view === 'setup' && (
          <>
            <h1>{t('setup.title')}</h1>
            {legacySetup || codeEntered ? <form onSubmit={onSetup} noValidate className="dash-signin-form">
              {legacySetup && <>
                <p className="om-hint">{t('setup.lede')}</p>
                <Field label={t('setup.token')} name="setup-token" type="password" autoComplete="off" value={setupToken} onChange={setSetupToken} invalid={bad('setup-token')} describedBy={describe('setup-token')} />
                <Field label={t('setup.username')} name="username" autoComplete="username" value={username} onChange={setUsername} />
              </>}
              <Field label={t('setup.displayName')} name="display-name" autoComplete="name" value={displayName} onChange={setDisplayName} invalid={bad('display-name')} describedBy={describe('display-name')} />
              {!legacySetup && displayName.trim() && <p className="om-hint">{t('setup.signinAs', { username: ownerUsername(displayName) })}</p>}
              <Field label={t('setup.password')} name="password" type="password" autoComplete="new-password" value={password} onChange={setPassword} invalid={bad('password')} describedBy={describe('password')} />
              <Button type="submit" variant="primary" disabled={busy}>{t('setup.submit')}</Button>
            </form> : challengeId ? <form onSubmit={(e) => { e.preventDefault(); if (/^\d{6}$/.test(boxCode)) { setCodeEntered(true); quiet(); } }} className="dash-signin-form">
              <p className="om-hint">{t('setup.codeShown')}</p>
              <Field label={t('setup.boxCode')} name="box-setup-code" autoComplete="one-time-code" inputMode="numeric" maxLength={6} value={boxCode} onChange={setBoxCode} invalid={bad('box-setup-code')} describedBy={describe('box-setup-code')} />
              <Button type="submit" variant="primary" disabled={busy || !/^\d{6}$/.test(boxCode)}>{t('setup.continue')}</Button>
              <Button type="button" variant="ghost" disabled={busy} onClick={requestSetupCode}>{t('setup.newCode')}</Button>
            </form> : <>
              <p className="om-hint">{t('setup.screen')}</p>
              <Button type="button" variant="primary" onClick={requestSetupCode} disabled={busy}>{t('setup.showCode')}</Button>
            </>}
            {alert}
            {back}
          </>
        )}
        {view === 'enrol' && (
          <>
            <h1>{t('enrol.title', { name: brand.shortName })}</h1>
            {box}
            <p className="om-hint">{t('enrol.lede')}</p>
            <form onSubmit={onEnrol} noValidate className="dash-signin-form">
              {!fromLink && <Field label={t('enrol.code')} name="code" autoComplete="off" value={code} onChange={setCode} invalid={bad('code')} describedBy={describe('code')} />}
              <Field label={t('enrol.name')} name="username" autoComplete="username" value={username} onChange={setUsername} invalid={bad('username')} describedBy={describe('username')} />
              {username.trim() && typedName !== username.trim() && <p className="om-hint">{t('enrol.signinAs', { username: typedName })}</p>}
              <Field label={t('setup.password')} name="password" type="password" autoComplete="new-password" value={password} onChange={setPassword} invalid={bad('password')} describedBy={describe('password')} />
              <Button type="submit" variant="primary" disabled={busy}>
                {t('enrol.submit')}
              </Button>
            </form>
            {alert}
            {back}
          </>
        )}
        {view === 'recovery' && <PasswordRecovery api={anon} onBack={() => go('signin')} />}
        {view === 'recover' && <RecoverLockedOut onBack={() => go('signin')} onSession={(token) => signedIn({ access_token: token })} />}
    </SignInCard>
  );
}
