// SPDX-License-Identifier: Apache-2.0
// One bar: everything a person can do with a Space is in the menu under its name, also while an app is in front.
import { act, fireEvent, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, it, vi } from 'vitest';
import { renderApp, seriousViolations } from '../../test/helpers';
import { editSpace, openSpaceMenu, reportedDisplays, spaceName } from '../../test/spacesHub';
import type { Space, SpacesDocument } from './model';

const work: Space = { id: 'work', name: 'Work', place_id: null, kind: 'panels', layout: 'one', split: 0.5, wallpaper: 'default', slots: [] };
const overview: Space = { ...work, id: 'overview', name: 'Overview' };

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

type Save = () => Response | undefined | Promise<Response | undefined>;
/** A hub that keeps the Spaces document. `answer` may hold a save back, or refuse it with its own response. While it is `down` it gives the document to nobody. */
function hub(space: Partial<Space> = {}, over: Partial<SpacesDocument> = {}) {
  let doc: SpacesDocument = { version: 1, classic_desktop: false, active_space_id: 'work', display_pins: {}, spaces: [overview, { ...work, ...space }], ...over };
  let revision = 0;
  let answer: Save = () => undefined;
  let down = false;
  const asked: string[] = [];
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    const path = new URL(url).pathname;
    asked.push(`${init?.method ?? 'GET'} ${path}`);
    if (path === '/v1/sites') return Response.json([{ id: 'shed', name: 'Garden shed', anchors: [], floors: [], areas: [] }]);
    if (path === '/v1/system/display') return Response.json(reportedDisplays);
    if (path !== '/v1/me/spaces') return Response.json({ error: 'not_found' }, { status: 404 });
    if (init?.method === 'PUT') {
      const refused = await answer();
      if (refused) return refused;
      if (new Headers(init.headers).get('if-match') !== `"${revision}"`) return Response.json({ error: 'stale_precondition' }, { status: 412 });
      doc = JSON.parse(String(init.body)) as SpacesDocument;
      revision += 1;
    } else if (down) return Response.json({ error: 'unavailable', message: 'The hub is not ready.' }, { status: 503 });
    return Response.json(doc, { headers: { etag: `"${revision}"` } });
  }));
  return { asked, get doc() { return doc; }, set answer(next: Save) { answer = next; }, set down(next: boolean) { down = next; } };
}
const refuse = () => Response.json({ error: 'permission_denied', message: 'This account cannot save Spaces.' }, { status: 403 });
const saves = (asked: string[]) => asked.filter(call => call.startsWith('PUT')).length;

async function start(route = '/', token = 'owner-demo') {
  const user = userEvent.setup();
  renderApp({ token, route, mock: false });
  await screen.findByRole('button', { name: /^Space menu, current Space: / });
  return user;
}
const names = (menu: Awaited<ReturnType<typeof openSpaceMenu>>) => menu.getAllByRole('button').map(item => item.textContent);

it('says only the Space while no window is in front, and the app beside it when one is', async () => {
  hub();
  await start('/');
  const left = within(screen.getByRole('group', { name: 'OneMind, Space and app' }));
  expect(left.getAllByRole('button', { expanded: false }).map(item => item.getAttribute('aria-label'))).toEqual(['OneMind menu', 'Space menu, current Space: Work']);
  await userEvent.click(screen.getByRole('link', { name: /^Approvals/ }));
  expect(await left.findByRole('button', { name: 'Approvals menu' })).toBeVisible();
});

