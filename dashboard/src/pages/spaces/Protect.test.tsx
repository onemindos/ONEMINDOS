// SPDX-License-Identifier: Apache-2.0
import { afterEach, expect, it, vi } from 'vitest';
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MockApi } from '../../api/mock';
import { renderApp } from '../../test/helpers';
import { newSpacesDocument, spacesResponse } from '../../test/spacesHub';
import type { SpacesDocument } from '../../shell/spaces/model';

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

function serveHub(doc = newSpacesDocument(), snapshotResponse = () => Response.json([])) {
  const saves: SpacesDocument[] = [];
  const fetch = vi.fn(async (url: string, init?: RequestInit) => {
    switch (new URL(url).pathname) {
      case '/v1/me/spaces':
        if (init?.method === 'PUT') {
          expect(new Headers(init.headers).get('if-match')).toBe('"1"');
          doc = JSON.parse(String(init.body)) as SpacesDocument;
          saves.push(doc);
        }
        return spacesResponse(doc);
      case '/v1/backups/status':
        return Response.json({ health: 'ok', last_success_at: '2026-12-10T01:00:00Z' });
      case '/v1/backups/snapshots':
        return snapshotResponse();
      case '/v1/sites':
        return Response.json([]);
      default:
        return Response.json({ error: 'not_found' }, { status: 404 });
    }
  });
  vi.stubGlobal('fetch', fetch);
  return { saves, fetch };
}

it('opens and saves the Protect preset from Control Hub and shows the reported active and spare slots', async () => {
  const seed = await new MockApi('owner-demo').nodes();
  const node = seed[0]!;
  vi.spyOn(MockApi.prototype, 'nodes').mockResolvedValue([
    { ...node, rauc: { present: true, booted_slot: 'B', slots: [
      { name: 'rootfs.0', state: 'inactive', bundle_version: '1.0.0' },
      { name: 'rootfs.1', state: 'booted', bundle_version: '1.1.0' },
    ] } },
    { ...node, node_id: 'unreported', hostname: 'Worker', rauc: undefined },
  ]);
  const { saves } = serveHub(newSpacesDocument(), () => Response.json([
    { id: 'snap-1', unit: 'app:notes', app_id: 'notes', taken_at: '2026-12-10T01:00:00Z' },
  ]));
  renderApp({ route: '/control-hub', token: 'owner-demo', mock: false });
  await userEvent.click(await screen.findByRole('button', { name: 'Open Protect Space' }));
  const panel = within(await screen.findByRole('region', { name: 'Panel 1' }));
  const slots = within(await panel.findByRole('region', { name: 'System slots' }));
  expect(await slots.findByText(/running slot B/)).toBeVisible();
  expect(slots.getByText('rootfs.0, inactive, version 1.0.0')).toBeVisible();
  expect(slots.getByText('rootfs.1, booted, version 1.1.0')).toBeVisible();
  expect(slots.getByText(/booted slot not reported/)).toBeVisible();
  const backups = within(await panel.findByRole('region', { name: 'Backups' }));
  expect(await backups.findByText('ok')).toBeVisible();
  expect(backups.getByText('Not reported')).toBeVisible();
  expect(await within(panel.getByRole('region', { name: 'Recent snapshots' })).findByText('notes')).toBeVisible();
  expect(panel.getByRole('link', { name: 'Open OS updates' })).toHaveAttribute('href', '/updates');
  expect(panel.getByRole('link', { name: 'Open Backups' })).toHaveAttribute('href', '/backups');
  expect(panel.getByRole('link', { name: 'Open Recovery' })).toHaveAttribute('href', '/settings/recovery');
  await waitFor(() => expect(saves.at(-1)?.active_space_id).toBe('protect'));
  expect(saves.at(-1)?.spaces.at(-1)).toMatchObject({
    id: 'protect', slots: [{ tabs: ['protect'], active_tab: 0 }],
  });
});

it('distinguishes an unavailable snapshot listing from an empty one', async () => {
  const first = serveHub(newSpacesDocument(), () => Response.json({ error: 'unavailable' }, { status: 503 }));
  const app = renderApp({ route: '/protect', token: 'owner-demo', mock: false });
  const snapshots = within(await screen.findByRole('region', { name: 'Recent snapshots' }));
  expect(await snapshots.findByRole('button', { name: 'Try again' })).toBeVisible();
  expect(snapshots.queryByText('No snapshots reported.')).toBeNull();
  expect(first.fetch.mock.calls.some(([url]) => url.endsWith('/v1/backups/snapshots'))).toBe(true);
  app.unmount();
  serveHub();
  renderApp({ route: '/protect', token: 'owner-demo', mock: false });
  expect(await screen.findByText('No snapshots reported.')).toBeVisible();
});
