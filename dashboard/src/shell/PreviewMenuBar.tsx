// SPDX-License-Identifier: Apache-2.0
import { useContext, useEffect, useId, useRef, useState, type ReactNode } from 'react';
import { BrandMark, Button, Dialog, Icon, WEATHER_STALE_S, formatAgo, secondsSince, type IconName } from '@onemind/ui';
import { useMenuWeather } from '../apps/weather/MenuBarWeather';
import { useHub } from '../data/hub';
import { usePoll } from '../lib/hooks';
import { useSignedIn } from '../session';
import { ModeDisplay } from './modeDisplay';
import { href } from './routes';
import { SpaceDisplayContext } from './spaceDisplay';
import { routeFor } from './wm/ScreenRoutes';
import { WORKSPACES } from './wm/store';
import { QuickExtraContext } from './quick/quickExtra';
import './preview-menu-bar.css';

interface FrontWindow {
  title: string;
  maximised: boolean;
  onMinimise: () => void;
  onMaximise?: () => void;
  onClose: () => void;
}

interface PreviewMenuBarProps {
  workspace: number;
  onSwitchWorkspace: (workspace: number) => void;
  clock: ReactNode;
  controlCentre: ReactNode;
  notifications: ReactNode;
  account: ReactNode;
  weatherInstalled: boolean;
  demo?: boolean;
  attention?: boolean;
  canStop?: boolean;
  onSearch: () => void;
  front?: FrontWindow;
}

type Sheet = 'mode' | 'spaces' | 'voice' | 'stop';
const titles: Record<Sheet, string> = { mode: 'Mode', spaces: 'Spaces', voice: 'Voice', stop: 'Stop' };

