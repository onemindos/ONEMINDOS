// SPDX-License-Identifier: Apache-2.0
import { afterEach, expect, it, vi } from 'vitest';
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { renderApp } from '../../test/helpers';
import { editSpace, openSpaceChooser, openSpaceMenu, reportedDisplays, sameModelDisplays, spaceName } from '../../test/spacesHub';
import { addPanel, clampSplit, LAYOUTS, layoutSpace, panelPlacement, selectSpace, type Space, type SpacesDocument } from './model';
import { encodeSpaceKit } from './kitFile';

const space: Space = { id: 'work', name: 'Work', place_id: null, kind: 'panels', layout: 'one', split: 0.5, wallpaper: 'default', slots: [] };
const overview = { ...space, id: 'overview', name: 'Overview' };

afterEach(() => vi.unstubAllGlobals());

it('calculates the five layouts and keeps the tabs when a layout shrinks', () => {
  expect(Object.values(LAYOUTS).map(layout => layout.size)).toEqual([1, 2, 2, 3, 4]);
  const first = addPanel(space, 'files')!;
  const second = addPanel(first, 'approvals')!;
  const third = addPanel(second, 'map')!;
  expect(third.layout).toBe('main-two');
  expect(third.slots).toHaveLength(3);
  expect(layoutSpace(third, 'one')!.slots).toEqual([{ tabs: ['files', 'approvals', 'map'], active_tab: 0 }]);
  expect(layoutSpace(third, 'main-side')!.split).toBe(0.66);
  expect([clampSplit(-0.2), clampSplit(0.6241), clampSplit(1)]).toEqual([0.25, 0.624, 0.78]);
});

it('treats repeated and unknown Space links as no-ops', () => {
  const doc: SpacesDocument = { version: 1, classic_desktop: false, active_space_id: 'overview', spaces: [overview, space] };
  expect(selectSpace(doc, 'overview')).toBe(doc);
  expect(selectSpace(doc, 'missing')).toBe(doc);
  const changed = selectSpace(doc, 'work');
  expect(changed.active_space_id).toBe('work');
  expect(selectSpace(changed, 'work')).toBe(changed);
});

it('brings old Map and Fabric tabs forward as the same apps', () => {
  const saved = { ...space, slots: [{ tabs: ['onemap', 'onefleet'], active_tab: 0 }] };
  expect(panelPlacement(saved, 'map')).toEqual({ slot: 0, tab: 0 });
  expect(panelPlacement(saved, 'fabric')).toEqual({ slot: 0, tab: 1 });
  expect(saved.slots[0]?.tabs).toEqual(['onemap', 'onefleet']);
});

function setupSpaces(initial: Space = space, {
  sites = [], display_pins = {}, displays = reportedDisplays,
}: { sites?: { id: string; name: string }[]; display_pins?: SpacesDocument['display_pins']; displays?: typeof reportedDisplays } = {}) {
  let revision = 0;
  let doc: SpacesDocument = { version: 1, classic_desktop: false, active_space_id: 'work', display_pins, spaces: [overview, initial] };
  const requests: string[] = [];
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    const path = new URL(url).pathname;
    if (path === '/v1/sites') return Response.json(sites.map(site => ({ ...site, anchors: [], floors: [], areas: [] })));
    if (path === '/v1/system/display') return Response.json(displays);
    if (path !== '/v1/me/spaces') return Response.json({ error: 'not_found' }, { status: 404 });
    if (init?.method === 'PUT') {
      const match = new Headers(init.headers).get('if-match');
      requests.push(match ?? 'missing');
      if (match !== `"${revision}"`) return Response.json({ error: 'stale_precondition' }, { status: 412 });
      doc = JSON.parse(String(init.body)) as SpacesDocument;
      revision += 1;
    }
    return Response.json(doc, { headers: { etag: `"${revision}"` } });
  }));
  const user = userEvent.setup();
  async function mount() {
    const app = renderApp({ token: 'owner-demo', route: '/settings/desktop', mock: false });
    const toggle = await screen.findByRole('checkbox', { name: 'Spaces desktop' });
    if (!(toggle as HTMLInputElement).checked) await user.click(toggle);
    await user.click(await screen.findByRole('button', { name: 'Close Settings' }));
    return app;
  }
  return { requests, user, mount, get doc() { return doc; } };
}

