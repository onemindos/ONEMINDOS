// SPDX-License-Identifier: Apache-2.0
// Route table. Signed out: the sign-in screen. Signed in: per-person appearance (CustomizeProvider),
// one shared hub poll (HubProvider), the shell, and the screens of docs/design/IA.md.
import { lazy, Suspense, useEffect, useMemo, useState } from 'react';
import { ScreenRoutes } from './shell/wm/ScreenRoutes';
import { Button, CustomizeProvider, ToastProvider, WallpaperLayer, clearPreferences } from '@onemind/ui';
import { ErrorBoundary } from './components/ErrorBoundary';
import { TrialBanner } from './components/TrialBanner';
import { UpdateNeeded } from './components/UpdateNeeded';
import { useUpdateNeeded } from './lib/protocol';
import { OpenAppProvider } from './lib/appOpener';
import { HubProvider, useHub } from './data/hub';
import { preferenceStores } from './data/prefs';
import { FirstRun, useWizardPending } from './pages/FirstRun';
import { SignIn, SignInCard } from './pages/SignIn';
import { LocaleProvider } from './i18n/LocaleProvider';
import { useSession, useSignedIn, type Waiting } from './session';
import { t } from './i18n';
import { BoxCodeHost } from './lib/boxcode';
import { VerificationHost } from './lib/verification';
import { Shell } from './shell/Shell';
import { LockScreen } from './shell/lock/LockScreen';
import { inKiosk } from './shell/lock/state';
import { nativeContextMenu } from '@onemind/ui';
import { KioskKeyboard } from './shell/keyboard/KioskKeyboard';
import { KioskScreenCode } from './shell/KioskScreenCode';
import { DevLayerBanner } from './components/DevLayerBanner';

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

function Appliance() {
  const [wizard, setWizard] = useWizardPending();
  return (
    <HubProvider>
      <Appearance>
        {wizard === undefined ? (
          <p role="status">Checking first-run setup…</p>
        ) : wizard ? (
          <FirstRun onDone={() => setWizard(false)} />
        ) : (
        <>
        <TrialBanner />
        <OpenAppProvider>
          <Shell>
            <ScreenRoutes />
          </Shell>
        </OpenAppProvider>
        </>
        )}
      </Appearance>
    </HubProvider>
  );
}

export function SignedInApp({ newMember, onEnrolled }: { newMember?: boolean; onEnrolled?: () => void } = {}) {
  const { setupPending } = useSignedIn();
  const [setupDone, setSetupDone] = useState(false);
  const waiting = <p role="status">Checking account setup…</p>;
  if (setupPending === undefined) return waiting;
  const owner = setupPending && !setupDone;
  if (owner || newMember) return <Suspense fallback={waiting}>
    <IdentitySetup owner={owner} onDone={owner ? () => setSetupDone(true) : () => onEnrolled?.()} />
  </Suspense>;
  return <Appliance />;
}

/** Shown until the hub has said who is signed in here, and over the open work while the hub says `screen_locked`. The
 *  hub also says that when nobody used the sign-in for the screen's lock time, and then no screen shows a lock and no
 *  unlock is asked for anywhere. So the page always offers a new sign-in as well. */
function WaitingScreen({ waiting, workOpen, onSignIn }: { waiting: Waiting; workOpen: boolean; onSignIn: () => void }) {
  useEffect(() => {
    document.body.dataset.waiting = waiting; // open dialogs sit beside the app in the page: app.css hides them too
    return () => { delete document.body.dataset.waiting; };
  }, [waiting]);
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

export function App({ mock }: { mock: boolean }) {
  const { session, locked, waiting, leaveLock, leave } = useSession();
  const [newMember, setNewMember] = useState(false);
  useEffect(() => { if (!session) setNewMember(false); }, [session]);
  useEffect(() => {
    const onContextMenu = (e: MouseEvent) => {
      if (inKiosk() && !e.defaultPrevented && !nativeContextMenu(e.target, e.clientX, e.clientY)) e.preventDefault();
    };
    window.addEventListener('contextmenu', onContextMenu);
    return () => window.removeEventListener('contextmenu', onContextMenu);
  }, []);
  const update = useUpdateNeeded();
  return (
    <LocaleProvider person={session?.person ?? null}>
      <ErrorBoundary>
        <ToastProvider key={locked ? 'locked' : 'unlocked'}>
          {session && <><BoxCodeHost /><VerificationHost /></>}
          <KioskKeyboard />
          <KioskScreenCode />
          <DevLayerBanner />
          {locked ? <LockScreen summary={locked} mock={mock} onSignOut={leave} /> : update ? <UpdateNeeded state={update} /> : <>
            {waiting && <WaitingScreen waiting={waiting} workOpen={!!session} onSignIn={leaveLock} />}
            {/* The open work stays as it is behind the lock; nothing of it is shown. */}
            {session ? <div style={{ display: waiting ? 'none' : 'contents' }}><SignedInApp key={session.key} newMember={newMember} onEnrolled={() => setNewMember(false)} /></div>
              : !waiting && <SignIn mock={mock} onEnrolled={() => setNewMember(true)} />}
          </>}
        </ToastProvider>
      </ErrorBoundary>
    </LocaleProvider>
  );
}