export function PreviewMenuBar({
  workspace, onSwitchWorkspace, clock, controlCentre, notifications, account, weatherInstalled,
  demo, attention, canStop, onSearch, front,
}: PreviewMenuBarProps) {
  const [sheet, setSheet] = useState<Sheet>();
  const close = () => setSheet(undefined);
  const showSpaces = () => setSheet('spaces');
  const spaceName = useContext(SpaceDisplayContext) ?? (workspace === 0 ? 'Home' : `Workspace ${workspace + 1}`);
  const modeName = useContext(ModeDisplay);
  const modeLabel = modeName ? `Mode: ${modeName}` : 'Mode';
  // Demo data has no saved spaces to open, so the bar keeps its own workspace chooser there.
  const spaces = !demo && routeFor('/spaces') ?'/spaces?chooser=1' : undefined;
  const overview = spaces ? '/spaces?show=overview' : routeFor('/overview') ? '/overview' : href.home;
  const modes = routeFor('/modes') ? '/modes' : undefined;
  const ask = routeFor('/ask') ? '/ask' : undefined;
  const stop = routeFor('/stop') ? '/stop' : undefined;
  const { freshness, now } = useHub();
  const facts = usePlaceFacts(weatherInstalled, now, demo);
  const hub = demo ? 'Demo data' : {
    live: 'Hub responding', stale: 'Hub updates delayed', offline: 'Hub updates unavailable', unknown: 'Connecting to hub',
  }[freshness];

  const shortcuts = <section className="qs-sec dsk-quick-links" aria-labelledby="qs-places">
    <h3 id="qs-places" className="qs-title">Go to</h3>
    <ul className="dsk-quick-list">
      <li>{modes
        ? <a className="dsk-quick-link" href={modes}><Icon name="gauge" size={16} /><span>{modeLabel}</span></a>
        : <button type="button" className="dsk-quick-link" onClick={() => setSheet('mode')} aria-haspopup="dialog"><Icon name="gauge" size={16} /><span>{modeLabel}</span></button>}</li>
      <li>{spaces
        ? <a className="dsk-quick-link" href={spaces}><Icon name="apps" size={16} /><span>{`Spaces: ${spaceName}`}</span></a>
        : <button type="button" className="dsk-quick-link" onClick={showSpaces} aria-haspopup="dialog"><Icon name="apps" size={16} /><span>{`Spaces: ${spaceName}`}</span></button>}</li>
      <li>{ask
        ? <a className="dsk-quick-link" href={ask}><Icon name="agent" size={16} /><span>Ask</span></a>
        : <button type="button" className="dsk-quick-link" onClick={onSearch} aria-haspopup="dialog"><Icon name="agent" size={16} /><span>Ask</span></button>}</li>
      <li><button type="button" className="dsk-quick-link" onClick={onSearch} aria-haspopup="dialog"><Icon name="search" size={16} /><span>Search</span></button></li>
      <li><button type="button" className="dsk-quick-link" onClick={() => setSheet('voice')} aria-haspopup="dialog"><Icon name="microphone" size={16} /><span>Voice</span></button></li>
    </ul>
    {!demo && <ul className="dsk-quick-list dsk-quick-facts" aria-label="Box status">
      {facts.map(({ icon, detail }) => <li key={icon} className="dsk-quick-fact"><Icon name={icon} size={16} /><span>{detail}</span></li>)}
      <li className="dsk-quick-fact"><Icon name="network" size={16} /><span>{hub}</span></li>
    </ul>}
  </section>;

  return <>
    <div className="dsk-preview-group dsk-preview-you" role="group" aria-label="You">
      <a className="dsk-preview-control dsk-preview-brand" href={overview} aria-label="OneMind">
        <BrandMark size={19} />
        <span className="dsk-preview-wide-text">OneMind</span>
        {attention && <span className="dsk-preview-attention" aria-hidden="true" />}
      </a>
      {front && <AppMenu key={front.title} {...front} />}
    </div>
    <div className="dsk-preview-group dsk-preview-place" role="group" aria-label="Your place">
      {facts.map(({ icon, detail, summary }) => summary && <span key={icon} className="dsk-preview-fact dsk-preview-telemetry" aria-label={detail} role="img" title={detail}>
        <Icon name={icon} size={14} /><span>{summary}</span>
      </span>)}
      <span className="dsk-preview-fact" title={hub} data-live={!demo && freshness === 'live' || undefined}>
        <span className="dsk-preview-hub-dot" aria-hidden="true" /><span className="dsk-preview-hub-label">{hub}</span>
      </span>
    </div>
    <div className="dsk-preview-group dsk-preview-alerts" role="group" aria-label="Alerts">
      {notifications}
      {clock}
      {stop
        ? <a className="dsk-preview-control dsk-preview-stop" href={stop}>STOP</a>
        : <button type="button" className="dsk-preview-control dsk-preview-stop" onClick={() => setSheet('stop')} aria-haspopup="dialog">STOP</button>}
    </div>
    <div className="dsk-preview-group dsk-preview-tools" role="group" aria-label="Tools">
      <QuickExtraContext.Provider value={shortcuts}>{controlCentre}</QuickExtraContext.Provider>
      {account}
    </div>

    <Dialog open={sheet !== undefined} onClose={close} title={sheet ? titles[sheet] : ''}>
      {sheet === 'spaces' && <div className="dsk-preview-space-list">
        {Array.from({ length: WORKSPACES }, (_, index) => (
          <Button key={index} variant={index === workspace ? 'primary' : 'ghost'} onClick={() => { close(); onSwitchWorkspace(index); }}>
            {index === 0 ? 'Home' : `Workspace ${index + 1}`}
          </Button>
        ))}
      </div>}
      {/* TODO(spaces): read hub mode in D5, connect Legacy in D7, and open the confirmed stop panel in D8. */}
      {sheet === 'mode' && <p>Hub modes are not connected yet.</p>}
      {sheet === 'voice' && <p>Voice is not connected yet.</p>}
      {sheet === 'stop' && <>
        <p>The Stop panel is not connected yet.</p>
        {canStop && <a href={href.setting('agents')} onClick={close}>Open the agent kill switch</a>}
      </>}
    </Dialog>
  </>;
}

