// SPDX-License-Identifier: Apache-2.0
import { useContext, useEffect, useId, useRef, useState, type ReactNode, type Ref } from 'react';
import { BrandMark, Button, Dialog, Icon, type IconName } from '@onemind/ui';
import { useHub } from '../data/hub';
import { usePoll } from '../lib/hooks';
import { useSignedIn } from '../session';
import { useBoxScreen, type BoxScreen } from './boxScreen';
import { ModeDisplay } from './modeDisplay';
import { ModeChip } from './modes/ModeControls';
import { href } from './routes';
import { SpaceDisplayContext } from './spaceDisplay';
import { routeFor } from './wm/ScreenRoutes';
import { WORKSPACES } from './wm/store';
import { QuickExtraContext } from './quick/quickExtra';
import './preview-menu-bar.css';

interface FrontWindow {
  id: string;
  /** Empty while the app's name is not known yet. */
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
  demo?: boolean;
  attention?: boolean;
  canStop?: boolean;
  onSearch: () => void;
  front?: FrontWindow;
  /** Receives the place in the bar where the current Space puts its name and menu. */
  spaceSlot?: Ref<HTMLDivElement>;
}

type Sheet = 'spaces' | 'voice' | 'stop';
const titles: Record<Sheet, string> = { spaces: 'Spaces', voice: 'Voice', stop: 'Stop' };

export function PreviewMenuBar({
  workspace, onSwitchWorkspace, clock, controlCentre, notifications, account,
  demo, attention, canStop, onSearch, front, spaceSlot,
}: PreviewMenuBarProps) {
  const [sheet, setSheet] = useState<Sheet>();
  const close = () => setSheet(undefined);
  const showSpaces = () => setSheet('spaces');
  const savedSpaceName = useContext(SpaceDisplayContext);
  const spaceName = savedSpaceName ?? (workspace === 0 ? 'Home' : `Workspace ${workspace + 1}`);
  const modeName = useContext(ModeDisplay);
  const modeLabel = modeName ? `Mode: ${modeName}` : 'Mode';
  // Demo data has no saved spaces to open, so the bar keeps its own workspace chooser there.
  const spaces = !demo && routeFor('/spaces') ?'/spaces?chooser=1' : undefined;
  const overview = spaces ? '/spaces?show=overview' : routeFor('/overview') ? '/overview' : href.home;
  const modes = routeFor('/modes') ? '/modes' : undefined;
  const ask = routeFor('/ask') ? '/ask' : undefined;
  const stop = routeFor('/stop') ? '/stop' : undefined;

  // The current Space, with everything a person can do with it, stays beside the window menu. Other shortcuts live in Control Centre.
  const shortcuts = <section className="qs-sec dsk-quick-links" aria-labelledby="qs-places">
    <h3 id="qs-places" className="qs-title">Go to</h3>
    <ul className="dsk-quick-list">
      {modes && <li><a className="dsk-quick-link" href={modes}><Icon name="gauge" size={16} /><span>{modeLabel}</span></a></li>}
      <li>{spaces
        ? <a className="dsk-quick-link" href={spaces}><Icon name="apps" size={16} /><span>{`Spaces: ${spaceName}`}</span></a>
        : <button type="button" className="dsk-quick-link" onClick={showSpaces} aria-haspopup="dialog"><Icon name="apps" size={16} /><span>{`Spaces: ${spaceName}`}</span></button>}</li>
      <li>{ask
        ? <a className="dsk-quick-link" href={ask}><Icon name="agent" size={16} /><span>Ask</span></a>
        : <button type="button" className="dsk-quick-link" onClick={onSearch} aria-haspopup="dialog"><Icon name="agent" size={16} /><span>Ask</span></button>}</li>
      <li><button type="button" className="dsk-quick-link" onClick={onSearch} aria-haspopup="dialog"><Icon name="search" size={16} /><span>Search</span></button></li>
      <li><button type="button" className="dsk-quick-link" onClick={() => setSheet('voice')} aria-haspopup="dialog"><Icon name="microphone" size={16} /><span>Voice</span></button></li>
    </ul>
    <MoreStatus demo={demo} />
  </section>;

  return <>
    <div className="dsk-preview-group dsk-preview-you" role="group" aria-label="You">
      <a className="dsk-preview-control dsk-preview-brand" href={overview} aria-label="OneMind">
        <BrandMark size={19} />
        <span className="dsk-preview-wide-text">OneMind</span>
        {attention && <span className="dsk-preview-attention" aria-hidden="true" />}
      </a>
      {/* The Space's name and its menu: the Space draws them here (spaces/SpaceMenu.tsx). */}
      {spaces && <div className="dsk-space-slot" ref={spaceSlot} />}
      <ModeChip className="dsk-preview-control dsk-preview-chip dsk-preview-mode" />
      {front && <AppMenu key={front.id} {...front} />}
    </div>
    <PlaceStatus demo={demo} />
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
      {sheet === 'voice' && <p>Voice is not connected yet.</p>}
      {sheet === 'stop' && <>
        <p>The Stop panel is not connected yet.</p>
        {canStop && <a href={href.setting('agents')} onClick={close}>Open the agent kill switch</a>}
      </>}
    </Dialog>
  </>;
}

