// SPDX-License-Identifier: Apache-2.0
// The rules every item of the bar follows, and each control of the box both ways: connected, and not connected yet.
import { fireEvent, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { beforeEach, expect, it, vi } from 'vitest';
import type { ShellNotification } from '@onemind/ui';
import { seriousViolations } from '../../test/helpers';
import { BarItem, BarProvider } from './barItem';
import { CONTROLS, ControlsContext, type ControlId, type Controls } from './controls';
import { ControlCentre, DetachedControlCentre } from './ControlCentre';
import { bySource, NotificationItem } from './NotificationItem';
import { OneMindMenu } from './OneMindMenu';
import { Row } from './parts';
import { BatteryItem, NetworkItem, SoundItem, worst } from './StatusItems';

vi.mock('../boxScreen', () => ({ useBoxScreen: () => ({ programs: [], battery: { percent: 62, charging: false }, network: 'wifi' }) }));
vi.mock('../modes/hubMode', () => ({ MODE_LABELS: { calm: 'Calm' }, useHubMode: () => ({ mode: 'calm' }) }));
vi.mock('../Shell', () => ({ useShell: () => ({ role: 'owner', view: 'pro', nav: [{ href: '/network' }] }) }));
vi.mock('../../session', () => ({ useSignedIn: () => ({ token: 't', person: 'owner', mock: false, api: {} }), useSession: () => ({ signOut: vi.fn() }) }));
vi.mock('../../data/hub', () => ({ useHub: () => ({ freshness: 'live' }) }));
beforeEach(() => void vi.stubGlobal('fetch', vi.fn(async () => Response.json({ error: 'not_found' }, { status: 404 }))));

const item = (id: string, side: 'left' | 'right' = 'left') => <BarItem id={id} title={id} label={id} side={side}>{({ run }) => <><Row href={`/${id}`}>{`${id} link`}</Row><Row onClick={() => run(() => undefined)}>{`${id} action`}</Row></>}</BarItem>;
const three = () => render(<MemoryRouter><BarProvider>{item('one')}{item('two')}{item('three')}<button>outside</button></BarProvider></MemoryRouter>);
const open = () => screen.getAllByRole('button').filter(button => button.getAttribute('aria-expanded') === 'true').map(button => button.getAttribute('aria-label'));

it('opens one panel at a time; the keys move along the bar and Esc gives the focus back', async () => {
  const user = userEvent.setup();
  three();
  await user.click(screen.getByRole('button', { name: 'one' }));
  expect(screen.getByRole('link', { name: 'one link' })).toHaveFocus();
  await user.keyboard('{ArrowDown}');
  expect(screen.getByRole('button', { name: 'one action' })).toHaveFocus();
  await user.keyboard('{ArrowRight}');
  expect(open()).toEqual(['two']);
  expect(screen.getByRole('button', { name: 'two' })).toHaveFocus();
  await user.keyboard('{ArrowLeft}{ArrowLeft}');
  expect(open()).toEqual(['three']);
  await user.keyboard('{ArrowDown}');
  expect(screen.getByRole('link', { name: 'three link' })).toHaveFocus();
  await user.keyboard('{Escape}');
  expect(open()).toEqual([]);
  expect(screen.getByRole('button', { name: 'three' })).toHaveFocus();
  expect(await seriousViolations()).toEqual([]);
});

it('follows the pointer only while a panel is open, and a press elsewhere closes it', async () => {
  const user = userEvent.setup();
  three();
  await user.hover(screen.getByRole('button', { name: 'two' }));
  expect(open()).toEqual([]);
  await user.click(screen.getByRole('button', { name: 'one' }));
  await user.click(screen.getByRole('button', { name: 'two' })); // the pointer opens it on the way to the press
  expect(open()).toEqual(['two']);
  await user.click(screen.getByRole('button', { name: 'outside' }));
  expect(open()).toEqual([]);
  await user.click(screen.getByRole('button', { name: 'one' }));
  await user.click(screen.getByRole('button', { name: 'one' }));
  expect(open()).toEqual([]);
});

const set = vi.fn();
const toggle = { on: false, state: 'Off', set };
const power = { ask: vi.fn(async () => ({ id: 'act-1' })) };
const all: Controls = {
  wifi: { ...CONTROLS.wifi, connect: () => toggle }, bluetooth: { ...CONTROLS.bluetooth, connect: () => toggle },
  sound: { ...CONTROLS.sound, settings: '/settings/sound', connect: () => ({ level: 40, set, muted: false, setMuted: set }) },
  brightness: { ...CONTROLS.brightness, connect: () => ({ level: 70, set }) }, doNotDisturb: { ...CONTROLS.doNotDisturb, connect: () => toggle },
  powerMode: { ...CONTROLS.powerMode, connect: () => ({ value: 'balanced', set }) },
  sleep: { ...CONTROLS.sleep, connect: () => power }, restart: { ...CONTROLS.restart, connect: () => power }, shutdown: { ...CONTROLS.shutdown, connect: () => power },
};
const none = Object.fromEntries((Object.keys(CONTROLS) as ControlId[]).map(id => [id, { debian: CONTROLS[id].debian }])) as Controls;
const bar = (controls: Controls, onConsoleView?: () => void) => {
  set.mockClear();
  const network = { link: 'wifi' as const, ports: [] };
  return render(<MemoryRouter><ControlsContext.Provider value={controls}><BarProvider>
    <OneMindMenu person={{ initial: 'N', id: 'nia', name: 'Nia', role: 'owner' }} boxName="Shed box" recent={[]} onSignOut={vi.fn()} />
    <NetworkItem boxName="Shed box" network={network} /><SoundItem boxName="Shed box" /><BatteryItem boxName="Shed box" />
    <ControlCentre boxName="Shed box" network={network} viewChoice="auto" onViewChoice={vi.fn()} onSearch={vi.fn()} onAsk={vi.fn()} onConsoleView={onConsoleView} />
  </BarProvider></ControlsContext.Provider></MemoryRouter>);
};

it('renders the same controls in a desktop window and gives keyboard focus back after Network', async () => {
  const user = userEvent.setup();
  const network = { link: 'wifi' as const, ports: [] };
  render(<MemoryRouter><ControlsContext.Provider value={none}>
    <DetachedControlCentre boxName="Shed box" network={network} viewChoice="auto"
      onViewChoice={vi.fn()} onSearch={vi.fn()} onAsk={vi.fn()} />
  </ControlsContext.Provider></MemoryRouter>);
  const button = screen.getByRole('button', { name: 'Network' });
  expect(button).toHaveFocus();
  await user.click(button);
  expect(screen.getByText('Connected with Wi-Fi')).toBeVisible();
  const back = screen.getByRole('button', { name: 'Back to Control centre' });
  expect(back).toHaveFocus();
  await user.click(back);
  expect(screen.getByRole('button', { name: 'Network' })).toHaveFocus();
  expect(screen.getByRole('button', { name: 'Bluetooth' })).toHaveAttribute('aria-disabled', 'true');
});

it('exposes Console view only when the shell offers it', async () => {
  const user = userEvent.setup();
  const desktop = bar(none);
  await user.click(screen.getByRole('button', { name: 'Control centre' }));
  expect(screen.queryByRole('button', { name: 'Console view' })).toBeNull();
  desktop.unmount();

  const onConsoleView = vi.fn();
  bar(none, onConsoleView);
  await user.click(screen.getByRole('button', { name: 'Control centre' }));
  await user.click(screen.getByRole('button', { name: 'Console view' }));
  expect(onConsoleView).toHaveBeenCalledOnce();
});
/** Where each control stands: the item that opens its panel, the panel, and what the control is there. */
const PLACES: [string, RegExp, string, 'switch' | 'button' | 'slider', string][] = [
  ['wifi', /^Network/, 'Network', 'switch', 'Wi-Fi'], ['sound', /^Sound/, 'Sound', 'slider', 'Volume'], ['mute', /^Sound/, 'Sound', 'switch', 'Mute'],
  ['power use', /^Battery/, 'Battery', 'button', 'Fast'], ['bluetooth', /^Control/, 'Control centre', 'button', 'Bluetooth'],
  ['do not disturb', /^Control/, 'Control centre', 'button', 'Do not disturb'], ['quick sound', /^Control/, 'Control centre', 'slider', 'Sound'],
  ['brightness', /^Control/, 'Control centre', 'slider', 'Brightness'],
];
it.each(PLACES)('%s: works when it is connected, and stands in the same place saying so when it is not', async (_, item, panel, role, name) => {
  const user = userEvent.setup();
  const use = (control: HTMLElement) => role === 'slider' ? fireEvent.change(control, { target: { value: '55' } }) : user.click(control);
  bar(all);
  await user.click(screen.getByRole('button', { name: item }));
  let control = within(screen.getByRole('group', { name: panel })).getByRole(role, { name });
  await use(control);
  expect(set).toHaveBeenCalledOnce();
  document.body.innerHTML = '';

  bar(none);
  await user.click(screen.getByRole('button', { name: item }));
  const place = within(screen.getByRole('group', { name: panel }));
  control = place.getByRole(role, { name });
  if (role !== 'slider') await use(control);
  else expect(control).toBeDisabled();
  expect(set).not.toHaveBeenCalled();
  expect(place.getAllByText('Not connected yet').length).toBeGreaterThan(0);
});

it.each([['Sleep…'], ['Restart…'], ['Shut down…']])('%s: asks first when it is connected, and does nothing when it is not', async name => {
  const user = userEvent.setup();
  power.ask.mockClear();
  bar(none);
  await user.click(screen.getByRole('button', { name: 'OneMind menu' }));
  const off = screen.getByRole('button', { name: new RegExp(`^${name}.*Not connected yet`) });
  await user.click(off);
  expect(off).toHaveAttribute('aria-disabled', 'true');
  expect(screen.queryByRole('alertdialog')).toBeNull();
  document.body.innerHTML = '';

  bar(all);
  await user.click(screen.getByRole('button', { name: 'OneMind menu' }));
  await user.click(screen.getByRole('button', { name }));
  const question = screen.getByRole('alertdialog', { name: /Shed box/ });
  expect(power.ask).not.toHaveBeenCalled();
  await user.click(within(question).getByRole('button', { name: /^Ask to/ }));
  expect(power.ask).toHaveBeenCalledOnce();
  expect(await screen.findByRole('link', { name: 'Open the request' })).toHaveAttribute('href', '/approvals?highlight=act-1');
});

it('holds the person at its top and the ways to leave at its bottom', async () => {
  const user = userEvent.setup();
  const done = { onLock: vi.fn(), onSwitchPerson: vi.fn(), onSignOut: vi.fn() };
  const menu = (over = {}) => render(<MemoryRouter><BarProvider><OneMindMenu boxName="Shed box" person={{ initial: 'N', id: 'nia', name: 'Nia', role: 'owner' }} recent={[]} {...done} {...over} /></BarProvider></MemoryRouter>);
  const first = menu();
  const trigger = screen.getByRole('button', { name: 'OneMind menu' });
  await user.click(trigger);
  const you = within(screen.getByRole('group', { name: 'You' }));
  expect(you.getByText('Nia')).toBeVisible();
  expect(you.getByText('Owner')).toBeVisible();
  expect(you.getByRole('link', { name: 'Your account' })).toHaveAttribute('href', '/settings/account');
  expect(within(screen.getByRole('group', { name: 'Leave' })).getAllByRole('button').map(button => button.textContent)).toEqual(['Switch person', 'Lock screen', 'Sign out Nia']);
  for (const [name, did] of [['Switch person', done.onSwitchPerson], ['Lock screen', done.onLock], ['Sign out Nia', done.onSignOut]] as const) {
    if (trigger.getAttribute('aria-expanded') !== 'true') await user.click(trigger);
    await user.click(screen.getByRole('button', { name }));
    expect(did).toHaveBeenCalledOnce();
  }
  first.unmount();
  // An agent's sign-in cannot lock the screen, so nobody can take over from it either.
  menu({ onLock: undefined, onSwitchPerson: undefined });
  await user.click(screen.getByRole('button', { name: 'OneMind menu' }));
  expect(within(screen.getByRole('group', { name: 'Leave' })).getAllByRole('button')).toHaveLength(1);
});

it('calls the box well only when everything is known to be well', () => {
  expect(worst(['ok', 'ok'])).toBe('ok');
  expect(worst(['ok', 'unknown'])).toBe('unknown');
  expect(worst(['unknown', 'warn', 'ok'])).toBe('warn');
  expect(worst(['warn', 'bad'])).toBe('bad');
});

const note = (id: string, source: string, created: string, read = false): ShellNotification => ({ id, kind: 'info', severity: 'info', source, title: id, created, read, href: '/alerts' });
it('groups the messages by app, the newest first', () => {
  const groups = bySource([note('old', 'backups', '2026-12-01T00:00:00Z'), note('new', 'updates', '2026-12-03T00:00:00Z'), note('mid', 'backups', '2026-12-02T00:00:00Z')]);
  expect(groups.map(group => [group.source, group.items.map(item => item.id)])).toEqual([['updates', ['new']], ['backups', ['mid', 'old']]]);
});

it('clears one message or a whole app, and keeps the earlier ones within reach', async () => {
  const user = userEvent.setup();
  const onSetRead = vi.fn();
  const items = [note('Disk copied', 'backups', '2026-12-02T00:00:00Z'), note('Disk checked', 'backups', '2026-12-01T00:00:00Z'), note('Seen before', 'updates', '2026-11-01T00:00:00Z', true), note('Said above', 'alerts', '2026-12-02T00:00:00Z')];
  render(<MemoryRouter><BarProvider><NotificationItem now={Date.parse('2026-12-03T10:00:00Z')} timeZone="UTC"
    notices={{ items, covered: new Set(['Said above']), state: 'ready', onRetry: vi.fn(), onOpen: vi.fn(), onSetRead }} /></BarProvider></MemoryRouter>);
  await user.click(screen.getByRole('button', { name: /Notifications/ }));
  expect(screen.getByText('Thursday, December 3')).toBeVisible();
  expect(screen.queryByText('Said above')).toBeNull();
  await user.click(screen.getByRole('button', { name: 'Clear Disk copied' }));
  expect(onSetRead).toHaveBeenLastCalledWith(['Disk copied'], true);
  await user.click(screen.getByRole('button', { name: 'Clear Backups' }));
  expect(onSetRead).toHaveBeenLastCalledWith(['Disk copied', 'Disk checked'], true);
  expect(screen.queryByText('Seen before')).toBeNull();
  await user.click(screen.getByRole('button', { name: 'Show 1 earlier' }));
  expect(screen.getByText('Seen before')).toBeVisible();
});

it('shows a person by name and role, never by the id the hub gave them', async () => {
  const user = userEvent.setup();
  const show = (person: { initial: string; id?: string; name?: string; role?: string }) => render(<MemoryRouter><BarProvider><OneMindMenu boxName="Shed box" person={person} recent={[]} onSignOut={vi.fn()} /></BarProvider></MemoryRouter>);
  const { unmount } = show({ initial: 'N', id: 'usr_01MASJ', name: 'Nia', role: 'owner' });
  await user.click(screen.getByRole('button', { name: 'OneMind menu' }));
  expect(screen.getByRole('group', { name: 'You' })).toHaveTextContent('NiaOwner');
  expect(screen.queryByText(/usr_/)).toBeNull();
  unmount();
  show({ initial: 'U', id: 'usr_01MASJ', role: 'adult' });
  await user.click(screen.getByRole('button', { name: 'OneMind menu' }));
  expect(screen.getByRole('group', { name: 'You' })).toHaveTextContent('Adult');
  expect(document.body).not.toHaveTextContent('usr_');
});
