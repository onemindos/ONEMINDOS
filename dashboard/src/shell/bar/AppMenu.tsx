// SPDX-License-Identifier: Apache-2.0
// The name of the app in front, with what this app can do and what can be done with its window.
import { AppIcon, getAppIdentity } from '@onemind/ui';
import { useWindowNames } from '../windowIdentity';
import { useAddToHome } from '../../screens/home/AddToHome';
import { windowTarget } from '../../screens/home/targets';
import { useShell } from '../Shell';
import { navId } from '../routes';
import { WORKSPACES, type Rect } from '../wm/store';
import { SNAP_LAYOUTS } from '../wm/tiling';
import { BAR_APPS, type BarApps } from './appItems';
import { BarItem } from './barItem';
import { Group, Row, SwitchRow } from './parts';

export interface FrontWindow {
  id: string;
  /** Where the window is now. */
  path: string;
  /** Empty while the app's name is not known yet. */
  title: string;
  maximised: boolean;
  workspace: number;
  /** To a half of the screen. */
  onSnap?: (rect: Rect) => void;
  onSend?: (workspace: number) => void;
  /** Only in a Space made of panels. */
  onMakePanel?: () => void;
  onMinimise: () => void;
  onMaximise?: () => void;
  onClose: () => void;
}

/** Places inside an app, by its id. The ones this person may not see are left out. */
const PLACES: Record<string, readonly { label: string; href: string; owner?: boolean }[]> = {
  notes: [{ label: 'New note', href: '/apps/notes?new=1' }, { label: 'All notes', href: '/apps/notes' }],
  files: [{ label: 'All files', href: '/files' }, { label: 'Trash', href: '/files/trash' }],
  market: [{ label: 'Built in', href: '/built-in' }, { label: 'My requests', href: '/market/requests' }, { label: 'Kits', href: '/kits' }, { label: 'Installed apps', href: '/installed' }],
  installed: [{ label: 'Open Market', href: '/market' }],
  settings: [{ label: 'My account', href: '/settings/account' }, { label: 'Appearance', href: '/settings/appearance' }, { label: 'Notifications', href: '/settings/notifications' }, { label: 'About this box', href: '/settings/about' }],
  approvals: [{ label: 'What happened before', href: '/activity' }],
  storage: [{ label: 'Open Files', href: '/files' }, { label: 'Backups', href: '/backups' }],
  backups: [{ label: 'Storage', href: '/storage' }],
  fabric: [{ label: 'Overview', href: '/fabric' }, { label: 'Add', href: '/fabric/add', owner: true }],
};
const DESKTOP = [{ label: 'Open Home', href: '/home' }, { label: 'Open an app', href: '/spaces-apps', key: 'Alt A' }, { label: 'Wallpaper and colours', href: '/settings/appearance' }, { label: 'Desktop and dock', href: '/settings/desktop' }];

/** "notes" for /apps/notes/records/1, else the screen's id. */
export const appIdOf = (path: string) => /^\/apps\/([^/?#]+)/.exec(path)?.[1] ?? navId(path.split(/[?#]/)[0]!);

export function AppMenu({ front, barApps }: { front?: FrontWindow; barApps: BarApps }) {
  const { role, view } = useShell();
  const { action, dialog } = useAddToHome();
  const { identify } = useWindowNames();
  if (!front) return <BarItem id="app" side="left" title="Desktop" label="Desktop menu" phone="hide" className="bar-app-name" content={<span>Desktop</span>}>
    {() => <Group label="Desktop">{DESKTOP.map(row => <Row key={row.href} href={row.href} shortcut={row.key}>{row.label}</Row>)}</Group>}
  </BarItem>;
  const { title, maximised, workspace, onMinimise, onMaximise, onSnap, onSend, onMakePanel, onClose } = front;
  const { app, screenApp, source } = identify(front.path);
  const tileApp = app ?? screenApp;
  const [left, right] = SNAP_LAYOUTS[0]!.zones;
  const next = (workspace + 1) % WORKSPACES;
  const id = appIdOf(front.path);
  const places = PLACES[id]?.filter(place => !place.owner || role === 'owner');
  const own = BAR_APPS.find(app => app.id === id);
  const add = action(windowTarget(front.path, view, role));
  return <><BarItem id="app" side="left" title={title || 'Window'} label={title ? `${title} menu` : 'Window menu'} phone="hide" className="bar-app-name" content={<>{tileApp && <AppIcon app={tileApp} source={source ?? "onemind"} size={18} />}<span>{title}</span></>}>
    {({ run }) => <>
      {places && <Group label={title}>{places.map(place => <Row key={place.href} href={place.href}>{place.label}</Row>)}</Group>}
      {own && <Group label="In the bar">
        <SwitchRow name="Show in the bar" state={barApps.isOn(own.id) ? `${getAppIdentity(own.id)?.name ?? title} has its own item` : 'Off'} on={barApps.isOn(own.id)} onChange={on => barApps.set(own.id, on)} />
      </Group>}
      <Group label="Window">
        {add && <Row onClick={() => run(add.run)}>{add.label}</Row>}
        <Row onClick={() => run(onMinimise)}>Minimise</Row>
        {onMaximise && <Row onClick={() => run(onMaximise)}>{maximised ? 'Back to its size' : 'Full size'}</Row>}
        {onSnap && <Row shortcut="Alt Shift ←" onClick={() => run(() => onSnap(left!.rect))}>Left half</Row>}
        {onSnap && <Row shortcut="Alt Shift →" onClick={() => run(() => onSnap(right!.rect))}>Right half</Row>}
        {onSend && <Row shortcut={`Alt Shift ${next + 1}`} onClick={() => run(() => onSend(next))}>{`Send to workspace ${next + 1}`}</Row>}
        {onMakePanel && <Row onClick={() => run(onMakePanel)}>Make it a panel of this Space</Row>}
        <Row shortcut="Esc" onClick={() => run(onClose)}>Close</Row>
      </Group>
    </>}
  </BarItem>{dialog}</>;
}