it('does everything with one click while an app is in front, and leaves the app open', async () => {
  const box = hub();
  const user = await start('/approvals');
  const app = await screen.findByRole('region', { name: 'Approvals' });
  const inFront = () => {
    expect(app).toBeVisible();
    expect(app.isConnected).toBe(true);
    expect(screen.getByRole('button', { name: 'Approvals menu' })).toBeVisible();
    expect(spaceName(box.doc.spaces[1]!.name)).toHaveFocus();
  };
  // The page behind is locked for the pointer and the keyboard; the menu is not part of it.
  const page = document.querySelector('.dsk-desktop')!;
  expect(page).toHaveAttribute('inert');
  expect(page.contains((await openSpaceMenu(user)).getByRole('button', { name: 'Edit this Space' }))).toBe(false);

  await user.click((await editSpace(user)).getByRole('button', { name: 'Add a panel' }));
  await user.click(within(screen.getByRole('dialog', { name: 'Choose a panel' })).getByRole('button', { name: 'Files' }));
  await waitFor(() => expect(box.doc.spaces[1]?.slots).toEqual([{ tabs: ['files'], active_tab: 0 }]));
  inFront();

  let edit = await editSpace(user);
  await user.click(edit.getByRole('button', { name: 'Grid' }));
  await waitFor(() => expect(box.doc.spaces[1]?.layout).toBe('grid'));
  await user.type(edit.getByRole('textbox', { name: 'Layout name' }), 'Morning{Enter}');
  expect(await edit.findByText('Saved as Morning.')).toBeVisible();
  await user.keyboard('{Escape}');
  await waitFor(() => expect(box.doc.spaces[1]?.saved_layouts).toMatchObject([{ name: 'Morning', windows: [{ path: '/approvals' }] }]));
  inFront();

  edit = await editSpace(user);
  const name = edit.getByRole('textbox', { name: 'Name' });
  await user.clear(name);
  await user.type(name, 'Workshop');
  await user.tab();
  await user.keyboard('{Escape}');
  await waitFor(() => expect(box.doc.spaces[1]?.name).toBe('Workshop'));
  inFront();

  // The layout was saved with this app open, so going back to it keeps the app open.
  await user.click((await editSpace(user)).getByRole('button', { name: 'Morning' }));
  expect(await screen.findByRole('region', { name: 'Approvals' })).toBeVisible();
});

it('opens, moves and closes with the keyboard, and gives the focus back to the name', async () => {
  hub();
  const user = await start();
  const name = spaceName('Work');
  name.focus();
  await user.keyboard('{Enter}');
  const menu = screen.getByRole('group', { name: 'Space menu' });
  const item = (label: string | RegExp) => within(menu).getByRole('button', { name: label });
  expect(item('Work Alt 1')).toHaveFocus();
  await user.keyboard('{ArrowDown}');
  expect(item('New Space')).toHaveFocus();
  await user.keyboard('{ArrowUp}{ArrowUp}');
  expect(item('Overview Alt 0')).toHaveFocus();
  await user.keyboard('{ArrowUp}');
  expect(item('Edit this Space')).toHaveFocus();
  await user.keyboard('{Home}');
  expect(item('Overview Alt 0')).toHaveFocus();
  await user.keyboard('{End}');
  expect(item('Edit this Space')).toHaveFocus();
  expect(await seriousViolations()).toEqual([]);
  await user.keyboard('{Escape}');
  expect(menu).not.toBeVisible();
  expect(name).toHaveFocus();
  expect(name).toHaveAttribute('aria-expanded', 'false');

  await user.keyboard('{ArrowDown}');
  expect(menu).toBeVisible();
  await user.keyboard('{End}{Tab}');
  expect(menu).not.toBeVisible();

  // The arrow keys belong to a dialog once it is open.
  await editSpace(user);
  const field = screen.getByRole('textbox', { name: 'Layout name' });
  await user.type(field, 'ab{Home}c');
  expect(field).toHaveValue('cab');
  await user.keyboard('{Escape}');
  expect(name).toHaveFocus();
});

it('lists Spaces, New Space and one place to edit; the panel to edit offers only what fits', async () => {
  const layout = { id: 'a', name: 'Morning', kind: 'desktop', layout: 'one', split: 0.5, wallpaper: 'default', slots: [], display_id: null, windows: [] } as const;
  hub({}, { spaces: [overview, work, { ...work, id: 'free', name: 'Free', kind: 'desktop', place_id: 'shed', saved_layouts: [{ ...layout, slots: [], windows: [] }] }] });
  const user = await start();
  const spaces = ['Overview Alt 0', 'Work Alt 1', 'Free Alt 2', 'New Space'];
  expect(names(await openSpaceMenu(user))).toEqual([...spaces, 'Edit this Space']);
  let edit = await editSpace(user);
  expect(edit.getByRole('button', { name: 'Grid' })).toBeVisible();
  expect(edit.queryByRole('group', { name: 'Saved layouts' })).toBeNull();
  expect(edit.getByRole('combobox', { name: 'Place' })).toHaveValue('');
  await user.keyboard('{Escape}');

  await user.click((await openSpaceMenu(user)).getByRole('button', { name: 'Free Alt 2' }));
  expect(names(await openSpaceMenu(user))).toEqual([...spaces, 'Edit this Space']);
  edit = await editSpace(user);
  // No panels to lay out on a free desktop.
  expect(edit.queryByRole('button', { name: 'Grid' })).toBeNull();
  expect(edit.queryByRole('button', { name: 'Add a panel' })).toBeNull();
  expect(edit.getByRole('button', { name: 'Morning' })).toBeVisible();
  await waitFor(() => expect(edit.getByRole('combobox', { name: 'Place' })).toHaveDisplayValue('Garden shed'));
  expect(await seriousViolations()).toEqual([]);
  await user.keyboard('{Escape}');
  expect(screen.getByRole('heading', { level: 1, name: 'Free' })).toHaveClass('om-visually-hidden');

  await user.click((await openSpaceMenu(user)).getByRole('button', { name: 'Overview Alt 0' }));
  expect(names(await openSpaceMenu(user))).toEqual(spaces);
  expect(document.querySelector('.spaces-toolbar')).toBeNull();
});

