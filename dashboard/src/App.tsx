// SPDX-License-Identifier: Apache-2.0
// Route table. Signed out: the sign-in screen. Signed in: per-person appearance (CustomizeProvider),
// one shared hub poll (HubProvider), the shell, and the screens of docs/design/IA.md.
import { lazy, Suspense, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { ScreenRoutes } from './shell/wm/ScreenRoutes';
import { Button, CustomizeProvider, ToastProvider, WallpaperLayer, clearPreferences, nativeContextMenu } from '@onemind/ui';
import { ErrorBoundary } from './components/ErrorBoundary';
import { TrialBanner } from './components/TrialBanner';
import { UpdateNeeded } from './components/UpdateNeeded';
import { takeInvite } from './lib/invite';
import { useUpdateNeeded } from './lib/protocol';
import { OpenAppProvider } from './lib/appOpener';
import { HubProvider, useHub } from './data/hub';
import { preferenceStores } from './data/prefs';
import { NotificationPrivacy } from './data/notificationPrivacy';
import { FirstRun, useWizardPending } from './pages/FirstRun';
import { SignIn, SignInCard, type Arrival } from './pages/SignIn';
import { LocaleProvider } from './i18n/LocaleProvider';
import { useSession, useSignedIn, type Waiting } from './session';
import { t } from './i18n';
import { BoxCodeHost } from './lib/boxcode';
import { VerificationHost } from './lib/verification';
import { Shell } from './shell/Shell';
import { LockScreen } from './shell/lock/LockScreen';
import { inKiosk, useBehindNativeLock, useDesktopFallback, useSigningOut, useTellLockShown } from './shell/lock/state';
import { KioskKeyboard } from './shell/keyboard/KioskKeyboard';
import { KioskScreenCode } from './shell/KioskScreenCode';
import { DevLayerBanner } from './components/DevLayerBanner';
import { nativePanel, NativePanelFrame } from './shell/nativePanel';

const IdentitySetup = lazy(() => import('./pages/IdentitySetup').then(({ IdentitySetup }) => ({ default: IdentitySetup })));

function Appearance({ children }: { children: React.ReactNode }) {
  const { person, token, api } = useSignedIn();
  const hub = useHub();
  const features = hub.instance.data?.features;
  const stores = useMemo(() => preferenceStores(person, { features, token }), [person, features, token]);
  useEffect(() => () => clearPreferences(), []);
  return (
    <CustomizeProvider key={`${person}:${stores.store.kind}`} store={stores.store} cache={stores.cache} now={() => new Date(Date.now() + (api.hubOffsetMs() ?? 0))}>
      <WallpaperLayer />
      {children}
    </CustomizeProvider>
  );
}

/** Stands beside a page that a person can use: the box's own lock opens on its word. */
function ShownToLock() {
  const { waiting, locked } = useSignedIn();
  useTellLockShown(!waiting && !locked);
  return null;
}

type DetachedPanel = ReturnType<typeof nativePanel>;

function Appliance({ detached }: { detached?: DetachedPanel }) {
  const [wizard, setWizard] = useWizardPending();
  return (
    <HubProvider>
      <Appearance>
        {wizard === undefined ? (
          <p role="status">Checking first-run setup…</p>
        ) : wizard ? (
          <><ShownToLock /><FirstRun onDone={() => setWizard(false)} /></>
        ) : (
        <>
        <ShownToLock />
        <TrialBanner />
        <OpenAppProvider>
          <NotificationPrivacy>
            <Shell detached={detached}>
              <ScreenRoutes />
            </Shell>
          </NotificationPrivacy>
        </OpenAppProvider>
        </>
        )}
      </Appearance>
    </HubProvider>
  );
}

export function SignedInApp({ arrival, onArrivalDone, detached }: { arrival?: Arrival; onArrivalDone?: () => void; detached?: DetachedPanel } = {}) {
  const { setupPending } = useSignedIn();
  const [setupDone, setSetupDone] = useState(false);
  const waiting = <p role="status">Checking account setup…</p>;
  if (setupPending === undefined) return waiting;
  const owner = setupPending && !setupDone;
  if (owner || arrival) return <Suspense fallback={waiting}>
    <ShownToLock />
    <IdentitySetup owner={owner} arrival={arrival} onDone={owner ? () => setSetupDone(true) : () => onArrivalDone?.()} />
  </Suspense>;
  return <Appliance detached={detached} />;
}

/** Shown until the hub has said who is signed in here, and over the open work while the hub says `screen_locked`. The
 *  hub also says that when nobody used the sign-in for the screen's lock time, and then no screen shows a lock and no
 *  unlock is asked for anywhere. So the page always offers a new sign-in as well. */
function WaitingScreen({ waiting, workOpen, onSignIn, hideMessage }: {
  waiting: Waiting; workOpen: boolean; onSignIn: () => void; hideMessage: boolean;
}) {
  useEffect(() => {
    document.body.dataset.waiting = waiting; // open dialogs sit beside the app in the page: app.css hides them too
    return () => { delete document.body.dataset.waiting; };
  }, [waiting]);
  if (hideMessage) return null; // keep the waiting state on body so portal contents also stay hidden
  const [title, hint] = waiting === 'screen_locked' ? [t('waiting.screenLocked'), t('waiting.screenLocked.hint')]
    : waiting === 'unreachable' ? [t('waiting.unreachable'), t('waiting.unreachable.hint')]
      : [t('waiting.asking'), t('waiting.asking.hint')];
  return <SignInCard locked={waiting === 'screen_locked'}>
    <h1>{title}</h1>
    <p role="status" className="om-hint">{hint}</p>
    {waiting === 'screen_locked' && <>
      {workOpen && <p className="om-hint">{t('waiting.screenLocked.workOpen')}</p>}
      <Button variant="primary" onClick={onSignIn}>{t('waiting.signIn')}</Button>
    </>}
  </SignInCard>;
}

/** An invite link, opened in a browser where somebody is signed in: say so, instead of passing the invite by. */
function InviteWhileSignedIn({ onStay }: { onStay: () => void }) {
  const { account, principal, leave } = useSignedIn();
  const name = account?.display_name ?? account?.username ?? principal?.id;
  return <SignInCard>
    <h1>{t('enrol.other.title')}</h1>
    {name && <p>{t('enrol.other.who', { name })}</p>}
    <Button variant="primary" onClick={leave}>{t('enrol.other.use')}</Button>
    <Button onClick={onStay}>{t('enrol.other.stay')}</Button>
  </SignInCard>;
}

/** `invite`: the code main.tsx took out of the address before anything else read it. */
export function App({ mock, invite: opened }: { mock: boolean; invite?: string }) {
  const { session, locked, waiting, leaveLock, leave } = useSession();
  const detached = useRef(mock ? undefined : nativePanel(window.location.pathname)).current;
  const nativeCover = useBehindNativeLock(waiting === 'screen_locked' && !!session);
  const desktopFallback = useDesktopFallback(!mock && !locked && (!session || waiting === 'screen_locked'));
  const signingOut = useSigningOut(!!session);
  const [invite, setInvite] = useState(() => opened ?? takeInvite());
  const [arrival, setArrival] = useState<Arrival>();
  useEffect(() => { if (!session) setArrival(undefined); }, [session]);
  useEffect(() => {
    const onContextMenu = (e: MouseEvent) => {
      if (inKiosk() && !e.defaultPrevented && !nativeContextMenu(e.target, e.clientX, e.clientY)) e.preventDefault();
    };
    window.addEventListener('contextmenu', onContextMenu);
    return () => window.removeEventListener('contextmenu', onContextMenu);
  }, []);
  const update = useUpdateNeeded();
  const last = useRef(session?.person);
  useLayoutEffect(() => {
    if (locked) return; // Still the same person's page.
    if (!session || session.person !== last.current) document.documentElement.removeAttribute('data-theme');
    last.current = session?.person;
  }, [locked, session]);
  if (detached && (!session || locked || waiting)) {
    return <NativePanelFrame title="OneMind"><p>Sign in on this screen to open this panel.</p></NativePanelFrame>;
  }
  return (
    <LocaleProvider person={session?.person ?? null}>
      <ErrorBoundary>
        <ToastProvider key={locked ? 'locked' : 'unlocked'}>
          {session && <><BoxCodeHost /><VerificationHost /></>}
          <KioskKeyboard />
          <KioskScreenCode />
          <DevLayerBanner />
          {locked ? <LockScreen summary={locked} mock={mock} onSignOut={leave} /> : update ? <UpdateNeeded state={update} /> : <>
            {waiting && <WaitingScreen waiting={waiting} workOpen={!!session} onSignIn={leaveLock}
              hideMessage={desktopFallback || (waiting === 'screen_locked' && !!session && nativeCover)} />}
            {desktopFallback && <SignIn mock={mock} desktopFallback onArrived={setArrival} />}
            {/* The open work stays as it is behind the lock; nothing of it is shown. */}
            {session ? <div style={{ display: waiting ? 'none' : 'contents' }}>{invite ? <InviteWhileSignedIn onStay={() => setInvite('')} />
              : <SignedInApp key={session.key} detached={detached} arrival={arrival} onArrivalDone={() => setArrival(undefined)} />}</div>
              : !waiting && !desktopFallback && (signingOut ? <SignInCard><h1>{t('signingOut')}</h1><p role="status" className="om-hint">{t('waiting.asking.hint')}</p></SignInCard>
                : <SignIn mock={mock} invite={invite} onInviteDone={() => setInvite('')} onArrived={setArrival} />)}
          </>}
        </ToastProvider>
      </ErrorBoundary>
    </LocaleProvider>
  );
}
