// SPDX-License-Identifier: Apache-2.0
import { useContext, useEffect, useId, useRef, useState, type ReactNode } from 'react';
import { BrandMark, Button, Dialog, Icon } from '@onemind/ui';
import { useHub } from '../data/hub';
import { usePoll } from '../lib/hooks';
import { useSignedIn } from '../session';
import { ModeDisplay } from './modeDisplay';
import { href } from './routes';
import { SpaceDisplayContext } from './spaceDisplay';
import { routeFor } from './wm/ScreenRoutes';
import { WORKSPACES } from './wm/store';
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
  demo?: boolean;
  attention?: boolean;
  canStop?: boolean;
  onSearch: () => void;
  front?: FrontWindow;
}

type Sheet = 'mode' | 'spaces' | 'voice' | 'stop';
const titles: Record<Sheet, string> = { mode: 'Mode', spaces: 'Spaces', voice: 'Voice', stop: 'Stop' };

export function PreviewMenuBar({
  workspace, onSwitchWorkspace, clock, controlCentre, notifications, account,
  demo, attention, canStop, onSearch, front,
}: PreviewMenuBarProps) {
  const [sheet, setSheet] = useState<Sheet>();
  const close = () => setSheet(undefined);
  const showSpaces = () => setSheet('spaces');
  const spaceName = useContext(SpaceDisplayContext) ?? (workspace === 0 ? 'Home' : `Workspace ${workspace + 1}`);
  const modeName = useContext(ModeDisplay);
  const modeContents = <><span className="dsk-preview-wide-text">{modeName ?? 'Mode'}</span><Icon name="gauge" size={14} /></>;
  const modeLabel = modeName ? `Mode: ${modeName}` : 'Mode';
  // Demo data has no saved spaces to open, so the bar keeps its own workspace chooser there.
  const spaces = !demo && routeFor('/spaces') ?'/spaces?chooser=1' : undefined;
  const overview = spaces ? '/spaces?show=overview' : routeFor('/overview') ? '/overview' : href.home;
  const modes = routeFor('/modes') ? '/modes' : undefined;
  const ask = routeFor('/ask') ? '/ask' : undefined;
  const stop = routeFor('/stop') ? '/stop' : undefined;

  return <>
    <div className="dsk-preview-group dsk-preview-you" role="group" aria-label="You">
      <a className="dsk-preview-control dsk-preview-brand" href={overview} aria-label="OneMind">
        <BrandMark size={19} />
        <span className="dsk-preview-wide-text">OneMind</span>
        {attention && <span className="dsk-preview-attention" aria-hidden="true" />}
      </a>
      {modes
        ? <a className="dsk-preview-control dsk-preview-chip" href={modes} aria-label={modeLabel}>{modeContents}</a>
        : <button type="button" className="dsk-preview-control dsk-preview-chip" onClick={() => setSheet('mode')} aria-label={modeLabel} aria-haspopup="dialog">{modeContents}</button>}
      {spaces
        ? <a className="dsk-preview-control dsk-preview-current" href={spaces} aria-label={`Current space: ${spaceName}`}><span>{spaceName}</span><Icon className="dsk-preview-chevron" name="chevron" size={13} /></a>
        : <button type="button" className="dsk-preview-control dsk-preview-current" onClick={showSpaces} aria-haspopup="dialog" aria-label={`Current space: ${spaceName}`}>
            <span>{spaceName}</span><Icon className="dsk-preview-chevron" name="chevron" size={13} />
          </button>}
      {front && <AppMenu key={front.title} {...front} />}
    </div>
    <PlaceStatus demo={demo} />
    <div className="dsk-preview-group dsk-preview-tools" role="group" aria-label="Tools">
      {spaces
        ? <a className="dsk-preview-control" href={spaces} aria-label="Spaces" title="Spaces"><Icon name="apps" size={16} /></a>
        : <button type="button" className="dsk-preview-control" onClick={showSpaces} aria-label="Spaces" title="Spaces" aria-haspopup="dialog"><Icon name="apps" size={16} /></button>}
      {ask
        ? <a className="dsk-preview-control" href={ask} aria-label="Ask" title="Ask"><Icon name="agent" size={16} /></a>
        : <button type="button" className="dsk-preview-control" onClick={onSearch} aria-label="Ask" title="Ask" aria-haspopup="dialog"><Icon name="agent" size={16} /></button>}
      <button type="button" className="dsk-preview-control" onClick={onSearch} aria-label="Search" title="Search" aria-haspopup="dialog"><Icon name="search" size={16} /></button>
      <button type="button" className="dsk-preview-control dsk-preview-voice" onClick={() => setSheet('voice')} aria-label="Voice" title="Voice" aria-haspopup="dialog"><Icon name="microphone" size={16} /></button>
      {controlCentre}
      {account}
    </div>
    <div className="dsk-preview-group dsk-preview-alerts" role="group" aria-label="Alerts">
      {notifications}
      {clock}
      {stop
        ? <a className="dsk-preview-control dsk-preview-stop" href={stop}>STOP</a>
        : <button type="button" className="dsk-preview-control dsk-preview-stop" onClick={() => setSheet('stop')} aria-haspopup="dialog">STOP</button>}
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

function PlaceStatus({ demo }: { demo?: boolean }) {
  const { api } = useSignedIn();
  const { freshness } = useHub();
  const mesh = usePoll(() => demo ? Promise.resolve(undefined) : api.meshView?.() ?? Promise.resolve(undefined), 30_000);
  const ups = usePoll(() => demo ? Promise.resolve(undefined) : api.ups?.() ?? Promise.resolve(undefined), 30_000);
  const meshState = !mesh.error && mesh.data ? mesh.data.control.state : undefined;
  const power = !ups.error && ups.data?.present ? ups.data : undefined;
  const powerLabel = power && ({ online: 'On mains power', on_battery: 'On battery', low_battery: 'Battery low', unknown: 'UPS status unknown', none: 'No UPS' }[power.state]);
  const online = demo ? 'Demo data' : { live: 'Online', stale: 'Stale', offline: 'Offline', unknown: 'Connecting' }[freshness];
  return <div className="dsk-preview-group dsk-preview-place" role="group" aria-label="Your place">
    {/* TODO(spaces): omit weather until the hub offers a weather reading for this place. */}
    {meshState && <span className="dsk-preview-fact" title={`Mesh ${meshState}`}>
      <Icon name="hub" size={16} /><span className="dsk-preview-wide-text">{meshState === 'up' ? 'Mesh up' : meshState === 'down' ? 'Mesh down' : 'Mesh off'}</span>
    </span>}
    {powerLabel && <span className="dsk-preview-fact" title={powerLabel}>
      <Icon name="battery" size={16} label={powerLabel} />{power?.battery_percent != null && <span className="dsk-preview-wide-text">{power.battery_percent}%</span>}
    </span>}
    <span className="dsk-preview-fact" title={demo ? online : `Hub: ${online}`} data-live={!demo && freshness === 'live' || undefined}>
      <span className="dsk-preview-hub-dot" aria-hidden="true" /><span className="dsk-preview-hub-label">{online}</span>
    </span>
  </div>;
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
