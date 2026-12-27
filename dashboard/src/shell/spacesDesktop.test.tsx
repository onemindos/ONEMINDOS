// SPDX-License-Identifier: Apache-2.0
import type { SpacesDocument } from '@onemind/sdk';
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, it, vi } from 'vitest';
import { renderApp } from '../test/helpers';
import { newSpacesDocument } from '../test/spacesHub';

function hub(initial: SpacesDocument | number | (() => Response) = newSpacesDocument()) {
  let doc = typeof initial === 'object' ? initial : undefined;
  let revision = 1;
  let stopped = false;
  const puts: SpacesDocument[] = [];
  const requests: string[] = [];
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    const path = new URL(String(url), window.location.origin).pathname;
    requests.push(`${init?.method ?? 'GET'} ${path}`);
    if (path === '/v1/sites') return Response.json([]);
    if (path === '/v1/agents/kill-switch') {
      if (init?.method === 'PUT') stopped = JSON.parse(String(init.body)).on;
      return Response.json({ on: stopped });
    }
    if (path !== '/v1/me/spaces') return Response.json({}, { status: 404 });
    if (typeof initial === 'function') return initial();
    if (!doc) return Response.json({}, { status: typeof initial === 'number' ? initial : 500 });
    if (init?.method === 'PUT') {
      if (new Headers(init.headers).get('if-match') !== `"${revision}"`) return Response.json({}, { status: 412 });
      doc = JSON.parse(String(init.body)) as SpacesDocument;
      puts.push(doc);
      revision += 1;
    }
    return Response.json(doc, { headers: { etag: `"${revision}"` } });
  }));
  return { puts, requests };
}

afterEach(() => vi.unstubAllGlobals());

it('opens the Spaces desktop by default on a real hub, with no setting touched', async () => {
  hub();
  renderApp({ token: 'owner-demo', mock: false });
  expect(await screen.findByRole('region', { name: 'Spaces desktop' })).toBeVisible();
  expect(screen.getByRole('navigation', { name: 'Main' })).toHaveTextContent('Legacy');
});

it('keeps the classic layout for a person whose box says classic_desktop', async () => {
  hub(newSpacesDocument({ classic_desktop: true }));
  renderApp({ token: 'owner-demo', mock: false });
  expect(await screen.findByRole('button', { name: /screens and apps/ })).toBeVisible();
  expect(screen.queryByRole('region', { name: 'Spaces desktop' })).not.toBeInTheDocument();
});

it('keeps the Spaces shell and its owner Stop action when the box cannot answer', async () => {
  const { requests } = hub(503);
  const user = userEvent.setup();
  renderApp({ token: 'owner-demo', mock: false });
  const message = await screen.findByText(/^Could not open Spaces\./);
  expect(message).toHaveAttribute('role', 'alert');
  expect(within(message).getByRole('button', { name: 'Try again' })).toBeVisible();
  expect(screen.queryByRole('button', { name: /screens and apps/ })).not.toBeInTheDocument();
  await user.click(screen.getByRole('link', { name: 'STOP' }));
  const stop = within(await screen.findByRole('region', { name: 'Stop' }));
  const all = await stop.findByRole('button', { name: 'STOP EVERYTHING' });
  await waitFor(() => expect(all).toBeEnabled());
  await user.click(all);
  expect(requests).not.toContain('PUT /v1/agents/kill-switch');
  await user.click(within(await screen.findByRole('alertdialog')).getByRole('button', { name: 'Stop AI agent requests' }));
  expect(await stop.findByText('AI agent requests blocked · confirmed')).toBeVisible();
  expect(requests.filter(call => call === 'PUT /v1/agents/kill-switch')).toHaveLength(1);
  expect(requests).not.toContain('PUT /v1/me/spaces');
});

it('recovers automatically after the first read fails, in the same shell', async () => {
  const answer = vi.fn()
    .mockReturnValueOnce(Response.json({}, { status: 503 }))
    .mockImplementation(() => Response.json(newSpacesDocument(), { headers: { etag: '"1"' } }));
  const { requests } = hub(answer);
  renderApp({ token: 'owner-demo', mock: false });
  expect(await screen.findByText(/^Could not open Spaces\./)).toBeVisible();
  const stop = screen.getByRole('link', { name: 'STOP' });
  expect(answer).toHaveBeenCalledTimes(1);
  expect(await screen.findByRole('region', { name: 'Spaces desktop' }, { timeout: 4000 })).toBeVisible();
  expect(screen.getByRole('link', { name: 'STOP' })).toBe(stop);
  expect(answer).toHaveBeenCalledTimes(2);
  expect(requests).not.toContain('PUT /v1/me/spaces');
});

it('keeps the Spaces shell if even a damaged document claims to be classic', async () => {
  const { requests } = hub(() => Response.json({ ...newSpacesDocument(), classic_desktop: true, spaces: [null] }));
  renderApp({ token: 'owner-demo', mock: false });
  expect(await screen.findByText(/invalid Spaces document/)).toBeVisible();
  expect(screen.getByRole('link', { name: 'STOP' })).toBeVisible();
  expect(screen.queryByRole('button', { name: /screens and apps/ })).not.toBeInTheDocument();
  expect(requests).not.toContain('PUT /v1/me/spaces');
});

it('saves the switch back to classic on the box, and the switch back to Spaces', async () => {
  const user = userEvent.setup();
  const { puts } = hub();
  renderApp({ token: 'owner-demo', mock: false, route: '/settings/desktop' });
  const toggle = await screen.findByRole('checkbox', { name: 'Spaces desktop' });
  await waitFor(() => expect(toggle).toBeChecked());
  await user.click(toggle);
  await waitFor(() => expect(puts.at(-1)?.classic_desktop).toBe(true));
  await waitFor(() => expect(screen.getByRole('checkbox', { name: 'Spaces desktop' })).not.toBeChecked());
  await user.click(screen.getByRole('checkbox', { name: 'Spaces desktop' }));
  await waitFor(() => expect(puts.at(-1)?.classic_desktop).toBe(false));
  expect(screen.getByRole('checkbox', { name: 'Spaces desktop' })).toBeChecked();
});

it('says the choice is saved on the box, and never calls Spaces a preview', async () => {
  hub();
  renderApp({ token: 'owner-demo', mock: false, route: '/settings/desktop' });
  expect(await screen.findByText(/saved on your box/)).toBeVisible();
  expect(document.body).not.toHaveTextContent(/preview/i);
});