it('says how many windows are open in each Space, also in one that is not shown', async () => {
  hub();
  const user = await start('/approvals');
  await screen.findByRole('region', { name: 'Approvals' });
  expect(names(await openSpaceMenu(user))).toEqual(['Overview Alt 0', 'Work 1 window Alt 1', 'New Space', 'Edit this Space']);
  await user.click((await openSpaceMenu(user)).getByRole('button', { name: 'Overview Alt 0' }));
  await waitFor(() => expect(document.querySelector('[data-window-id=approvals]')).toBeNull());
  expect(names(await openSpaceMenu(user))).toEqual(['Overview Alt 0', 'Work 1 window Alt 1', 'New Space']);
});

it('is quiet while saving, says "Saving…" only after a second, and goes quiet again', async () => {
  const box = hub({ slots: [{ tabs: ['files'], active_tab: 0 }] });
  const user = await start();
  let release!: () => void;
  box.answer = () => new Promise<undefined>(done => { release = () => done(undefined); });
  const said = (text: string) => screen.getByText(text, { selector: '[role=status]' });
  const grid = (await editSpace(user)).getByRole('button', { name: 'Grid' });
  expect(said('Saved on hub')).toHaveClass('om-visually-hidden');

  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] });
  fireEvent.click(grid);
  await act(() => vi.advanceTimersByTimeAsync(350));
  expect(saves(box.asked)).toBe(1);
  await act(() => vi.advanceTimersByTimeAsync(999));
  expect(said('Saving…')).toHaveClass('om-visually-hidden');
  await act(() => vi.advanceTimersByTimeAsync(1));
  expect(said('Saving…')).not.toHaveClass('om-visually-hidden');
  vi.useRealTimers();
  release();
  await waitFor(() => expect(said('Saved on hub')).toHaveClass('om-visually-hidden'));
  expect(box.doc.spaces[1]?.layout).toBe('grid');
});

it('marks the name when the hub refuses, says why where it is seen, and tries again or reloads', async () => {
  const box = hub();
  const user = await start('/approvals');
  await screen.findByRole('region', { name: 'Approvals' });
  box.answer = refuse;
  const arrange = async (to: string) => {
    await user.click((await editSpace(user)).getByRole('button', { name: to }));
    await user.keyboard('{Escape}');
  };
  const failed = () => screen.findByRole('button', { name: 'Space menu, current Space: Work, changes not saved' });
  await arrange('Grid');
  const name = await failed();
  expect(screen.getByText('Changes not saved', { selector: '[role=status]' })).toBeInTheDocument();
  // Seen without opening the menu, over the app: not on the page behind it.
  const message = screen.getByRole('alert');
  expect(message).toHaveTextContent('Your last change was not saved. This account cannot save Spaces.');
  expect(message.closest('[inert]')).toBeNull();

  await user.click(name);
  const menu = within(screen.getByRole('group', { name: 'Space menu' }));
  expect(names(menu).slice(0, 2)).toEqual(['Try again', 'Reload from hub']);
  expect(menu.getByText(/This account cannot save Spaces\./)).toBeVisible();
  expect(menu.getByRole('button', { name: 'Try again' })).toHaveFocus();
  await user.click(menu.getByRole('button', { name: 'Try again' }));
  await waitFor(() => expect(saves(box.asked)).toBe(2));
  await failed();
  expect(box.doc.spaces[1]?.layout).toBe('one');

  box.answer = () => undefined;
  await user.click(within(screen.getByRole('alert')).getByRole('button', { name: 'Try again' }));
  await waitFor(() => expect(box.doc.spaces[1]?.layout).toBe('grid'));
  expect(screen.queryByRole('alert')).toBeNull();
  expect(spaceName('Work')).toHaveFocus();

  // Reload drops the refused change and shows what the hub has.
  box.answer = refuse;
  await arrange('Two');
  await failed();
  await user.click((await openSpaceMenu(user)).getByRole('button', { name: 'Reload from hub' }));
  await waitFor(() => expect(spaceName('Work')).toHaveFocus());
  expect((await editSpace(user)).getByRole('button', { name: 'Grid' })).toHaveAttribute('aria-pressed', 'true');
  expect(screen.queryByRole('alert')).toBeNull();
});