/** Below this many percent the battery is a warning. */
const LOW_BATTERY = 15;
const NETWORKS: Record<NonNullable<BoxScreen['network']>, { icon: IconName; word: string }> = {
  wired: { icon: 'ethernet', word: 'Wired' }, wifi: { icon: 'wifi', word: 'Wi-Fi' }, offline: { icon: 'wifi-off', word: 'Not connected' },
};

/** The connection to the hub; on the box's own screen the network and the battery stand there while the hub answers. */
function PlaceStatus({ demo }: { demo?: boolean }) {
  const { freshness } = useHub();
  const box = useBoxScreen();
  const network = box?.network ? NETWORKS[box.network] : undefined;
  const online = demo ? 'Demo data' : { live: 'Online', stale: 'Stale', offline: 'Offline', unknown: 'Connecting' }[freshness];
  return <div className="dsk-preview-group dsk-preview-place" role="group" aria-label="Your place">
    {(!network || freshness !== 'live') && <span className="dsk-preview-fact" title={demo ? online : `Hub: ${online}`} data-live={!demo && freshness === 'live' || undefined}>
      <span className="dsk-preview-hub-dot" aria-hidden="true" /><span className="dsk-preview-hub-label">{box ? `Hub: ${online}` : online}</span>
    </span>}
    {network && <span className="dsk-preview-fact" title={`Network: ${network.word}`}><Icon name={network.icon} size={16} label={`Network: ${network.word}`} /></span>}
    {box?.battery && <Battery {...box.battery} />}
  </div>;
}

function Battery({ percent, charging }: NonNullable<BoxScreen['battery']>) {
  const low = percent < LOW_BATTERY;
  const icon: IconName = charging ? 'battery-charging' : low ? 'battery-warning' : percent < 40 ? 'battery-low' : percent < 75 ? 'battery-medium' : 'battery-full';
  return <span className="dsk-preview-fact dsk-preview-battery" data-low={low || undefined} title={`Battery: ${percent}%${charging ? ', charging' : ''}`}>
    <Icon name={icon} size={18} label={charging ? 'Battery, charging' : 'Battery'} />
    <span>{percent}%</span>
    {/* Always there, so a screen reader hears the warning when it appears; without the number, so it hears it once. */}
    <span role="status">{low ? (charging ? 'Battery low' : 'Battery low, plug in') : ''}</span>
  </span>;
}

/** The mesh and power readings, moved out of the bar into the quick-settings panel. */
function MoreStatus({ demo }: { demo?: boolean }) {
  const { api } = useSignedIn();
  const mesh = usePoll(() => demo ? Promise.resolve(undefined) : api.meshView?.() ?? Promise.resolve(undefined), 30_000);
  const ups = usePoll(() => demo ? Promise.resolve(undefined) : api.ups?.() ?? Promise.resolve(undefined), 30_000);
  const meshState = !mesh.error && mesh.data ? mesh.data.control.state : undefined;
  const power = !ups.error && ups.data?.present ? ups.data : undefined;
  const powerLabel = power && ({ online: 'On mains power', on_battery: 'On battery', low_battery: 'Battery low', unknown: 'UPS status unknown', none: 'No UPS' }[power.state]);
  if (!meshState && !powerLabel) return null;
  return <ul className="dsk-quick-list dsk-quick-facts" aria-label="Box status">
    {meshState && <li className="dsk-quick-fact"><Icon name="hub" size={16} /><span>{meshState === 'up' ? 'Mesh up' : meshState === 'down' ? 'Mesh down' : 'Mesh off'}</span></li>}
    {powerLabel && <li className="dsk-quick-fact"><Icon name="battery" size={16} /><span>{powerLabel}{power?.battery_percent != null ? `, ${power.battery_percent}%` : ''}</span></li>}
  </ul>;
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
      aria-expanded={open} aria-controls={menuId} onClick={() => setOpen(!open)} aria-label={title ? `${title} window menu` : 'Window menu'}>
      <span>{title}</span><Icon className="dsk-preview-chevron" name="chevron" size={13} />
    </button>
    <div id={menuId} className="dsk-menu" role="group" aria-label={title ? `${title} window commands` : 'Window commands'} hidden={!open}>
      <button type="button" className="dsk-menu-item" onClick={() => run(onMinimise)}>Minimise</button>
      {onMaximise && <button type="button" className="dsk-menu-item" onClick={() => run(onMaximise)}>{maximised ? 'Restore' : 'Maximise'}</button>}
      <button type="button" className="dsk-menu-item" onClick={() => run(onClose)}>Close window</button>
    </div>
  </div>;
}