it('reuses a saved place Space and gives a new place a single usable Map panel', async () => {
  const fixture = setupSpaces({ ...space, place_id: 'home' }, { sites: [
    { id: 'home', name: 'Home' }, { id: 'shed', name: 'Workshop' },
  ] });
  const { mount, user } = fixture;
  await mount();
  async function openPlace(name: string) {
    await screen.findByRole('region', { name: 'Spaces desktop' });
    await user.click((await openSpaceMenu(user)).getByRole('button', { name: /^Overview/ }));
    const places = within(await screen.findByRole('region', { name: 'Places' }));
    await user.click(await places.findByRole('link', { name: new RegExp(`^${name}`) }));
  }

  await openPlace('Home');
  await waitFor(() => expect(fixture.doc.active_space_id).toBe('work'));
  expect(fixture.doc.spaces.filter(item => item.place_id === 'home')).toHaveLength(1);
  expect(fixture.doc.spaces.find(item => item.id === 'work')?.slots).toEqual([]);

  await openPlace('Workshop');
  expect(await screen.findByRole('region', { name: 'Plan of Workshop' })).toBeVisible();
  await waitFor(() => expect(fixture.doc.spaces.find(item => item.id === fixture.doc.active_space_id))
    .toMatchObject({ place_id: 'shed', slots: [{ tabs: ['map'], active_tab: 0 }] }));
  const saved = fixture.doc.active_space_id;

  await openPlace('Workshop');
  await waitFor(() => expect(fixture.doc.active_space_id).toBe(saved));
  expect(fixture.doc.spaces.filter(item => item.place_id === 'shed')).toHaveLength(1);
});

it('saves a Space and its named layouts on the hub and restores panels and floating windows', async () => {
  const fixture = setupSpaces();
  const { mount, requests, user } = fixture;
  const first = await mount();
  await screen.findByRole('region', { name: 'Spaces desktop' });
  const settings = await editSpace(user);
  await user.clear(settings.getByRole('textbox', { name: 'Name' }));
  await user.type(settings.getByRole('textbox', { name: 'Name' }), 'Workshop');
  await user.tab();
  await settings.findByRole('option', { name: 'Wall TV (HDMI-A-1)' });
  await user.selectOptions(settings.getByRole('combobox', { name: 'Layout display' }), 'HDMI-A-1');
  expect(settings.getByRole('radio', { name: 'Use desktop wallpaper' })).toBeChecked();
  settings.getByRole('radio', { name: 'Dawn' }).focus();
  await user.keyboard(' ');
  expect(settings.getByRole('radio', { name: 'Dawn' })).toBeChecked();
  expect(settings.getByRole('button', { name: 'One' })).toHaveAttribute('aria-pressed', 'true');
  settings.getByRole('button', { name: 'Two' }).focus();
  await user.keyboard('{Enter}');
  expect(settings.getByRole('button', { name: 'Two' })).toHaveAttribute('aria-pressed', 'true');
  await user.click(settings.getByRole('button', { name: 'Add a panel' }));
  await user.click(within(screen.getByRole('dialog', { name: 'Choose a panel' })).getByRole('button', { name: 'Approvals' }));
  await waitFor(() => expect(fixture.doc.spaces[1]).toMatchObject({ name: 'Workshop', layout: 'two', wallpaper: 'dawn', slots: [{ tabs: ['approvals'] }] }));
  expect(requests[0]).toBe('"0"');
  first.unmount();
  const second = await mount();
  expect(await screen.findByRole('heading', { name: 'Workshop' })).toBeVisible();
  const workspace = screen.getByRole('region', { name: 'Spaces desktop' });
  expect(workspace).toHaveAttribute('data-wallpaper', 'dawn');
  const wallpaper = second.container.querySelector<HTMLElement>('.dsk > .dsk-space-wallpaper');
  expect(wallpaper).toBeInTheDocument();
  expect(workspace).not.toContainElement(wallpaper);
  expect((await editSpace(user)).getByRole('button', { name: 'Two' })).toHaveAttribute('aria-pressed', 'true');
  await user.keyboard('{Escape}');
  await user.click(screen.getByRole('button', { name: 'Pop out Approvals' }));
  await screen.findByRole('region', { name: 'Approvals' });
  await user.click(await screen.findByRole('button', { name: 'Approvals menu' }));
  await user.click(screen.getByRole('button', { name: 'Make it a panel of this Space' }));
  expect(await screen.findByRole('region', { name: 'Panel 1' })).toBeVisible();
  // The page of an app cannot be a panel: it needs to know which app.
  const link = document.createElement('a');
  link.href = '/apps/ghost';
  screen.getByRole('main').append(link);
  await user.click(link);
  await user.click(await screen.findByRole('button', { name: 'App not found menu' }));
  expect(screen.getByRole('button', { name: 'Full size' })).toBeVisible();
  expect(screen.queryByRole('button', { name: 'Make it a panel of this Space' })).toBeNull();
  await user.keyboard('{Escape}');
  await user.click(screen.getByRole('button', { name: 'Close App not found' }));

  const saveLayout = async (name: string) => {
    const dialog = await editSpace(user);
    await user.type(dialog.getByRole('textbox', { name: 'Layout name' }), name);
    await user.click(dialog.getByRole('button', { name: 'Save layout' }));
    await user.keyboard('{Escape}');
  };
  await saveLayout('Monitor');
  await editSpace(user);
  await user.selectOptions(screen.getByRole('combobox', { name: 'Layout display' }), 'HDMI-A-2');
  await user.keyboard('{Escape}');
  await user.click(screen.getByRole('button', { name: 'Pop out Approvals' }));
  await user.click(within(await screen.findByRole('region', { name: 'Approvals' })).getByRole('button', { name: 'Minimise Approvals' }));
  await saveLayout('Incident');
  await waitFor(() => expect(fixture.doc.spaces[1]?.saved_layouts).toMatchObject([
    { name: 'Monitor', display_id: 'HDMI-A-1', slots: [{ tabs: ['approvals'] }], windows: [] },
    { name: 'Incident', display_id: 'HDMI-A-2', slots: [], windows: [{ path: '/approvals', minimised: true }] },
  ]));
  const layouts = fixture.doc.spaces[1]!.saved_layouts!;
  const saved = async (name: string) => within((await editSpace(user)).getByRole('group', { name: 'Saved layouts' })).getByRole('button', { name });
  await user.click(await saved('Monitor'));
  expect(await screen.findByRole('region', { name: 'Panel 1' })).toBeVisible();
  expect(document.querySelector('[data-window-id=approvals]')).toBeNull();
  await user.click(screen.getByRole('button', { name: 'Close Approvals in panel 1' }));
  await user.click(await saved('Monitor'));
  expect(screen.getByRole('region', { name: 'Panel 1' })).toBeVisible();
  await user.keyboard('{Control>}{Alt>}2{/Alt}{/Control}');
  await waitFor(() => expect(fixture.doc.spaces[1]).toMatchObject({ active_layout_id: layouts[1]!.id, display_id: 'HDMI-A-2' }));
  expect(screen.queryByRole('region', { name: 'Panel 1' })).toBeNull();
  expect(document.querySelector('[data-window-id=approvals]')).toHaveAttribute('hidden');
  second.unmount();
  await mount();
  expect(await saved('Incident')).toHaveAttribute('aria-pressed', 'true');
  expect(screen.getByRole('button', { name: 'Monitor' })).toHaveAttribute('aria-pressed', 'false');
  expect(document.querySelector('[data-window-id=approvals]')).toHaveAttribute('hidden');
});

