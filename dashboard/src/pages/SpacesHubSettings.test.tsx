// SPDX-License-Identifier: Apache-2.0
import type { Space } from '@onemind/sdk';
import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, it, vi } from 'vitest';
import { renderApp } from '../test/helpers';

afterEach(() => vi.unstubAllGlobals());

it('reads and saves the selected space using the hub revision', async () => {
  const user = userEvent.setup();
  const shared = { place_id: null, kind: 'panels', layout: 'one', split: 0.6 } as const;
  const spaces = [
    { ...shared, slots: [], id: 'overview', name: 'Overview', wallpaper: 'dusk' },
    { ...shared, slots: [{ tabs: ['work'], active_tab: 0 }], id: 'work', name: 'Work', wallpaper: 'signal' },
  ] satisfies Space[];
  let active = 'overview';
  let revision = '"first"';
  const writes: RequestInit[] = [];
  vi.stubGlobal('fetch', vi.fn(async (url: string, options?: RequestInit) => {
    if (new URL(String(url), window.location.origin).pathname !== '/v1/me/spaces') return new Response('{}', { status: 404 });
    if (options?.method === 'PUT') {
      writes.push(options);
      active = JSON.parse(String(options.body)).active_space_id;
      revision = '"second"';
    }
    return Response.json({ version: 1, spaces, active_space_id: active }, { headers: { ETag: revision } });
  }));

  renderApp({ token: 'owner-demo', mock: false, route: '/settings/desktop' });
  await user.click(await screen.findByRole('button', { name: /Account/ }));
  await user.click(screen.getByRole('button', { name: 'Console view' }));
  await user.click(await screen.findByRole('checkbox', { name: 'Spaces (preview)' }));
  const selector = await screen.findByRole('combobox', { name: 'Active space' });
  expect(selector).toHaveValue('overview');
  await user.selectOptions(selector, 'work');
  await waitFor(() => expect(selector).toHaveValue('work'));
  expect(writes).toHaveLength(1);
  expect(new Headers(writes[0]!.headers).get('If-Match')).toBe('"first"');
  expect(JSON.parse(String(writes[0]!.body))).toMatchObject({ version: 1, active_space_id: 'work', spaces });
});
