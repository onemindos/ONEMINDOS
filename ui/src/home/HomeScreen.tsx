// SPDX-License-Identifier: Apache-2.0
// Home as a launcher (IA §2.1, parity PU-04): wallpaper, greeting with time and a weather
// slot, a search bar that opens the command palette, the widget grid ("Needs you" first),
// the installed apps by category, and a dock of pinned apps. Renders from data it is given;
// every action is a callback the host maps to the API (P4). Layout is controlled: the host
// stores it per person.
import { useEffect, useId, useMemo, useState, type ReactNode } from 'react';
import { createPortal } from 'react-dom';
import './home.css';
import { Button } from '../components/Button';
import { Icon } from '../components/Icon';
import { StatusPill } from '../components/StatusPill';
import { cx } from '../lib/cx';
import { formatAgo, secondsSince } from '../lib/time';
import { AppGrid } from './AppGrid';
import { Dock } from './Dock';
import { clockText, dateText, greetingParts, summaryLine } from './greeting';
import type { HomeWallpaperId } from './homeTokens';
import { DEFAULT_LAYOUT, MAX_PINNED, dockApps, togglePin, type HomeLayout } from './layout';
import { CONNECTING, HubLine, hubView, NEVER_HEARD, notLoaded } from './HubLine';
import { nodeFreshness } from './parts';
import type { HomeApp, HomeData } from './types';
import { WidgetGallery } from './WidgetGallery';
import { WidgetGrid } from './WidgetGrid';
import { bodyState, DEFAULT_LINKS, type CanDecide, type HomeLinks, type WidgetContext } from './widgets';
import type { ActionSummary } from '../components/ApprovalCard';

/** A weather reading older than this is labelled with its age. */
export const WEATHER_STALE_S = 3600;

/**
 * Home's own generated wallpaper, or `'host'` when the app already paints one behind every
 * screen (the appearance settings layer); Home then adds none of its own.
 */
export type HomeWallpaper = HomeWallpaperId | 'host';

export interface HomeScreenProps {
  data: HomeData;
  /** Hub clock, ms epoch. */
  now: number;
  /** Hub time zone (IANA), for the greeting and clock. */
  timeZone: string;
  personName?: string;
  layout: HomeLayout;
  onLayoutChange: (next: HomeLayout) => void;
  wallpaper?: HomeWallpaper;
  canDecide: CanDecide;
  onApprove?: (a: ActionSummary) => void;
  onDeny?: (a: ActionSummary) => void;
  busy?: ReadonlySet<string>;
  /** Opens the command palette (UX-P3). Also bound to Ctrl/Cmd+K while Home is shown. */
  onOpenSearch?: () => void;
  /** A host can provide its own optional command bar. */
  commandBar?: ReactNode;
  links?: Partial<HomeLinks>;
  /** Start in edit mode (screenshots, tests). */
  initialEditing?: boolean;
  /** Show Home's own dock of pinned apps. Off when the host's frame already shows them (dashboard Desktop, D-016). */
  showDock?: boolean;
  /** Loads Home's data again: widgets that failed to load offer a Retry button when this is given. */
  onRetry?: () => void;
  /** Host content shown under the greeting and search, before the widgets ("is everything fine?", IA §2.1). */
  status?: ReactNode;
  /** Host content shown after the apps, at the end of Home (recent visits, IA §2.1). */
  footer?: ReactNode;
}

export function HomeWeather({ reading, now }: { reading: NonNullable<HomeData['weather']>; now: number }) {
  const age = secondsSince(reading.updated_at, now);
  return (
    <div className="omh-weather" role="group" aria-label="Weather">
      <span className="omh-weather-temp">{Math.round(reading.temp_c)}°</span>
      <span className="omh-weather-text">
        <span>{reading.summary}</span>
        <span className="omh-weather-src">
          {reading.source} · {age > WEATHER_STALE_S ? <StatusPill tone="warn" label={`as of ${formatAgo(age)}`} /> : formatAgo(age)}
        </span>
      </span>
    </div>
  );
}