it('labels the unavailable saved hint and preserves the actual kiosk pin when changing it', async () => {
  const pins = { 'HDMI-A-1': 'work', 'HDMI-A-2': 'work' };
  const fixture = setupSpaces({ ...space, display_id: 'old-display' }, { display_pins: pins, displays: sameModelDisplays });
  const { mount, user } = fixture;
  await mount();
  await screen.findByRole('region', { name: 'Spaces desktop' });
  const dialog = await editSpace(user);
  expect(dialog.getByRole('link', { name: 'Wall TV (HDMI-A-1)' })).toHaveAttribute('href', '/display/HDMI-A-1?kiosk=1');
  expect(dialog.getByRole('link', { name: 'Wall TV (HDMI-A-2)' })).toHaveAttribute('href', '/display/HDMI-A-2?kiosk=1');
  expect(dialog.getByRole('link', { name: 'Pin a Space in Desktop settings' })).toHaveAttribute('href', '/settings/desktop');
  const select = dialog.getByRole('combobox', { name: 'Layout display' });
  expect(select).toHaveValue('old-display');
  expect(dialog.getByRole('option', { name: 'old-display (unavailable)' })).toBeDisabled();
  expect(dialog.queryByRole('option', { name: /Disabled panel/ })).toBeNull();
  await user.selectOptions(select, 'HDMI-A-2');
  await user.keyboard('{Escape}');
  expect((await editSpace(user)).getByRole('combobox', { name: 'Layout display' })).toHaveValue('HDMI-A-2');
  await user.keyboard('{Escape}');
  const chooser = await openSpaceChooser(user);
  expect(chooser.getByRole('link', { name: 'Manage display pins' })).toHaveAttribute('href', '/settings/desktop');
  await waitFor(() => expect(fixture.doc).toMatchObject({ display_pins: pins, spaces: [overview, { display_id: 'HDMI-A-2' }] }));
});

