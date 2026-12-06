// SPDX-License-Identifier: Apache-2.0
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, it, vi } from 'vitest';
import { NodeMetrics } from './NodeMetrics';

vi.mock('../../session', () => ({ useSignedIn: () => ({ token: 'fixture', mock: false }), useSession: () => ({ signOut: vi.fn() }) }));
afterEach(() => vi.unstubAllGlobals());

const sample = (cpu: number, used: number) => ({ at: '2026-12-06T10:00:00Z', cpu_pct: cpu, mem_used_mb: used, mem_total_mb: 1000, disk_free_gb: 40, temp_c: 50, load1: 0.5, on_battery: false });

it('reads one machine for the chosen period and shows averages and peaks', async () => {
  const urls: string[] = [];
  vi.stubGlobal('fetch', vi.fn(async (url: string) => {
    urls.push(url);
    return Response.json({ node_id: 'hub', source: 'history', samples: [sample(10, 200), sample(30, 400)] });
  }));
  render(<NodeMetrics nodeId="hub" label="Hub" />);
  const user = userEvent.setup();
  await user.click(screen.getByRole('button', { name: 'History' }));
  expect(await screen.findByText('average 20 %, peak 30 %')).toBeVisible();
  expect(screen.getByText('average 30 %, peak 40 %')).toBeVisible();
  expect(new URL(urls[0]!).searchParams.get('window')).toBe('1h');
  await user.selectOptions(screen.getByLabelText('Period'), '24h');
  await vi.waitFor(() => expect(urls.some((u) => new URL(u).searchParams.get('window') === '24h')).toBe(true));
});

it('says plainly when there are no readings yet', async () => {
  vi.stubGlobal('fetch', vi.fn(async () => Response.json({ node_id: 'hub', source: 'history', samples: [] })));
  render(<NodeMetrics nodeId="hub" />);
  await userEvent.setup().click(screen.getByRole('button', { name: 'History' }));
  expect(await screen.findByText(/No readings yet/)).toBeVisible();
});
