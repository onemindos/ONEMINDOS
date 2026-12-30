// SPDX-License-Identifier: Apache-2.0
// The frame around every signed-in screen: the Desktop (DesktopShell: wallpaper desktop, windows,
// dock; the default, D-016) or the Console (@onemind/ui AppShell: sidebar, phone tab bar), the hub
// connection pill, the ⌘K palette, the notification bell and the jobs tray. In-app links from ui
// components are routed here, so the page never reloads (mock state and polls survive).
import { MenuBarWeather } from '../apps/weather/MenuBarWeather';
import { createContext, useContext, useEffect, useMemo, useRef, useState, type MouseEvent, type ReactNode } from 'react';
import { useLocation, useNavigate } from 'react-router';
import {
  AppShell,
  Button,
  CommandPalette,
  FreshnessPill,
  NotificationBell,
  PaletteTrigger,
  buildPaletteCommands,
  formatAgo,
  pushRecentCommand,
  useOptionalCustomize,
  useToast,
  type NavItem,
  type PaletteCommand,
  type ShellNotification,
} from '@onemind/ui';
import { ALERT_PREFIX, answered, isServerId, mergeNotifications, SERVER_PREFIX } from '../data/notificationFeed';
import { useNotificationFeed } from '../data/useNotificationFeed';
import { notificationHubAvailable, useNotificationLockRequest } from '../data/notificationPrivacy';
import { steadyNow } from '../lib/steadyClock';
import { csrfToken, heardScreenLocked } from '../lib/browserSession';
import { NotificationRecovery } from './bar/NotificationRecovery';
import { useDownloadToasts } from '../data/useDownloadToasts';
import { FilesApi } from '../files/api';
import { useTipSearch } from '../data/useTipSearch';
import { activityFrom, categorySlug, notificationsFrom, onBox, toActionSummary, toPaletteApp } from '../data/adapters';
import { ActionJobs, jobsStackStyle } from './ActionJobs';
import { useHub } from '../data/hub';
import { useAppRequest } from './useAppRequest';
import { useRecordVisit } from '../data/homeRecent';
import { homeLayoutStore, personList } from '../data/prefs';
import { useKeymap } from './keys/useKeymap';
import { DesktopShell, type DockApp } from './DesktopShell';
import type { BarFacts } from './PreviewMenuBar';
import { fleetCounts } from './StatusStrip';
import { useLayoutMode, type LayoutMode } from './layoutMode';
import { SpacesDesktopProvider, useSpacesDesktop } from './spacesDesktop';
import { HubModeProvider } from './modes/hubMode';
import { overlayOpen } from './overlay';
import { StopProvider } from './stop/StopControls';
import { QuickSettings } from './quick/QuickSettings';
import { effectiveView, useViewChoice } from './quick/viewPref';
import { brand } from '../brand.generated';
import { useSignedIn } from '../session';
import { navItems, pageIdFor } from '../screens/registry';
import { href, navId, toRoute } from './routes';
import { decideState, meRetryDelay, roleOf, showsNav, viewFor, type View } from './roles';
import { usePoll } from '../lib/hooks';
import { useDisplayName } from '../data/homeMe';
import { inKiosk, KIOSK_IDLE_MINUTES, requestNativeScreenLock, useIdleLock, useIdleLockPreference, useNativeIdle, onBoxScreen } from './lock/state';
import { routeFor, StandaloneScreen } from './wm/ScreenRoutes';
import { DetachedControlCentre } from './bar/ControlCentre';
import { useNetwork } from './bar/StatusItems';
import { BoxScreenProvider } from './boxScreen';
import { nativePanel, NativePanelFrame } from './nativePanel';
import { AskBar } from './ask/AskBar';
import stopScreen from '../screens/stop/screen';

interface ShellApi {
  nav: NavItem[];
  go: (href: string) => boolean;
  openPalette: () => void;
  /** Request an app action from anywhere, with the toasts; resolves to the action id. */
  requestApp: ReturnType<typeof useAppRequest>['requestApp'];
  /** Simple or Pro, from the signed-in role (roles.ts); 'unknown' until GET /v1/me answers. */
  view: View;
  /** The signed-in role ('child', 'guest', ...), null for an agent; undefined until known. */
  role: string | null | undefined;
  /** Desktop (default) or Console, chosen per person (layoutMode.ts). */
  layout: LayoutMode;
}
const ShellCtx = createContext<ShellApi | null>(null);
export function useShell(): ShellApi {
  const s = useContext(ShellCtx);
  if (!s) throw new Error('useShell outside Shell');
  return s;
}

