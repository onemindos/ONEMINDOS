// SPDX-License-Identifier: Apache-2.0
// WO-75, point 6: network and battery in the bar at the box's own screen; elsewhere no battery, and the network the hub reports.
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { beforeEach, expect, it, vi } from 'vitest';
import type { BoxScreen } from './boxScreen';
import { BatteryItem, HealthItem, NetworkItem, useNetwork } from './bar/StatusItems';
import { BarProvider } from './bar/barItem';

const state = vi.hoisted(() => ({ box: undefined as unknown, freshness: 'live', rows: [] as unknown[] }));
vi.mock('./boxScreen', () => ({ useBoxScreen: () => state.box }));
vi.mock('./Shell', () => ({ useShell: () => ({ role: 'child', view: 'simple', nav: [{ href: '/storage' }] }) }));
vi.mock('../data/hub', () => ({ useHub: () => ({ freshness: state.freshness, ageS: 40 }) }));
vi.mock('../data/homeStatus', () => ({ useBoxStatus: () => state.rows }));
vi.mock('../session', () => ({ useSignedIn: () => ({ token: 'fixture', mock: false, api: {} }), useSession: () => ({ signOut: vi.fn() }) }));

const well = ['alerts', 'approvals', 'apps', 'storage', 'backups', 'updates', 'mesh'].map(source => ({ source, label: source, state: 'ok', summary: '' }));
const but = (source: string, now: string) => well.map(row => row.source === source ? { ...row, state: now, summary: 'Look here' } : row);
beforeEach(() => Object.assign(state, { box: undefined, freshness: 'live', rows: well }));

const at = (battery: BoxScreen['battery'], network: BoxScreen['network']) => ({ programs: [], opening: [], open: vi.fn(), battery, network });
function Place() {
  return <BarProvider><HealthItem /><NetworkItem boxName="Shed box" network={useNetwork()} /><BatteryItem boxName="Shed box" /></BarProvider>;
}
function place(box?: unknown, freshness = 'live') {
  Object.assign(state, { box, freshness });
  render(<MemoryRouter><Place /></MemoryRouter>);
}

it.each([['wired', 'Wired'], ['wifi', 'Wi-Fi'], ['offline', 'Not connected']] as const)('says the network in a word for a screen reader: %s', (network, word) => {
  place(at({ percent: 82, charging: false }, network));
  expect(screen.getByRole('button', { name: `Network: ${word}` })).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Battery: 82%' })).toHaveTextContent(/^82%$/);
});

it('shows no battery on a computer that has none, nor away from the box', () => {
  place(at(null, 'wired'));
  expect(screen.queryByRole('button', { name: /Battery/ })).toBeNull();
});

it.each([[15, false, ''], [14, false, 'Battery low, plug in'], [0, false, 'Battery low, plug in'], [14, true, 'Battery low'], [100, true, '']])(
  'warns below 15 percent: %i, charging %s', (percent, charging, warning) => {
    place(at({ percent, charging }, 'wifi'));
    expect(screen.getByRole('status')).toHaveTextContent(new RegExp(`^${warning}$`));
    const battery = screen.getByRole('button', { name: `Battery: ${percent}%${charging ? ', charging' : ''}` });
    expect(battery.dataset.tone === 'bad').toBe(warning !== '');
  });

it.each([['live', 'all well', 'Connected'], ['stale', 'needs attention', 'Slow to answer'], ['offline', 'critical', 'Not connected'], ['unknown', 'not known yet', 'Connecting']])(
  'tells when the hub is lost: %s', async (freshness, mark, word) => {
    place(at({ percent: 82, charging: false }, 'wifi'), freshness);
    await userEvent.click(screen.getByRole('button', { name: `Box health: ${mark}` }));
    const row = screen.getByText('Connection to the hub').closest('li')!;
    expect(within(row).getByText(word)).toBeVisible();
    expect(screen.getByRole('button', { name: 'Network: Wi-Fi' })).toBeInTheDocument();
  });

it('does not make up a network it does not know', () => {
  place(at(null, null));
  expect(screen.getByRole('button', { name: 'Network: Unknown' })).toBeInTheDocument();
});

it.each([['backups', 'critical', 'critical'], ['storage', 'unknown', 'not known yet'], ['apps', 'attention', 'needs attention'], ['alerts', 'critical', 'all well']])(
  'marks the box by its worst part, and leaves alerts to the notifications: %s %s', async (source, now, mark) => {
    state.rows = but(source, now);
    place();
    await userEvent.click(screen.getByRole('button', { name: `Box health: ${mark}` }));
    expect(screen.getAllByRole('listitem')).toHaveLength(source === 'apps' ? 5 : 4);
    // Only a place this person may open.
    expect(screen.getAllByRole('link').map(link => link.getAttribute('href'))).toEqual(['/storage']);
  });
