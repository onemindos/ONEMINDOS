// SPDX-License-Identifier: Apache-2.0
// WO-75, point 6: network and battery in the bar at the box's own screen; everywhere else the bar as it was.
import { render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { beforeEach, expect, it, vi } from 'vitest';
import type { BoxScreen } from './boxScreen';
import { PreviewMenuBar } from './PreviewMenuBar';

const state = vi.hoisted(() => ({ box: undefined as unknown, freshness: 'live' }));
vi.mock('./boxScreen', () => ({ useBoxScreen: () => state.box }));
vi.mock('./modes/ModeControls', () => ({ ModeChip: () => null }));
vi.mock('../data/hub', () => ({ useHub: () => ({ freshness: state.freshness }) }));
vi.mock('../session', () => ({ useSignedIn: () => ({ token: 'fixture', mock: false, api: {} }), useSession: () => ({ signOut: vi.fn() }) }));

beforeEach(() => Object.assign(state, { box: undefined, freshness: 'live' }));

const at = (battery: BoxScreen['battery'], network: BoxScreen['network']) => ({ programs: [], opening: [], open: vi.fn(), battery, network });
function place(box?: unknown, freshness = 'live') {
  Object.assign(state, { box, freshness });
  render(<MemoryRouter><PreviewMenuBar workspace={0} onSwitchWorkspace={vi.fn()} clock={null} controlCentre={null}
    notifications={null} account={null} onSearch={vi.fn()} /></MemoryRouter>);
  return screen.getByRole('group', { name: 'Your place' });
}

it.each([['wired', 'Wired'], ['wifi', 'Wi-Fi'], ['offline', 'Not connected']] as const)('says the network in a word for a screen reader: %s', (network, word) => {
  const bar = place(at({ percent: 82, charging: false }, network));
  expect(within(bar).getByRole('img', { name: `Network: ${word}` })).toBeInTheDocument();
  expect(within(bar).getByRole('img', { name: 'Battery' })).toBeInTheDocument();
  expect(bar).toHaveTextContent(/^82%$/); // in the place of "Online"
});

it('shows no battery on a computer that has none', () => {
  const bar = place(at(null, 'wired'));
  expect(within(bar).getAllByRole('img')).toHaveLength(1);
  expect(bar).toHaveTextContent(/^$/);
});

it.each([[15, false, ''], [14, false, 'Battery low, plug in'], [0, false, 'Battery low, plug in'], [14, true, 'Battery low'], [100, true, '']])(
  'warns below 15 percent: %i, charging %s', (percent, charging, warning) => {
    const bar = place(at({ percent, charging }, 'wifi'));
    expect(within(bar).getByRole('status')).toHaveTextContent(new RegExp(`^${warning}$`));
    expect(bar.querySelector('[data-low]') !== null).toBe(warning !== '');
    expect(within(bar).getByRole('img', { name: charging ? 'Battery, charging' : 'Battery' })).toBeInTheDocument();
  });

it.each([['offline', 'Hub: Offline'], ['stale', 'Hub: Stale'], ['unknown', 'Hub: Connecting']])('still tells when the hub is lost: %s', (freshness, words) => {
  const bar = place(at({ percent: 82, charging: false }, 'wifi'), freshness);
  expect(bar).toHaveTextContent(words);
  expect(within(bar).getByRole('img', { name: 'Network: Wi-Fi' })).toBeInTheDocument();
});

it('falls back to the hub when the network is not known', () => {
  expect(place(at(null, null))).toHaveTextContent(/^Hub: Online$/);
});

it.each([['live', 'Online'], ['stale', 'Stale'], ['offline', 'Offline'], ['unknown', 'Connecting']])('is unchanged everywhere else: %s', (freshness, word) => {
  const bar = place(undefined, freshness);
  expect(bar).toHaveTextContent(new RegExp(`^${word}$`));
  expect(within(bar).queryAllByRole('img')).toEqual([]);
});