/** The contract's action types; anything else is shown as "coming", never sent. */
const CONTRACT_TYPES = new Set(['app.install', 'app.remove', 'app.start', 'app.stop', 'app.restart', 'app.update', 'app.rollback']);

export function Shell({ children, detached }: { children: ReactNode; detached?: ReturnType<typeof nativePanel> }) {
  const { person } = useSignedIn();
  return <SpacesDesktopProvider key={person} person={person}><HubModeProvider><ShellContent detached={detached}>{children}</ShellContent></HubModeProvider></SpacesDesktopProvider>;
}

function ShellContent({ children, detached }: { children: ReactNode; detached?: ReturnType<typeof nativePanel> }) {
  const hub = useHub();
  const { principal, account: signedInAccount, person, token, leave, lock, waiting: waitingFor, mock, api: client, nativeIdleUntil } = useSignedIn();
  const navigate = useNavigate();
  const location = useLocation();
  const route = routeFor(location.pathname);
  // A panel is a separate Chromium window for its entire life, even if a child changes the router location.
  const [panelRecovery, setPanelRecovery] = useState(false);
  const panelMoved = detached && nativePanel(location.pathname) !== detached;
  const panelNeedsDesktop = panelRecovery || panelMoved;
  const display = route?.screen.id === 'display' ? route.screen : undefined;
  const { requestApp, reviewDialog } = useAppRequest();
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [askOpen, setAskOpen] = useState(false);
  const { enabled: spacesEnabled } = useSpacesDesktop();
  const [tipQuery, setTipQuery] = useState('');
  const tipResults: PaletteCommand[] = useTipSearch(paletteOpen ? tipQuery : '').map(tip => ({
    ...tip, id: `tip:${tip.id}`, group: 'Tips', icon: 'info',
  }));
  const [jobsShown, setJobsShown] = useState(false);
  const readStore = useMemo(() => personList(person, 'notifications.read'), [person]);
  const recentStore = useMemo(() => personList(person, 'palette.recent', 8), [person]);
  const [read, setRead] = useState(() => new Set(readStore.load()));
  const [recent, setRecent] = useState(() => recentStore.load());

  const [layout, setLayout] = useLayoutMode(person);
  // The run bar (final design 09) is the person's Appearance choice, off by default.
  const runBar = useOptionalCustomize()?.prefs.commandBar === true;

  const openPalette = () => { if (!display) setPaletteOpen(true); };
  const spacesOn = spacesEnabled && layout === 'desktop';
  useEffect(() => {
    if (!spacesOn && routeFor(location.pathname)?.spacesOnly) navigate('/', { replace: true });
  }, [location.pathname, navigate, spacesOn]);

  // A wall display (the display screen) takes no shell shortcuts.
  useKeymap(display ? {} : {
    palette: openPalette,
    ask: () => {
      if (!spacesOn || overlayOpen()) return false;
      setAskOpen(true);
    },
  });

  // A real gateway session does not carry the role, so ask GET /v1/me once. If that fails the
  // view falls back to Simple (fail closed): the Pro screens are offered only to a known role.
  const me = usePoll(() => (principal ? Promise.resolve(null) : client.me()), 0);
  const displayName = useDisplayName();
  const role = roleOf(principal, me.data ?? undefined);
  // The role decides Pro; the person may narrow it to Simple (quick settings), never widen it.
  const [viewChoice, setViewChoice] = useViewChoice(person);
  const view = effectiveView(viewFor(role === undefined && me.error ? null : role), viewChoice);
  const recordVisit = useRecordVisit(view, role);
  // A failed lookup is retried with backoff, then slowly, so a network hiccup does not leave an
  // owner in the Simple view until a reload. Stops once /v1/me answers.
  const meTries = useRef(0);
  const { error: meError, reload: meReload } = me;
  useEffect(() => {
    if (!meError) {
      meTries.current = 0;
      return;
    }
    const id = window.setTimeout(() => void meReload(), meRetryDelay(meTries.current++));
    return () => window.clearTimeout(id);
  }, [meError, meReload]);

  const openInDesktop = () => {
    setPanelRecovery(true);
    setPaletteOpen(false);
    setAskOpen(false);
  };
  const go = (link: string) => {
    const to = toRoute(link);
    if (!to) return false;
    if (detached) {
      openInDesktop();
      return true;
    }
    if (to === '/ask' && spacesOn) {
      setAskOpen(true);
      return true;
    }
    recordVisit(to);
    navigate(to);
    return true;
  };


  const nodes = hub.nodes.data ?? [];
  const apps = hub.apps.data ?? [];
  const pending = hub.actionList.filter((a) => a.state === 'awaiting_approval');
  const feed = useNotificationFeed(notificationHubAvailable(hub));
  const grantReadback = useMemo(() => feed.scope ? steadyNow() : Infinity, [feed.scope]);
  const setNotificationLockPending = useNotificationLockRequest();
  const toast = useToast();
  // #693, WO-98: a download that reached Files, is held or waits for room shows once as a message with its buttons.
  const filesApi = useMemo(() => new FilesApi(token), [token]);
  useDownloadToasts(mock ? undefined : feed.notifications, {
    me: signedInAccount?.id ?? principal?.id, place: (id) => filesApi.downloadPlace(id), show: toast.show, dismiss: toast.dismiss,
    // The same address again (a second "Show" while somebody browsed on) has to start again, so it is made different.
    go: (to) => navigate(to === location.pathname + location.search ? `${to}&again=${Date.now()}` : to),
  }, feed.notifications === undefined ? null : feed.scope);
  const recentActions = !hub.actions.error && (hub.actions.asked.fetchedAt ?? 0) >= grantReadback;
  const recentNodes = !hub.nodes.error && (hub.nodes.asked.fetchedAt ?? 0) >= grantReadback;
  const notifications = useMemo(
    () => {
      const actions = mock ? hub.actionList : recentActions ? hub.actions.data ?? [] : [];
      const machines = mock || recentNodes ? nodes.map((n) => ({ ...n, status: hub.nodeStatus(n) })) : [];
      const derived = notificationsFrom(actions, machines, hub.appName, read);
      return answered(mergeNotifications(feed.notifications, feed.alerts, derived, read), hub.actions.data, hub.actions.fetchedAt);
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [feed.notifications, feed.alerts, mock, recentActions, recentNodes, hub.actionList, hub.nodes.data, hub.appName, read, hub.now - (hub.now % 10_000)],
  );
  // Read state: a hub notification is also marked read on the hub (it follows the person to every
  // device; the hub has no "unread", so un-reading is this browser only). Alerts and derived facts
  // are remembered in this browser.
  const remember = (ids: string[], value: boolean) => {
    const next = new Set(read);
    ids.forEach((id) => (value ? next.add(id) : next.delete(id)));
    setRead(next);
    readStore.save([...next]);
  };
  const markRead = (ids: string[], value: boolean) => {
    const hubIds = ids.filter(isServerId);
    if (value && hubIds.length) void Promise.allSettled(hubIds.map((id) => client.markRead(id.slice(SERVER_PREFIX.length)))).then(feed.reload);
    remember(ids, value);
  };
  const readAll = () => {
    void client.markAllRead().then(feed.reload, () => undefined);
    remember(notifications.map((n) => n.id), true);
  };

  const commands = useMemo(
    () =>
      buildPaletteCommands({
        now: hub.now,
        apps: apps.map(toPaletteApp),
        nodes: nodes.map((n) => ({ ...n, status: hub.nodeStatus(n) })),
        pending: pending.map((a) => toActionSummary(a, hub.appName)),
        canApprove: decideState(role, hub.canDecide) !== 'no',
        appsHref: spacesOn ? '/spaces-apps' : null,
      }).filter((c) => paletteShows(c, view, role)),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [hub.apps.data, hub.nodes.data, hub.actionList, hub.canDecide, view, role, spacesOn],
  );
  const runCommand = (c: PaletteCommand, heard?: string) => {
    setPaletteOpen(false);
    const r = pushRecentCommand(recent, c.id);
    setRecent(r);
    recentStore.save(r);
    if (c.request) {
      const appId = String(c.request.params.app_id ?? '');
      if (CONTRACT_TYPES.has(c.request.type) && appId) void requestApp(c.request.type as Parameters<typeof requestApp>[0], appId, {}, heard);
    } else if (c.href) go(c.href);
  };


  const waiting = pending.length;
  const allNav: NavItem[] = navItems(waiting);
  // Troubleshoot is owner-only on the hub (system:admin); hidden once we know this principal is not an owner.
  const nav = allNav.filter((item) => showsNav(item.id, view, role) && !(item.id === 'troubleshoot' && hub.canDecide === 'no'));

  // Route plain in-app links from ui components through the router (no reload).
  const onClickCapture = (e: MouseEvent<HTMLDivElement>) => {
    if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    const target = e.target as HTMLElement;
    // Let the tile consume the click synthesized when a long press ends.
    if (e.detail > 0 && target.closest('[data-context-held]')) return;
    const a = target.closest('a');
    if (!a || a.target || a.hasAttribute('download')) return;
    const raw = a.getAttribute('href') ?? '';
    if (raw === '#om-main' || raw.startsWith('#om')) return;
    if (detached) {
      e.preventDefault();
      openInDesktop();
    } else if (go(raw)) e.preventDefault();
  };

  const status =
    hub.freshness === 'unknown' ? (
      <FreshnessPill state="unknown" detail="connecting to the hub" />
    ) : (
      <FreshnessPill state={hub.freshness} detail={hub.freshness === 'live' ? 'hub answering' : `hub last answered ${formatAgo(hub.ageS ?? 0)}`} />
    );

  const boxName = hub.instance.data?.name ?? brand.shortName;
  const knownPerson = signedInAccount ?? me.data?.principal ?? principal;
  const canLock = knownPerson?.kind !== 'agent';
  const lockPage = () => lock({ boxName, waiting, ...(displayName ? { person: displayName } : {}) });
  const switchPerson = () => lock({ boxName, waiting, ...(displayName ? { person: displayName } : {}), switching: true });
  const preference = useIdleLockPreference(knownPerson?.kind === 'person' ? knownPerson.id : undefined, role === 'owner', true);
  const idle = !preference && inKiosk() ? KIOSK_IDLE_MINUTES : preference;
  const readOnlyIdle = Boolean(detached || nativeIdleUntil);
  const nativeIdle = useNativeIdle(detached ? idle : preference, // the Waybar sign-out renews against the limit it arrived with (session.tsx)
    !!knownPerson && canLock && !mock && !token && (!waitingFor || waitingFor === 'screen_locked'),
    readOnlyIdle ? { until: nativeIdleUntil ?? 0 } : undefined);
  const requestingLock = useRef(false);
  const lockNow = () => {
    if (!nativeIdle) return lockPage();
    if (requestingLock.current) return;
    requestingLock.current = true;
    setNotificationLockPending(true);
    const cookie = csrfToken();
    const fallback = () => { if (cookie === csrfToken()) lockPage(); };
    void requestNativeScreenLock().then((locked) => {
      if (cookie !== csrfToken()) return;
      if (locked) heardScreenLocked();
      else fallback();
    }, fallback).finally(() => {
      requestingLock.current = false;
      setNotificationLockPending(false);
    });
  };
  useIdleLock(canLock && knownPerson && !waitingFor && !nativeIdle ? idle : 0, lockPage, !mock && !token && !waitingFor);
  const previewMenu = layout === 'desktop' && spacesOn;
  // A message about an alert or a request that stands under "Needs you" is not said twice.
  const openIds = new Set((feed.alerts ?? []).filter(alert => alert.state === 'open').map(alert => alert.id));
  const saidTwice = new Set(feed.notifications?.filter(item => item.alert_id && openIds.has(item.alert_id)).map(item => SERVER_PREFIX + item.id));
  const pendingIds = new Set(pending.map(action => action.id));
  const covered = new Set(notifications.filter(item => item.id.startsWith(ALERT_PREFIX) || saidTwice.has(item.id) || (item.actionId && pendingIds.has(item.actionId))).map(item => item.id));
  const privateHidden = !feed.scope || feed.unreachable;
  const alertAge = feed.alertsFetchedAt === undefined ? undefined : Math.floor((steadyNow() - feed.alertsFetchedAt) / 1000);
  const retryNotices = () => { hub.reloadAll(); feed.reload(); };
  const openNotice = (n: ShellNotification) => {
    markRead([n.id], true);
    go(n.href);
  };
  const alertsHref = showsNav('alerts', view, role) ? href.alerts : undefined;
  const menuBar: BarFacts | undefined = previewMenu ? {
    viewChoice, onViewChoice: setViewChoice,
    notices: { items: notifications, privateHidden, covered: mock ? new Set() : covered, state: 'ready', ageSeconds: alertAge, alertsHref, onRetry: retryNotices, onOpen: openNotice, onSetRead: markRead },
  } : undefined;
  const controlCentre = <QuickSettings role={role} view={view} viewChoice={viewChoice} onViewChoice={setViewChoice} />;
  const bell = (
    <NotificationBell
      items={notifications}
      now={hub.now}
      unavailable={privateHidden ? <NotificationRecovery onRetry={retryNotices} alertsHref={alertsHref} ageSeconds={alertAge} /> : undefined}
      onRetry={retryNotices}
      onOpen={openNotice}
      onSetRead={markRead}
      onReadAll={readAll}
      allHref={href.activity}
      alertsHref={alertsHref}
      settingsHref={href.setting('notifications')}
    />
  );
  const account = (
    <>
      <span className="dash-hide-compact">
        <PaletteTrigger onOpen={() => setPaletteOpen(true)} label="Search" />
      </span>
      {controlCentre}
      {bell}
      {mock && <span className="dash-demo-flag">Demo data</span>}
      {principal && (
        <span className="dash-who dash-hide-compact">
          {principal.id} <span className="om-hint">({principal.kind === 'agent' ? 'agent' : principal.role})</span>
        </span>
      )}
      <Button size="sm" variant="ghost" onClick={() => setLayout('desktop')} title="Switch to the desktop layout">
        Desktop view
      </Button>
      {canLock && <Button size="sm" variant="ghost" onClick={lockNow}>Lock now</Button>}
      <Button size="sm" variant="ghost" onClick={leave}>
        Sign out
      </Button>
    </>
  );
  const api: ShellApi = { openPalette, requestApp, view, role, layout, nav, go };

  if (display && !detached) return <ShellCtx.Provider value={api}>
    <main id="om-main"><StandaloneScreen load={display.load} /></main>
  </ShellCtx.Provider>;

  // Apps pinned on Home go in the dock (Home hides its own dock on the desktop).
  const pinnedIds = layout === 'desktop' ? (homeLayoutStore().load(person)?.pinned ?? []) : [];
  const dockApp = (a: (typeof apps)[number]): DockApp => ({ id: a.id, name: a.name ?? a.id, icon: a.icon, category: categorySlug(a.category), href: onBox(a) ? href.manage(a.id) : href.app(a.id) });
  const pinned: DockApp[] = pinnedIds.flatMap((id) => {
    const a = apps.find((x) => x.id === id);
    return a ? [dockApp(a)] : [];
  });
  const installedApps: DockApp[] = layout === 'desktop' ? apps.filter(onBox).map(dockApp) : [];
  // The strip's counts: real answers only. Nothing is drawn before GET /v1/nodes and GET /v1/actions first answer.
  const fleet = hub.nodes.data ? fleetCounts(nodes.map((n) => hub.nodeStatus(n))) : undefined;
  const waitingKnown = hub.actions.data !== undefined ? waiting : undefined;
  const machines = showsNav('nodes', view, role) ? nodes.map((n) => ({ id: n.node_id, name: n.hostname, status: hub.nodeStatus(n) })) : [];
  const waitingRequests = pending.map((a) => ({ id: a.id, type: a.type, appId: appIdOf(a.params) }));
  return (
    <ShellCtx.Provider value={api}>
      <StopProvider active={(spacesOn || detached === 'stop') && !mock} owner={role === 'owner'} showing={location.pathname === '/stop' || detached === 'stop'}>
      <div onClickCapture={onClickCapture} className={layout === 'desktop' && !detached ? 'dash-root dash-desktop' : 'dash-root'} data-jobs={jobsShown ? '' : undefined} style={jobsStackStyle(jobsShown)}>
        {detached && panelNeedsDesktop ? (
          <NativePanelFrame title={detached === 'controls' ? 'Control centre' : 'Stop'} focusClose>
            <p role="status">This result opens in the OneMind desktop. Close this panel, then use Search or Ask in the desktop to open it.</p>
          </NativePanelFrame>
        ) : detached === 'controls' ? (
          <NativePanelFrame title="Control centre"><BoxScreenProvider>
            <NativeControls boxName={boxName} viewChoice={viewChoice} onViewChoice={setViewChoice}
              onSearch={openPalette} onAsk={() => setAskOpen(true)} />
            {askOpen && <AskBar onClose={() => setAskOpen(false)} onOpenInDesktop={openInDesktop} />}
          </BoxScreenProvider></NativePanelFrame>
        ) : detached === 'stop' ? (
          <NativePanelFrame title="Stop"><StandaloneScreen load={stopScreen.load} /></NativePanelFrame>
        ) : layout === 'desktop' ? (
          <DesktopShell
            boxName={boxName}
            nav={nav}
            current={navId(location.pathname)}
            status={status}
            bell={bell}
            menuBar={menuBar}
            controlCentre={controlCentre}
            canStop={role === 'owner' && !mock}
            pinned={pinned}
            apps={installedApps}
            fleet={fleet}
            waiting={waitingKnown}
            canUseTrash={role === 'owner' || role === 'adult' || role === 'teen' || role === 'child'}
            machines={machines}
            commands={commands}
            onRunCommand={runCommand}
            onOpen={(link) => void go(link)}
            runBar={runBar}
            waitingRequests={waitingRequests}
            now={hub.now}
            weatherItem={apps.some((a) => a.id === 'weather' && a.installed) ? <MenuBarWeather /> : undefined}
            timeZone={Intl.DateTimeFormat().resolvedOptions().timeZone}
            person={principal ? { id: principal.id, role: principal.kind === 'agent' ? 'agent' : principal.role } : undefined}
            displayName={displayName}
            demo={mock}
            onSearch={() => setPaletteOpen(true)}
            askOpen={spacesOn && askOpen}
            onAskClose={() => setAskOpen(false)}
            onConsoleView={() => setLayout('console')}
            onSignOut={leave}
            onLock={canLock ? lockNow : undefined}
            onSwitchPerson={canLock && !onBoxScreen() ? switchPerson : undefined}
          >
            {children}
          </DesktopShell>
        ) : (
          <AppShell boxName={boxName} nav={nav} current={navId(location.pathname)} status={status} account={account}>
            {children}
          </AppShell>
        )}
        <CommandPalette
          open={paletteOpen && !panelNeedsDesktop}
          onClose={() => setPaletteOpen(false)}
          commands={commands}
          onSearch={setTipQuery}
          tipResults={tipResults}
          tipQuery={tipQuery}
          onRun={runCommand}
          recent={recent}
          state={hub.freshness === 'stale' || hub.freshness === 'offline' ? hub.freshness : hub.freshness === 'unknown' ? 'loading' : 'ready'}
          ageSeconds={hub.ageS}
        />
        {view !== 'simple' && <ActionJobs onShown={setJobsShown} />}
        {reviewDialog}
      </div>
      </StopProvider>
    </ShellCtx.Provider>
  );
}

function NativeControls(props: Omit<Parameters<typeof DetachedControlCentre>[0], 'network'>) {
  return <DetachedControlCentre {...props} network={useNetwork()} />;
}

/** The app a request is about, when it is an app request. */
function appIdOf(params: unknown): string | undefined {
  const id = (params as { app_id?: unknown } | null | undefined)?.app_id;
  return typeof id === 'string' ? id : undefined;
}

/** A palette command is offered when it leads to a screen this view shows (Pro screens: roles.ts). */
export function paletteShows(c: PaletteCommand, view: View, role?: string | null): boolean {
  if (!c.href) return true;
  const to = toRoute(c.href);
  return to === undefined || showsNav(pageIdFor(to.split('?')[0] ?? '/'), view, role);
}

/** Activity entries are needed by Home and Activity; computed once per actions answer. */
export function useActivity() {
  const hub = useHub();
  return useMemo(() => activityFrom(hub.actionList, hub.appName), [hub.actionList, hub.appName]);
}
