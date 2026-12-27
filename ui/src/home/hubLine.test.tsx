// SPDX-License-Identifier: Apache-2.0
// What both big Homes say in each state of the hub (WO-82). The host decides the state; these only word it.
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import axe from 'axe-core';
import { describe, expect, it, vi } from 'vitest';
import { DesktopHome, type DesktopHomeProps } from './DesktopHome';
import { HomeScreen } from './HomeScreen';
import type { HomeLayout } from './layout';
import type { HomeData } from './types';
import { NOW, TIME_ZONE, homeData, loadingData } from '../../demo/src/home/fixtures';

const layout: HomeLayout = { version: 1, widgets: [{ id: 'w-approvals', kind: 'approvals', size: 'M' }, { id: 'w-system', kind: 'system', size: 'M' }], pinned: [] };
const base = { now: NOW, timeZone: TIME_ZONE, personName: 'Robin', layout, onLayoutChange: () => undefined, canDecide: { allowed: true } as const };
const HOMES = {
  desktop: (p: Partial<DesktopHomeProps> & { data: HomeData }) => <main><DesktopHome {...base} defaultLayout={layout} {...p} /></main>,
  'small screen': (p: Partial<DesktopHomeProps> & { data: HomeData }) => <main><HomeScreen {...base} layout={p.layout ?? layout} data={p.data} onRetry={p.onRetry} onApprove={p.onApprove} /></main>,
};
const ago = (s: number) => new Date(NOW - s * 1000).toISOString();
/** The live region that speaks for the hub: the one in the sentence under the greeting. */
const line = (c: Element) => c.querySelector('.omd-summary [role="status"], .omh-summary [role="status"]')!;

describe.each(Object.entries(HOMES))('Home on the %s', (_name, home) => {
  it('works with what is there while another list is on its way', async () => {
    const onApprove = vi.fn();
    const { container, rerender } = render(home({ data: { ...homeData, hub: { state: 'connecting', quiet: true, observed_at: ago(0) }, nodes: { state: 'loading' } }, onApprove }));
    expect(container.textContent).not.toMatch(/not answering|last known|Connecting/i);
    await userEvent.click(within(screen.getByRole('region', { name: 'Needs you' })).getAllByRole('button', { name: 'Approve' })[0]!);
    expect(onApprove).toHaveBeenCalledTimes(1);
    rerender(home({ data: { ...homeData, hub: { state: 'connecting', observed_at: ago(2) }, nodes: { state: 'loading' } }, onApprove }));
    expect(line(container)).toHaveTextContent(/^Connecting to your box\.$/);
  });

  it('a hub that was never heard: one message with Try again, nothing last known, no alert per tile', async () => {
    const onRetry = vi.fn();
    const failed = { state: 'error', error: 'network', message: 'Failed to fetch' } as const;
    const { container } = render(home({ data: { ...loadingData, hub: { state: 'silent' }, nodes: failed, apps: failed }, onRetry }));
    expect(line(container)).toHaveTextContent('Your box is not answering. Nothing has loaded yet.');
    expect(container.textContent).not.toMatch(/last known|ago/i);
    expect(screen.queryAllByRole('alert')).toEqual([]);
    expect(screen.getAllByText('Not loaded yet').length).toBe(2);
    await userEvent.click(screen.getByRole('button', { name: 'Try again' }));
    expect(onRetry).toHaveBeenCalledTimes(1);
    const res = await axe.run(container, { rules: { 'color-contrast': { enabled: false } } });
    expect(res.violations.map((v) => v.id)).toEqual([]);
  });

  it('a hub that was never heard: a card with data of its own shows no age of the hub either', () => {
    const backups: HomeData['backups'] = { state: 'ready', data: { last_run: null, last_verified_restore: null, destinations: [{ name: 'USB disk', last_success: null, state: 'behind' }], observed_at: ago(0) } };
    const { container } = render(home({ layout: { ...layout, widgets: [...layout.widgets, { id: 'w-backups', kind: 'backups', size: 'M' }] }, data: { ...loadingData, hub: { state: 'silent' }, backups } }));
    expect(screen.getByRole('region', { name: 'Backups' })).toHaveTextContent('never');
    expect(container.textContent).not.toMatch(/last known|\d (s|min|h|d) ago/i);
  });

  it('keeps an error the hub itself reported as an alert with its words', () => {
    render(home({ data: { ...homeData, nodes: { state: 'error', error: 'not_found', message: 'The node list is gone.' } } }));
    expect(within(screen.getByRole('region', { name: 'System' })).getByRole('alert')).toHaveTextContent('The node list is gone.');
  });

  it('late is not silent: it says slow, and is as strict', () => {
    const { container } = render(home({ data: { ...homeData, hub: { state: 'late', observed_at: ago(50) } } }));
    expect(line(container)).toHaveTextContent('The hub is slow to answer.');
    expect(container.textContent).not.toMatch(/not answering/);
    expect(screen.getAllByRole('button', { name: 'Approve' })[0]).toBeDisabled();
  });

  it('just after a pause the tiles keep the ages they had', () => {
    const later = NOW + 3600_000;
    const { container } = render(home({ now: later, data: { ...homeData, hub: { state: 'connecting', quiet: true, observed_at: ago(2), held_at: ago(0) } } }));
    const system = screen.getByRole('region', { name: 'System' });
    const { container: before } = render(home({ data: homeData }));
    expect(system.textContent).toBe(within(before).getByRole('region', { name: 'System' }).textContent);
    expect(container.textContent).not.toMatch(/last known|not answering/i);
  });

  it('tells a screen reader once when the box is back', () => {
    const { container, rerender } = render(home({ data: { ...homeData, hub: { state: 'silent', observed_at: ago(60) } } }));
    const region = line(container);
    expect(region).toHaveTextContent('The hub is not answering.');
    rerender(home({ data: homeData }));
    expect(line(container)).toBe(region); // the same region all along, or it would not be read out
    expect(region).toHaveTextContent('Your box is answering again.');
  });
});
