// SPDX-License-Identifier: Apache-2.0
import type { SpacesDocument } from '@onemind/sdk';
import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, it, vi } from 'vitest';
import { renderApp } from '../test/helpers';
import { newSpacesDocument } from '../test/spacesHub';

function hub(initial: SpacesDocument | number = newSpacesDocument()) {
  let doc = typeof initial === 'number' ? undefined : initial;
  let revision = 1;
  const puts: SpacesDocument[] = [];
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    const path = new URL(String(url), window.location.origin).pathname;
    if (path === '/v1/sites') return Response.json([]);
    if (path !== '/v1/me/spaces') return Response.json({}, { status: 404 });
    if (!doc) return Response.json({}, { status: typeof initial === 'number' ? initial : 500 });
    if (init?.method === 'PUT') {
      if (new Headers(init.headers).get('if-match') !== `"${revision}"`) return Response.json({}, { status: 412 });
      doc = JSON.parse(String(init.body)) as SpacesDocument;
      puts.push(doc);
      revision += 1;
    }
    return Response.json(doc, { headers: { etag: `"${revision}"` } });
  }));
  return { puts };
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

it('falls back to the classic layout when the box cannot answer', async () => {
  hub(500);
  renderApp({ token: 'owner-demo', mock: false });
  expect(await screen.findByRole('button', { name: /screens and apps/ })).toBeVisible();
  expect(screen.queryByRole('region', { name: 'Spaces desktop' })).not.toBeInTheDocument();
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
