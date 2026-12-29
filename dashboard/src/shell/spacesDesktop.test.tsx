// SPDX-License-Identifier: Apache-2.0
import type { SpacesDocument } from '@onemind/sdk';
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, it, vi } from 'vitest';
import { renderApp } from '../test/helpers';
import { newSpacesDocument } from '../test/spacesHub';
import { CHOICE_WAIT_MS } from './spacesDesktop';

function hub(initial: SpacesDocument | number | (() => Response | Promise<Response>) = newSpacesDocument()) {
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

async function openStopWithKeyboard(user: ReturnType<typeof userEvent.setup>, trigger = screen.getByRole('button', { name: 'STOP' })) {
  expect(trigger).toBeVisible();
  expect(trigger).toHaveAttribute('aria-expanded', 'false');
  trigger.focus();
  await user.keyboard('{Enter}');
  const panel = screen.getByRole('group', { name: 'Stop' });
  expect(trigger).toHaveAttribute('aria-expanded', 'true');
  expect(trigger).toHaveAttribute('aria-controls', panel.id);
  return within(panel);
}

async function stopAgentsWithKeyboard(user: ReturnType<typeof userEvent.setup>, panel: ReturnType<typeof within>, requests: string[]) {
  const stop = panel.getByRole('button', { name: 'Stop AI agents' });
  expect(stop).toHaveAccessibleName('Stop AI agents');
  expect(stop).toBeEnabled();
  expect(stop).not.toHaveAttribute('aria-disabled', 'true');
  expect(requests).not.toContain('PUT /v1/agents/kill-switch');
  stop.focus();
  await user.keyboard('{Enter}');
  expect(await panel.findByText('Stopped and confirmed by the hub.')).toBeVisible();
  expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'STOP. Stopped now: AI agents' })).toBeVisible();
  expect(requests.filter(call => call === 'PUT /v1/agents/kill-switch')).toHaveLength(1);
  expect(requests).not.toContain('PUT /v1/me/spaces');
}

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

it('opens the classic layout at once for a person who chose it, never the Spaces desktop first', async () => {
  let answer: (response: Response) => void = () => undefined;
  const { requests } = hub(() => new Promise<Response>((resolve) => { answer = resolve; }));
  renderApp({ token: 'owner-demo', mock: false });
  expect(await screen.findByText('Opening your desktop…')).toBeVisible();
  // Neither desktop has started: the box was asked for the choice and for nothing a desktop shows.
  await waitFor(() => expect(requests).toContain('GET /v1/me/spaces'));
  expect(requests).not.toContain('GET /v1/status');
  expect(screen.queryByText('STOP')).toBeNull();
  answer(Response.json(newSpacesDocument({ classic_desktop: true }), { headers: { etag: '"1"' } }));
  expect(await screen.findByRole('button', { name: /screens and apps/ })).toBeVisible();
});

it('offers Stop after a moment when the box says nothing at all', async () => {
  hub(() => new Promise<Response>(() => {}));
  renderApp({ token: 'owner-demo', mock: false });
  expect(await screen.findByText('Opening your desktop…')).toBeVisible();
  // In the bar STOP is a button once its controls are there (shell/bar/StopItem.tsx).
  const stop = await screen.findByRole('button', { name: /^STOP/ }, { timeout: CHOICE_WAIT_MS + 1500 });
  expect(stop).toBeVisible();
  await userEvent.setup().click(stop);
  expect(await screen.findByRole('checkbox', { name: 'AI agents' })).toBeVisible();
  expect(screen.queryByText('Opening your desktop…')).toBeNull();
});

it('keeps the Spaces shell and its owner Stop action when the box cannot answer', async () => {
  const { requests } = hub(503);
  const user = userEvent.setup();
  renderApp({ token: 'owner-demo', mock: false });
  const message = await screen.findByText(/^Could not open Spaces\./);
  expect(message).toHaveAttribute('role', 'alert');
  expect(within(message).getByRole('button', { name: 'Try again' })).toBeVisible();
  expect(screen.queryByRole('button', { name: /screens and apps/ })).not.toBeInTheDocument();
  await stopAgentsWithKeyboard(user, await openStopWithKeyboard(user), requests);
});

it('recovers automatically after the first read fails, in the same shell', async () => {
  const answer = vi.fn()
    .mockReturnValueOnce(Response.json({}, { status: 503 }))
    .mockImplementation(() => Response.json(newSpacesDocument(), { headers: { etag: '"1"' } }));
  const { requests } = hub(answer);
  const user = userEvent.setup();
  renderApp({ token: 'owner-demo', mock: false });
  expect(await screen.findByText(/^Could not open Spaces\. OneMind is not answering yet\. It tries again by itself\./)).toBeVisible();
  const trigger = screen.getByRole('button', { name: 'STOP' });
  expect(answer).toHaveBeenCalledTimes(1);
  const panel = await openStopWithKeyboard(user, trigger);
  expect(panel.getByRole('button', { name: 'Stop AI agents' })).not.toHaveAttribute('aria-disabled', 'true');
  expect(requests).not.toContain('PUT /v1/me/spaces');
  expect(await screen.findByRole('region', { name: 'Spaces desktop' }, { timeout: 4000 })).toBeVisible();
  expect(screen.getByRole('button', { name: 'STOP' }) === trigger).toBe(true);
  expect(trigger).toHaveAttribute('aria-expanded', 'true');
  expect(answer).toHaveBeenCalledTimes(2);
  await stopAgentsWithKeyboard(user, panel, requests);
});

it('keeps the Spaces shell if even a damaged document claims to be classic', async () => {
  const { requests } = hub(() => Response.json({ ...newSpacesDocument(), classic_desktop: true, spaces: [null] }));
  const user = userEvent.setup();
  renderApp({ token: 'owner-demo', mock: false });
  expect(await screen.findByText(/invalid Spaces document/)).toBeVisible();
  expect(screen.queryByRole('button', { name: /screens and apps/ })).not.toBeInTheDocument();
  await stopAgentsWithKeyboard(user, await openStopWithKeyboard(user), requests);
});

it('keeps STOP read-only for a non-owner while Spaces cannot open', async () => {
  const { requests } = hub(503);
  const user = userEvent.setup();
  renderApp({ token: 'guest-demo', mock: false });
  expect(await screen.findByText(/^Could not open Spaces\./)).toBeVisible();
  const panel = await openStopWithKeyboard(user);
  expect(panel.getByText(/Only the owner of this box can stop and resume/)).toBeVisible();
  expect(panel.getByRole('link', { name: 'Open the Stop page' })).toHaveAttribute('href', '/stop');
  expect(panel.queryByRole('button', { name: 'Stop AI agents' })).not.toBeInTheDocument();
  expect(requests).not.toContain('PUT /v1/agents/kill-switch');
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