/** The bar and Control Centre share a single set of reads. */
function usePlaceFacts(weatherInstalled: boolean, now: number, demo?: boolean): { icon: IconName; detail: string; summary?: string }[] {
  const { api } = useSignedIn();
  const weather = useMenuWeather(weatherInstalled && !demo);
  const mesh = usePoll(() => demo ? Promise.resolve(undefined) : api.meshView?.() ?? Promise.resolve(undefined), 30_000);
  const ups = usePoll(() => demo ? Promise.resolve(undefined) : api.ups?.() ?? Promise.resolve(undefined), 30_000);
  if (demo) return [];
  const obs = weather?.sensor_configured ? weather.observation : undefined;
  const weatherAge = obs ? secondsSince(obs.observed_at, now) : NaN;
  const temperature = obs && Number.isFinite(weatherAge) ? `${Math.round(obs.temp_c)} °C` : undefined;
  const freshWeather = weatherAge <= WEATHER_STALE_S;
  const weatherDetail = temperature
    ? `Outdoor sensor: ${temperature} · ${freshWeather ? '' : 'stale, '}${formatAgo(weatherAge)}`
    : weather === undefined ? 'Loading weather…' : weather?.sensor_configured ? 'Outdoor sensor reading unavailable' : 'Outdoor weather unavailable';

  const meshState = mesh.error ? undefined : mesh.data?.control.state;
  const meshDetail = meshState ? { up: 'Mesh controller reachable', down: 'Mesh controller unreachable', off: 'Mesh off' }[meshState]
    : mesh.loading ? 'Checking mesh…' : 'Mesh status unavailable';
  const meshSummary = meshState && { up: 'Mesh control up', down: 'Mesh control down', off: 'Mesh off' }[meshState];

  const power = ups.error ? undefined : ups.data;
  const charge = power?.battery_percent == null ? '' : `, ${power.battery_percent}%`;
  const powerState = power && (power.present ? power.state : 'none');
  const powerLabel = powerState && {
    online: 'On mains power', on_battery: 'On battery', low_battery: 'Battery low', none: undefined, unknown: undefined,
  }[powerState];
  const powerSummary = powerLabel && `${powerLabel}${charge}`;
  const powerDetail = powerSummary ?? (powerState === 'none' ? 'No UPS' : ups.loading ? 'Checking UPS…' : 'UPS status unavailable');

  return [
    { icon: 'sun', detail: weatherDetail, summary: freshWeather ? temperature : undefined },
    { icon: 'hub', detail: meshDetail, summary: meshSummary },
    { icon: 'battery', detail: powerDetail, summary: powerSummary },
  ];
}

function AppMenu({ title, maximised, onMinimise, onMaximise, onClose }: FrontWindow) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const menuId = useId();

  useEffect(() => {
    if (!open) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== 'Escape') return;
      event.preventDefault();
      setOpen(false);
      trigger.current?.focus();
    };
    const onClick = (event: PointerEvent) => {
      if (!ref.current?.contains(event.target as Node)) setOpen(false);
    };
    window.addEventListener('keydown', onKey, true);
    document.addEventListener('pointerdown', onClick);
    return () => {
      window.removeEventListener('keydown', onKey, true);
      document.removeEventListener('pointerdown', onClick);
    };
  }, [open]);

  function run(action: () => void) {
    setOpen(false);
    trigger.current?.focus();
    action();
  }

  return <div className="dsk-preview-app" ref={ref} onBlur={event => {
    if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setOpen(false);
  }}>
    <button type="button" className="dsk-preview-control dsk-preview-app-button" ref={trigger}
      aria-expanded={open} aria-controls={menuId} onClick={() => setOpen(!open)} aria-label={`${title} window menu`}>
      <span>{title}</span><Icon className="dsk-preview-chevron" name="chevron" size={13} />
    </button>
    <div id={menuId} className="dsk-menu" role="group" aria-label={`${title} window commands`} hidden={!open}>
      <button type="button" className="dsk-menu-item" onClick={() => run(onMinimise)}>Minimise</button>
      {onMaximise && <button type="button" className="dsk-menu-item" onClick={() => run(onMaximise)}>{maximised ? 'Restore' : 'Maximise'}</button>}
      <button type="button" className="dsk-menu-item" onClick={() => run(onClose)}>Close window</button>
    </div>
  </div>;
}