it('exports and installs a file with named layouts and creates a Space from a built-in kit', async () => {
  const fixture = setupSpaces({ ...space, name: 'Workshop', saved_layouts: [
    { ...space, id: 'monitor', name: 'Monitor', display_id: null, windows: [] },
    { ...space, id: 'incident', name: 'Incident', display_id: null, windows: [] },
  ] });
  const { mount, user } = fixture;
  await mount();
  const file = (raw: string) => Object.assign(new File([raw], 'example.onemind-space.json', { type: 'application/json' }), {
    text: async () => raw,
  });
  const openKits = async () => {
    await user.click((await openSpaceMenu(user)).getByRole('button', { name: 'New Space' }));
    return within(screen.getByRole('dialog', { name: 'New space' }));
  };
  const download = vi.fn(() => 'blob:kit');
  const revoke = vi.fn();
  vi.stubGlobal('URL', class extends URL {
    static createObjectURL = download;
    static revokeObjectURL = revoke;
  });
  const clicked = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {});
  await user.click((await editSpace(user)).getByRole('button', { name: 'Save as kit' }));
  expect(download).toHaveBeenCalledWith(expect.objectContaining({ type: 'application/json' }));
  expect(clicked.mock.contexts[0]).toHaveProperty('download', 'workshop.onemind-space.json');
  clicked.mockRestore();
  // the download link revokes its blob URL after 1 s; wait for that while the stub is still in place,
  // or the timer fires after unstubAllGlobals and jsdom has no URL.revokeObjectURL
  await vi.waitFor(() => expect(revoke).toHaveBeenCalledWith('blob:kit'), { timeout: 5000 });
  await user.keyboard('{Escape}');

  const kits = await openKits();
  expect(kits.getAllByRole('button', { name: /health|nats fabric|full desktop|blank/i })).toHaveLength(4);
  expect(kits.queryByRole('button', { name: /Greenhouse/ })).toBeNull();
  await user.upload(kits.getByLabelText('Import kit file'), file('{'));
  expect(await kits.findByRole('alert')).toHaveTextContent('not valid JSON');
  await user.upload(kits.getByLabelText('Import kit file'), file(encodeSpaceKit({
    ...fixture.doc.spaces[1]!, slots: [{ tabs: ['no-such-app'], active_tab: 0 }],
  })));
  expect(await kits.findByText('This kit requires an unavailable panel: no-such-app.')).toBeVisible();
  expect(fixture.doc.spaces).toHaveLength(2);
  await user.upload(kits.getByLabelText('Import kit file'), file(encodeSpaceKit({ ...fixture.doc.spaces[1]!, name: 'Shared workshop' })));
  expect(await screen.findByRole('heading', { name: 'Shared workshop' })).toBeVisible();
  await waitFor(() => expect(fixture.doc.spaces[2]?.saved_layouts?.map(layout => layout.name)).toEqual(['Monitor', 'Incident']));
  expect(fixture.doc.spaces[2]?.id).not.toBe(fixture.doc.spaces[1]?.id);

  const presets = await openKits();
  await user.click(presets.getByRole('button', { name: /^Health/ }));
  await waitFor(() => expect(fixture.doc.spaces[3]).toMatchObject({ name: 'Health', layout: 'main-two' }));
  expect(within(screen.getByRole('region', { name: 'Panel 1' })).getByRole('button', { name: 'Pop out Health' })).toBeVisible();
});

it('opens Projects in a Space and from a kit file that were saved under its former name', async () => {
  const fixture = setupSpaces({ ...space, slots: [{ tabs: ['projects'], active_tab: 0 }] });
  const { mount, user } = fixture;
  await mount();
  const panel = within(await screen.findByRole('region', { name: 'Panel 1' }));
  expect(await panel.findByRole('heading', { level: 1, name: 'Projects' })).toBeVisible();
  expect(panel.getByRole('button', { name: 'Pop out Projects' })).toBeVisible();

  const raw = encodeSpaceKit({ ...fixture.doc.spaces[1]!, name: 'Older kit' });
  await user.click((await openSpaceMenu(user)).getByRole('button', { name: 'New Space' }));
  await user.upload(within(screen.getByRole('dialog', { name: 'New space' })).getByLabelText('Import kit file'),
    Object.assign(new File([raw], 'older.json', { type: 'application/json' }), { text: async () => raw }));
  await waitFor(() => expect(fixture.doc.spaces[2]).toMatchObject({ name: 'Older kit', slots: [{ tabs: ['projects'] }] }));
});