export function HomeScreen({
  data,
  now,
  timeZone,
  personName,
  layout,
  onLayoutChange,
  wallpaper = 'tide',
  canDecide,
  onApprove,
  onDeny,
  busy,
  onOpenSearch,
  commandBar,
  links: linkOverrides,
  initialEditing = false,
  showDock = true,
  onRetry,
  status,
  footer,
}: HomeScreenProps) {
  const [editing, setEditing] = useState(initialEditing);
  const [galleryOpen, setGalleryOpen] = useState(false);
  const [announce, setAnnounce] = useState('');
  const widgetsHead = useId();
  const appsHead = useId();
  const links = useMemo(() => ({ ...DEFAULT_LINKS, ...linkOverrides }), [linkOverrides]);

  // The host says how the hub is. Connecting is not "the hub went quiet", and a hub that never
  // answered has no "last known state" to show at all.
  const hub = data.hub;
  const { live: hubLive, neverHeard, ago: hubAgo, tilesNow } = hubView(hub, now);
  const late = hub.state === 'late';

  useEffect(() => {
    if (!onOpenSearch) return;
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        onOpenSearch();
      }
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [onOpenSearch]);

  const change = (next: HomeLayout, msg: string) => {
    if (next !== layout) onLayoutChange(next);
    setAnnounce(msg);
  };

  const apps = data.apps.state === 'ready' ? data.apps.data.filter((a) => a.installed) : [];
  const nodes = data.nodes.state === 'ready' ? data.nodes.data : [];
  const waiting = data.approvals.state === 'ready' ? data.approvals.data.filter((a) => a.state === 'awaiting_approval').length : 0;
  const nodeStates = nodes.map((n) => nodeFreshness(n, tilesNow));
  const connecting = hub.state === 'connecting' && !hub.quiet;
  // For the first second Home says nothing about connecting; after a pause its last sentence stays until then.
  const blank = hub.state === 'connecting' && !!hub.quiet && !hub.held_at;
  const summary = connecting ? CONNECTING : summaryLine({
    waiting,
    staleNodes: nodeStates.filter((s) => s === 'stale').length,
    offlineNodes: nodeStates.filter((s) => s === 'offline').length,
    unhealthyApps: apps.filter((a) => a.status === 'unhealthy').length,
    hubLive,
    late,
    missing: [data.nodes, data.apps, data.approvals].some(notLoaded),
  });
  const aboutHub = !hubLive || connecting;

  const hrefFor = (a: HomeApp) => (hubLive && a.status === 'running' && a.open_url ? a.open_url : links.app(a.id));
  const ctx: WidgetContext = { data, now: tilesNow, clock: now, hubLive, hubState: hub.state, hubAgo, canDecide, onApprove, onDeny, busy, links, showSource: editing, onRetry };
  const docked = dockApps(layout, apps);
  const appsBody = bodyState(data.apps, ctx);

  return (
    <div className={cx('omh-home', editing && 'omh-editing')}>
      {/* In <body>, not here: in some browsers a fixed layer inside the page's container (om-page) covers only the page. */}
      {wallpaper !== 'host' && createPortal(<div className={cx('omh-wall', `omh-wall-${wallpaper}`)} aria-hidden="true" />, document.body)}

      <header className="omh-hero">
        <div className="omh-hero-text">
          <p className="omh-date">
            <time dateTime={new Date(now).toISOString()}>
              {dateText(now, timeZone)} · {clockText(now, timeZone)}
            </time>
          </p>
          <h1 className="omh-greeting">{greetingHeading(now, timeZone, personName)}</h1>
          <p className="omh-summary">
            <HubLine state={hub.state}>
              {neverHeard ? (
                <>
                  <strong>{NEVER_HEARD.lead}</strong> {NEVER_HEARD.rest}
                </>
              ) : (
                aboutHub && summary
              )}
            </HubLine>
            {!aboutHub && !blank && summary}
          </p>
          {neverHeard && onRetry && <Button size="sm" variant="secondary" icon="updates" className="omh-again" onClick={onRetry}>Try again</Button>}
        </div>
        {data.weather && <HomeWeather reading={data.weather} now={now} />}
      </header>

      {commandBar === undefined ? <button type="button" className="omh-search" onClick={onOpenSearch} disabled={!onOpenSearch} aria-keyshortcuts="Control+K Meta+K">
        <Icon name="search" size={20} />
        <span className="omh-search-text">Search apps, nodes and settings, or request something</span>
        <kbd className="omh-kbd" aria-hidden="true">
          Ctrl K
        </kbd>
      </button> : commandBar}

      {!hubLive && !neverHeard && (
        <div className={cx('omh-banner', late ? 'om-tone-warn' : 'om-tone-neutral')}>
          <Icon name="alert" size={18} />
          <span>
            <strong>{late ? 'The hub is slow to answer.' : 'The hub is not answering.'}</strong>{' '}
            {`Showing the last known state from ${hubAgo}. Nothing below is live, and decisions wait until it is back.`}
          </span>
        </div>
      )}

      {status}

      <section className="omh-section" aria-labelledby={widgetsHead}>
        <div className="omh-section-head">
          <h2 id={widgetsHead}>Overview</h2>
          <div className="omh-section-actions">
            {editing && (
              <>
                <Button size="sm" icon="plus" onClick={() => setGalleryOpen(true)}>
                  Add widget
                </Button>
                <Button size="sm" variant="ghost" onClick={() => change({ ...DEFAULT_LAYOUT, pinned: layout.pinned }, 'Widgets reset to the default layout.')}>
                  Reset
                </Button>
              </>
            )}
            <Button size="sm" variant={editing ? 'primary' : 'secondary'} icon={editing ? 'check' : 'settings'} aria-pressed={editing} onClick={() => setEditing((e) => !e)}>
              {editing ? 'Done' : 'Edit Home'}
            </Button>
          </div>
        </div>
        {editing && <p className="omh-edit-hint">Drag a widget, or use its arrows. Pick S, M or L to resize. Changes are saved for you only.</p>}
        <WidgetGrid layout={layout} onChange={change} editing={editing} ctx={ctx} />
      </section>

      <section className="omh-section" aria-labelledby={appsHead}>
        <div className="omh-section-head">
          <h2 id={appsHead}>Your apps</h2>
          <a href={links.apps}>Market</a>
        </div>
        {appsBody.kind === 'missing' && <p className="om-hint">Not loaded yet.</p>}
        {appsBody.kind === 'loading' && (
          <div className="omh-appgrid omh-appgrid-skel" role="status">
            <span className="om-visually-hidden">Loading apps</span>
            {Array.from({ length: 6 }, (_, i) => (
              <span key={i} className="omh-skel omh-skel-app" />
            ))}
          </div>
        )}
        {appsBody.kind === 'error' && (
          <div className="omh-banner om-tone-bad" role="alert">
            <Icon name="alert" size={18} />
            <span>
              <strong>Apps could not be loaded.</strong> {appsBody.message} <code>{appsBody.error}</code>
            </span>
          </div>
        )}
        {data.apps.state === 'ready' &&
          (apps.length ? (
            <AppGrid apps={apps} hubLive={hubLive} editing={editing} pinned={layout.pinned} onTogglePin={(id) => change(togglePin(layout, id), layout.pinned.includes(id) ? 'Removed from the dock.' : 'Added to the dock.')} hrefFor={hrefFor} marketHref={links.apps} pinsFull={layout.pinned.length >= MAX_PINNED} />
          ) : (
            <div className="omh-apps-none">
              <p className="omh-empty-title">No apps yet</p>
              <p className="om-hint">Pick one from the Market. Installing is a request you approve.</p>
              <p className="om-hint">
                Or from a terminal: <code>onemind apps install &lt;id&gt;</code>
              </p>
              <a className="om-btn om-btn-primary" href={links.apps}>
                Browse the Market
              </a>
            </div>
          ))}
      </section>

      {footer}

      {showDock && <Dock apps={docked} layout={layout} editing={editing} hubLive={hubLive} hrefFor={hrefFor} appsHref={links.apps} onChange={change} />}

      <WidgetGallery open={galleryOpen} onClose={() => setGalleryOpen(false)} data={data} layout={layout} onAdd={change} />
      <p className="om-visually-hidden" role="status" aria-live="polite">
        {announce}
      </p>
    </div>
  );
}

/** "Good afternoon," then the name in its own span: on a phone the name drops to the second line. */
function greetingHeading(now: number, timeZone: string, name?: string) {
  const { hello, who } = greetingParts(now, timeZone, name);
  if (!who) return hello;
  return (
    <>
      <span className="omh-greeting-hello">{hello},</span> <span className="omh-greeting-name">{who}</span>
    </>
  );
}
