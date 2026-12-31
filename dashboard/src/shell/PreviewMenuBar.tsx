// SPDX-License-Identifier: Apache-2.0
// The menu bar of the Spaces desktop. Left: OneMind, the Space, the app in front. Right: how the box is, the control
// centre, STOP, the clock with the messages. The person is in the OneMind menu. Everything is a button with its own panel (bar/barItem.tsx).
import { useContext, useState, type Ref } from 'react';
import { Dialog } from '@onemind/ui';
import { AppItems, useBarApps } from './bar/appItems';
import { AppMenu, type FrontWindow } from './bar/AppMenu';
import { BarItem } from './bar/barItem';
import { ControlCentre, type ControlCentreProps } from './bar/ControlCentre';
import { NotificationItem, type Notices } from './bar/NotificationItem';
import { OneMindMenu, type RecentApp } from './bar/OneMindMenu';
import { Row } from './bar/parts';
import { StopItem } from './bar/StopItem';
import { BatteryItem, HealthItem, NetworkItem, SoundItem, useNetwork } from './bar/StatusItems';
import { href } from './routes';
import { StripBridge } from './bar/StripBridge';
import { SpaceDisplayContext } from './spaceDisplay';
import { routeFor } from './wm/ScreenRoutes';
import { WORKSPACES } from './wm/store';
import './preview-menu-bar.css';

/** What the shell knows and the bar shows; the same for the whole session. */
export interface BarFacts extends Pick<ControlCentreProps, 'viewChoice' | 'onViewChoice'> { notices: Notices }

interface PreviewMenuBarProps extends BarFacts, Omit<ControlCentreProps, 'viewChoice' | 'onViewChoice'> {
  workspace: number;
  onSwitchWorkspace: (workspace: number) => void;
  now: number;
  timeZone: string;
  person: { initial: string; id?: string; name?: string; role?: string };
  recent: readonly RecentApp[];
  onShowDesktop?: () => void;
  onLock?: () => void;
  /** Locks, and asks who comes next. */
  onSwitchPerson?: () => void;
  onSignOut: () => void;
  demo?: boolean;
  canStop?: boolean;
  /** The bar is drawn by the box's own strip (Waybar): here only the panels are seen, each under its item in the strip. */
  strip?: boolean;
  front?: FrontWindow;
  /** Receives the place in the bar where the current Space puts its name and menu. */
  spaceSlot?: Ref<HTMLDivElement>;
}

export function PreviewMenuBar({
  boxName, workspace, onSwitchWorkspace, now, timeZone, person, recent, onShowDesktop, onLock, onSwitchPerson, onSignOut,
  demo, canStop, front, spaceSlot, notices, strip, ...controls
}: PreviewMenuBarProps) {
  const [stopping, setStopping] = useState(false);
  const spaceName = useContext(SpaceDisplayContext);
  const network = useNetwork();
  const barApps = useBarApps();
  // Demo data has no saved Spaces, so the bar keeps its own list of workspaces there.
  const spaces = !demo && !!routeFor('/spaces');
  const stop = !!routeFor('/stop');

  return <>
    {strip && <StripBridge />}
    <div className="dsk-preview-group dsk-preview-you" role="group" aria-label="OneMind, Space and app">
      <OneMindMenu boxName={boxName} person={person} recent={recent} front={front?.title} onShowDesktop={onShowDesktop} onClose={front?.onClose} onLock={onLock} onSwitchPerson={onSwitchPerson} onSignOut={onSignOut} />
      {/* The Space's name and its menu: the Space draws them here (spaces/SpaceMenu.tsx). */}
      {spaces ? <div className="dsk-space-slot" ref={spaceSlot} /> : <Workspaces current={workspace} onSwitch={onSwitchWorkspace} />}
      {/* With no window in front the name of the Space says where one is: a second word beside it reads like another Space. */}
      {(front || !spaceName) && <AppMenu front={front} barApps={barApps} />}
    </div>
    <div className="dsk-preview-group dsk-preview-place" role="group" aria-label="Your box">
      {!demo && <AppItems barApps={barApps} />}
      <HealthItem demo={demo} />
      <NetworkItem boxName={boxName} network={network} />
      <SoundItem boxName={boxName} />
      <BatteryItem boxName={boxName} />
      <ControlCentre boxName={boxName} network={network} {...controls} />
    </div>
    {stop
      ? <StopItem />
      : <button type="button" className="dsk-preview-control dsk-preview-stop" onClick={() => setStopping(true)} aria-haspopup="dialog">STOP</button>}
    <div className="dsk-preview-group dsk-preview-alerts" role="group" aria-label="Time and messages">
      <NotificationItem now={now} timeZone={timeZone} notices={notices} />
    </div>
    <Dialog open={stopping} onClose={() => setStopping(false)} title="Stop">
      <p>The Stop panel is not connected yet.</p>
      {canStop && <a href={href.setting('agents')} onClick={() => setStopping(false)}>Open the agent kill switch</a>}
    </Dialog>
  </>;
}

const workspaceName = (index: number) => index === 0 ? 'Home' : `Workspace ${index + 1}`;
function Workspaces({ current, onSwitch }: { current: number; onSwitch: (workspace: number) => void }) {
  return <BarItem id="space" side="left" title="Workspaces" label={`Workspaces, current: ${workspaceName(current)}`} className="dsk-space-name" content={<span className="dsk-space-text">{workspaceName(current)}</span>}>
    {({ run }) => Array.from({ length: WORKSPACES }, (_, index) =>
      <Row key={index} icon="monitor" chosen={index === current} shortcut={`Alt ${index + 1}`} onClick={() => run(() => onSwitch(index))}>{workspaceName(index)}</Row>)}
  </BarItem>;
}