it('opens the same New space dialog on Overview and in the chooser, and saves only a selected type', async () => {
  const fixture = setupSpaces();
  fixture.doc.active_space_id = 'overview';
  const { mount, requests, user } = fixture;
  await mount();
  await screen.findByRole('region', { name: 'Spaces desktop' });
  await user.click((await openSpaceMenu(user)).getByRole('button', { name: 'New Space' }));
  expect(screen.getByRole('dialog', { name: 'New space' })).toBeVisible();
  await user.keyboard('{Escape}');
  expect(spaceName('Overview')).toHaveFocus();
  expect(screen.getByText('Saved on hub')).toBeVisible();
  expect(requests).toEqual([]);

  await user.click((await openSpaceMenu(user)).getByRole('button', { name: 'New Space' }));
  within(screen.getByRole('dialog', { name: 'New space' })).getByRole('button', { name: /^Blank/ }).focus();
  await user.keyboard('{Enter}');
  await waitFor(() => expect(fixture.doc.spaces[2]).toMatchObject({ name: 'Blank', kind: 'panels', slots: [] }));
  expect(fixture.doc.active_space_id).toBe(fixture.doc.spaces[2]?.id);

  await user.click((await openSpaceChooser(user)).getByRole('button', { name: 'New space' }));
  await user.click(within(screen.getByRole('dialog', { name: 'New space' })).getByRole('button', { name: /^Full desktop/ }));
  await waitFor(() => expect(fixture.doc.spaces[3]).toMatchObject({ name: 'Full desktop', kind: 'desktop', slots: [] }));
  expect(fixture.doc.active_space_id).toBe(fixture.doc.spaces[3]?.id);
});

it('draws Home only in the Space Home; another desktop is the wallpaper, with one line until an app was opened there', async () => {
  const fixture = setupSpaces({ ...space, kind: 'desktop' });
  fixture.doc.spaces.push({ ...space, id: 'home', name: 'Home', kind: 'desktop' });
  const { user } = fixture;
  renderApp({ token: 'owner-demo', route: '/', mock: false }); // mount() would open Settings in this Space first
  const line = 'Open an app from the dock.';
  expect(await screen.findByText(line)).toBeVisible();
  expect(document.querySelector('.omd-home')).toBeNull();
  const dock = within(screen.getByRole('navigation', { name: 'Main' }));
  expect(dock.getByRole('link', { name: /^Home/ })).not.toHaveAttribute('aria-current');

  await user.click(dock.getByRole('link', { name: /^Files/ }));
  await waitFor(() => expect(screen.queryByText(line)).toBeNull());
  await user.click(await screen.findByRole('button', { name: 'Close Files' }));
  await waitFor(() => expect(document.querySelector('[data-window-id=files]')).toBeNull());
  expect(screen.queryByText(line)).toBeNull();

  await user.click((await openSpaceMenu(user)).getByRole('button', { name: /^Home/ }));
  await waitFor(() => expect(document.querySelector('.omd-home')).not.toBeNull());
  expect(dock.getByRole('link', { name: /^Home/ })).toHaveAttribute('aria-current', 'page');
});

it('searches panels from the keyboard and brings an existing panel forward', async () => {
  const fixture = setupSpaces({ ...space, slots: [{ tabs: ['files', 'approvals'], active_tab: 1 }] });
  const { mount, user } = fixture;
  await mount();
  const panel = within(await screen.findByRole('region', { name: 'Panel 1' }));
  await user.click(panel.getByRole('button', { name: 'Minimise Approvals' }));
  const edit = await editSpace(user);
  await user.click(edit.getByRole('button', { name: 'Add a panel' }));
  const picker = within(await screen.findByRole('dialog', { name: 'Choose a panel' }));
  const search = picker.getByRole('searchbox', { name: 'Search panels' });
  expect(search).toHaveFocus();
  await user.keyboard('files');
  const files = picker.getByRole('button', { name: 'Files' });
  expect(files).toHaveAccessibleDescription('Already in this Space. Bring the panel forward.');
  await user.keyboard('{ArrowDown}');
  expect(files).toHaveFocus();
  await user.keyboard('{Enter}');
  expect(screen.queryByRole('dialog', { name: 'Choose a panel' })).toBeNull();
  const filesTab = within(panel.getByRole('group', { name: 'Tabs in panel 1' })).getByRole('button', { name: 'Files' });
  expect(filesTab).toHaveAttribute('aria-pressed', 'true');
  expect(filesTab).toHaveFocus();
  await waitFor(() => expect(fixture.doc.spaces[1]?.slots).toEqual([{ tabs: ['files', 'approvals'], active_tab: 0 }]));
});
