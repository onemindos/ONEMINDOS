// SPDX-License-Identifier: Apache-2.0
// Home is one window: the dock, the search, the menus and the Apps window all open it, on the Spaces desktop and on the classic one.
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { renderApp } from '../../test/helpers';
import { spacesResponse, withClassicDesktop } from '../../test/spacesHub';

const hub = async (input: string | URL) => {
  const path = new URL(String(input), window.location.origin).pathname;
  if (path === '/v1/me/spaces') return spacesResponse();
  if (path === '/v1/builtin-apps' || path === '/v1/system-apps') return Response.json([]);
  return Response.json({ error: 'not_found' }, { status: 404 });
};
afterEach(() => {
  window.localStorage.clear(); // the open windows of one test are not those of the next
  vi.unstubAllGlobals();
});

const dock = async () => within(await screen.findByRole('navigation', { name: 'Main' }, { timeout: 4000 }));
/** Home is open once, it is in front, and it is the window with the person's own cards. */
const homeInFront = () => waitFor(() => {
  const open = document.querySelectorAll<HTMLElement>('[data-window-id="home"]');
  expect(open).toHaveLength(1);
  expect(open[0]).toBeVisible();
  expect(open[0]!.querySelector('.dsk-window-body')).not.toHaveAttribute('inert');
  expect(open[0]!.querySelector('.home-window-content')).not.toBeNull();
}, { timeout: 4000 });

const start = (answer: typeof fetch | typeof hub, route = '/') => {
  vi.stubGlobal('fetch', answer);
  renderApp({ token: 'owner-demo', mock: false, route });
};
const fromDock = async (user: ReturnType<typeof userEvent.setup>) => user.click(await (await dock()).findByRole('link', { name: 'Home' }));
/** Put it in the dock and take it from there again: the window that comes back is the same one. */
async function andBackFromTheDock(user: ReturnType<typeof userEvent.setup>) {
  await homeInFront();
  await user.click(screen.getByRole('button', { name: 'Minimise Home' }));
  await waitFor(() => expect(document.querySelector('[data-window-id="home"]')).not.toBeVisible());
  await fromDock(user);
  await homeInFront();
}

describe.each([['Spaces', () => vi.fn(hub)], ['classic', () => withClassicDesktop(hub)]] as const)('Home on the %s desktop', (_, box) => {
  it('opens from the dock while no window is open', async () => {
    const user = userEvent.setup();
    start(box());
    await fromDock(user);
    await andBackFromTheDock(user);
  });

  it('opens from the search over everything', async () => {
    const user = userEvent.setup();
    start(box());
    await dock();
    await user.keyboard('{Control>}k{/Control}');
    await user.type(await screen.findByRole('combobox'), 'Home');
    await user.click((await screen.findAllByRole('option')).find(option => option.textContent?.startsWith('Home'))!);
    await andBackFromTheDock(user);
  });
});

it('opens from the Apps window of the Spaces desktop', async () => {
  const user = userEvent.setup();
  start(hub, '/spaces-apps');
  const apps = await screen.findByRole('region', { name: 'OneMind apps' }, { timeout: 4000 });
  await user.click(await within(apps).findByRole('link', { name: 'Home' }));
  await andBackFromTheDock(user);
});

it('opens from the launcher, the list of apps of the classic desktop', async () => {
  const user = userEvent.setup();
  start(withClassicDesktop(hub));
  await user.click((await dock()).getByRole('button', { name: /all screens and apps/ }));
  await user.click(within(await screen.findByRole('dialog', { name: 'Launcher' })).getByRole('link', { name: 'Home' }));
  await andBackFromTheDock(user);
});

it('opens from the Desktop menu, which the bar has while no Space is known', async () => {
  const user = userEvent.setup();
  start(async () => Response.json({ error: 'not_found' }, { status: 404 }));
  await user.click(await screen.findByRole('button', { name: 'Desktop menu' }, { timeout: 4000 }));
  await user.click(await screen.findByRole('link', { name: 'Open Home' }));
  await homeInFront();
  await fromDock(user);
  await homeInFront();
});
