// SPDX-License-Identifier: Apache-2.0
import type { Space, SpacesDocument } from '@onemind/sdk';
import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, it, vi } from 'vitest';
import { renderApp } from '../test/helpers';
import { sameModelDisplays } from '../test/spacesHub';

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
    return Response.json({ version: 1, classic_desktop: false, spaces, active_space_id: active }, { headers: { ETag: revision } });
  }));

  renderApp({ token: 'owner-demo', mock: false, route: '/settings/desktop' });
  await user.click(await screen.findByRole('button', { name: 'Control centre' }));
  await user.click(screen.getByRole('button', { name: 'Console view' }));
  expect(await screen.findByRole('checkbox', { name: 'Spaces desktop' })).toBeChecked();
  const selector = await screen.findByRole('combobox', { name: 'Active space' });
  expect(selector).toHaveValue('overview');
  await user.selectOptions(selector, 'work');
  await waitFor(() => expect(selector).toHaveValue('work'));
  expect(writes).toHaveLength(1);
  expect(new Headers(writes[0]!.headers).get('If-Match')).toBe('"first"');
  expect(JSON.parse(String(writes[0]!.body))).toMatchObject({ version: 1, classic_desktop: false, active_space_id: 'work', spaces });
});

it('pins and unpins a kiosk display without changing the account’s active Space', async () => {
  const user = userEvent.setup();
  const shared = { place_id: null, kind: 'panels', layout: 'one', split: 0.5, wallpaper: 'default', slots: [] } as const;
  let doc: SpacesDocument = { version: 1, classic_desktop: false, active_space_id: 'overview', display_pins: { 'old-wall': 'c2', 'HDMI-A-2': 'c2' }, spaces: [
    { ...shared, slots: [], id: 'overview', name: 'Overview' },
    { ...shared, slots: [], id: 'c2', name: 'C2' },
  ] };
  let revision = 1;
  const writes: string[] = [];
  vi.stubGlobal('fetch', vi.fn(async (url: string, options?: RequestInit) => {
    const path = new URL(url, window.location.origin).pathname;
    if (path === '/v1/system/display') return Response.json(sameModelDisplays);
    if (path !== '/v1/me/spaces') return new Response('{}', { status: 404 });
    const etag = `"${revision}"`;
    if (options?.method === 'PUT') {
      const match = new Headers(options.headers).get('If-Match');
      writes.push(match ?? 'missing');
      if (match !== etag) return Response.json({}, { status: 412 });
      doc = JSON.parse(String(options.body)) as SpacesDocument;
      revision++;
    }
    return Response.json(doc, { headers: { ETag: `"${revision}"` } });
  }));

  renderApp({ token: 'owner-demo', mock: false, route: '/settings/desktop' });
  const toggle = await screen.findByRole<HTMLInputElement>('checkbox', { name: 'Spaces desktop' });
  if (!toggle.checked) await user.click(toggle);
  const id = await screen.findByRole('combobox', { name: 'Display' });
  expect(await screen.findByRole('option', { name: 'Wall TV (HDMI-A-1)' })).toHaveValue('HDMI-A-1');
  expect(screen.getByRole('option', { name: 'Wall TV (HDMI-A-2)' })).toHaveValue('HDMI-A-2');
  expect(screen.queryByRole('option', { name: /old-wall|Disabled panel/ })).toBeNull();
  expect(screen.getByRole('link', { name: 'Open kiosk for old-wall (unavailable)' })).toHaveAttribute('href', '/display/old-wall?kiosk=1');
  expect(screen.getByRole('button', { name: 'Pin Space' })).toBeDisabled();
  await user.selectOptions(id, 'HDMI-A-1');
  await user.selectOptions(screen.getByRole('combobox', { name: 'Space for display' }), 'c2');
  await user.click(screen.getByRole('button', { name: 'Pin Space' }));
  expect(await screen.findByRole('link', { name: 'Open kiosk for Wall TV (HDMI-A-1)' })).toHaveAttribute('href', '/display/HDMI-A-1?kiosk=1');
  expect(screen.getByRole('link', { name: 'Open kiosk for Wall TV (HDMI-A-2)' })).toHaveAttribute('href', '/display/HDMI-A-2?kiosk=1');
  expect(doc).toMatchObject({ active_space_id: 'overview', display_pins: { 'old-wall': 'c2', 'HDMI-A-1': 'c2', 'HDMI-A-2': 'c2' } });
  await user.click(screen.getByRole('button', { name: 'Unpin Wall TV (HDMI-A-1)' }));
  await waitFor(() => expect(screen.queryByRole('link', { name: 'Open kiosk for Wall TV (HDMI-A-1)' })).toBeNull());
  expect(doc.display_pins).toEqual({ 'old-wall': 'c2', 'HDMI-A-2': 'c2' });
  expect(writes).toEqual(['"1"', '"2"']);
});