it('can be tried again over the app in front when the reload fails too', async () => {
  const box = hub();
  const user = await start('/approvals');
  const app = await screen.findByRole('region', { name: 'Approvals' });
  box.answer = refuse;
  await user.click((await editSpace(user)).getByRole('button', { name: 'Grid' }));
  await user.keyboard('{Escape}');
  await screen.findByRole('button', { name: 'Space menu, current Space: Work, changes not saved' });

  box.down = true;
  await user.click(within(screen.getByRole('alert')).getByRole('button', { name: 'Reload from hub' }));
  const message = await screen.findByText(/^Could not open Spaces\./);
  expect(message).toHaveAttribute('role', 'alert');
  expect(message).toHaveTextContent('Could not open Spaces. The hub is not ready.');
  // There is no Space to name now, and the page behind the app is locked: the way out is not on it.
  expect(screen.queryByRole('button', { name: /^Space menu, / })).toBeNull();
  expect(document.querySelector('.dsk-desktop')).toHaveAttribute('inert');
  expect(message.closest('[inert]')).toBeNull();
  expect(app).toBeVisible();

  box.down = false;
  await user.click(within(message).getByRole('button', { name: 'Try again' }));
  await waitFor(() => expect(spaceName('Work')).toHaveFocus());
  expect(screen.queryByRole('alert')).toBeNull();
  expect(app).toBeVisible();
  expect(app.isConnected).toBe(true);
  expect(screen.getByRole('button', { name: 'Approvals menu' })).toBeVisible();
});

it('shows a message about the Space over the app in front, until it is closed', async () => {
  const full = { tabs: Array<string>(12).fill('files'), active_tab: 0 };
  hub({ layout: 'grid', slots: [full, full, full, full] });
  const user = await start('/approvals');
  await screen.findByRole('region', { name: 'Approvals' });
  await user.click((await editSpace(user)).getByRole('button', { name: 'Add a panel' }));
  const picker = within(screen.getByRole('dialog', { name: 'Choose a panel' }));
  expect(picker.getByRole('button', { name: 'Files' })).toHaveAccessibleDescription('Already in this Space. Bring the panel forward.');
  await user.click(picker.getByRole('button', { name: 'Activity' }));
  const message = await screen.findByRole('alert');
  expect(message).toHaveTextContent('This panel has reached its tab limit.');
  expect(message.closest('[inert]')).toBeNull();
  await user.click(within(message).getByRole('button', { name: 'Close this message' }));
  expect(screen.queryByRole('alert')).toBeNull();
  expect(spaceName('Work')).toHaveFocus();
});

it('gives a person who may only look their own Spaces, and nothing the owner alone may see', async () => {
  const box = hub({ display_id: 'HDMI-A-1' }, { display_pins: { 'HDMI-A-2': 'work' } });
  const user = await start('/', 'guest-demo');
  expect(names(await openSpaceMenu(user))).toEqual(['Overview Alt 0', 'Work Alt 1', 'New Space', 'Edit this Space']);
  const menu = await editSpace(user);
  // The names of the box's displays are the owner's to read: the panel asks for none and says it does not know.
  expect(menu.getByRole('combobox', { name: 'Layout display' })).toHaveDisplayValue('HDMI-A-1 (availability unknown)');
  expect(menu.getByRole('link', { name: 'HDMI-A-2 (availability unknown)' })).toHaveAttribute('href', '/display/HDMI-A-2?kiosk=1');
  expect(box.asked).not.toContain('GET /v1/system/display');

  await user.click(menu.getByRole('button', { name: 'Add a panel' }));
  const panels = within(screen.getByRole('dialog', { name: 'Choose a panel' }));
  expect(panels.queryByRole('button', { name: 'Machines' })).toBeNull();
  await user.keyboard('{Escape}');

  box.answer = refuse;
  await user.click((await openSpaceMenu(user)).getByRole('button', { name: 'Overview Alt 0' }));
  expect(await screen.findByRole('alert')).toHaveTextContent('This account cannot save Spaces.');
  expect(box.doc.active_space_id).toBe('work');
});
