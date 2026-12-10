// SPDX-License-Identifier: Apache-2.0
import { afterEach, expect, it, vi } from 'vitest';
import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import type { BrowserSession } from '../../api/client';
import { makeApps } from '../../api/fixtures';
import { MockApi } from '../../api/mock';
import { renderApp } from '../../test/helpers';
import { reportedDisplays, sameModelDisplays } from '../../test/spacesHub';
import { addPanel, clampSplit, LAYOUTS, layoutSpace, panelScreen, selectSpace, type Space, type SpacesDocument } from './model';
import { encodeSpaceKit } from './kitFile';
import { fromKit, SPACE_KITS } from './kits';

const space: Space = { id: 'work', name: 'Work', place_id: null, kind: 'panels', layout: 'one', split: 0.5, wallpaper: 'default', slots: [] };
const overview = { ...space, id: 'overview', name: 'Overview' };

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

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

it('opens registered C2 panels and resolves earlier TAK tabs to Map and TAK', () => {
  const kit = SPACE_KITS.find((item) => item.name === 'C2 operations')!;
  const field = fromKit(kit);
  expect(field.slots.map((slot) => slot.tabs.map((tab) => panelScreen(tab)?.path))).toEqual([
    ['/map'], ['/tak', '/machines'], ['/cameras', '/approvals', '/agents'],
  ]);
  expect(panelScreen('cloudtak')?.path).toBe('/map');
  expect(panelScreen('tak-server')?.path).toBe('/tak');
});

function setupSpaces(initial: Space = space, {
  sites = [], display_pins = {}, displays = reportedDisplays, other, extra = [], capacity, token, openBrowser,
}: { sites?: { id: string; name: string }[]; display_pins?: SpacesDocument['display_pins']; displays?: typeof reportedDisplays; other?: (path: string) => Response | undefined; extra?: Space[]; capacity?: number; token?: string; openBrowser?: (appId: string) => Promise<BrowserSession> } = {}) {
  let revision = 0;
  let doc: SpacesDocument = { version: 1, classic_desktop: false, active_space_id: 'work', display_pins, spaces: [overview, initial, ...extra], max_spaces: capacity };
  const requests: string[] = [];
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    const path = new URL(url).pathname;
    if (path === '/v1/studio/templates') return Response.json({ templates: [] });
    if (path === '/v1/sites') return Response.json(sites.map(site => ({ ...site, anchors: [], floors: [], areas: [] })));
    if (path === '/v1/system/display') return Response.json(displays);
    if (path !== '/v1/me/spaces') return other?.(path) ?? (path === '/v1/builtin-apps' ? Response.json([{ id: 'notes', name: 'Notes', state: 'records', route: '/apps/notes' }]) : path === '/v1/builtin-apps/notes/records' ? Response.json([]) : Response.json({ error: 'not_found' }, { status: 404 }));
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
    const app = renderApp({ token: token ?? 'owner-demo', route: '/settings/desktop', mock: false });
    if (openBrowser) Object.assign(app.getApi(), { openBrowser: openBrowser });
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
    const desk = within(await screen.findByRole('region', { name: 'Spaces desktop' }));
    await user.click(desk.getByRole('button', { name: 'Spaces' }));
    await user.click(within(screen.getByRole('dialog', { name: 'Spaces' })).getByRole('button', { name: /^Overview/ }));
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

it('installs Spirit with the existing Clock and private Notes screens', async () => {
  const localNote = {
    id: '00000000-0000-4000-8000-000000000001', kind: 'note', title: 'Private reflection',
    body: 'A note saved on this hub.', tags: [], author: 'owner', shared_roles: [], shared_agents: [],
  };
  const fixture = setupSpaces(space, { other: path => {
    if (path === '/v1/builtin-apps') return Response.json([
      { id: 'clock', name: 'Clock', state: 'records', route: '/apps/clock' },
      { id: 'notes', name: 'Notes', state: 'records', route: '/apps/notes' },
    ]);
    if (path === '/v1/builtin-apps/clock/records') return Response.json([]);
    if (path === '/v1/builtin-apps/notes/records') return Response.json([localNote]);
  } });
  await fixture.mount();
  await fixture.user.click(await screen.findByRole('button', { name: 'Spaces' }));
  await fixture.user.click(within(screen.getByRole('dialog', {name: 'Spaces'})).getByRole('button', { name: 'New space' }));
  await fixture.user.click(within(screen.getByRole('dialog', { name: 'New space' })).getByRole('button', { name: /Spirit/ }));

  const clock = within(await screen.findByRole('region', { name: 'Panel 1' }));
  expect(await clock.findByRole('heading', { name: 'Clock' })).toBeVisible();
  await fixture.user.selectOptions(clock.getByLabelText('Type'), 'timer');
  expect(clock.getByLabelText('Minutes')).toBeVisible();
  const notes = within(screen.getByRole('region', { name: 'Panel 2' }));
  expect(await notes.findByRole('link', { name: 'Private reflection' })).toBeVisible();

  await waitFor(() => expect(fixture.doc.spaces[2]).toMatchObject({
    name: 'Spirit', layout: 'two', slots: [{ tabs: ['clock'] }, { tabs: ['notes'] }],
  }));
  expect(fixture.doc.spaces.slice(0, 2)).toEqual([overview, space]);
  expect(JSON.stringify(fixture.doc)).not.toContain(localNote.title);
});

it('finds a Space past the first ten and preserves shortcuts while grouping duplicate names', async () => {
  const extra = Array.from({ length: 9 }, (_, i) => ({ ...space, id: `other-${i}`, name: `Room ${i}`, group: 'Rooms' }));
  extra.push({ ...space, id: 'evening-work', name: 'Work', group: 'Evening' });
  const fixture = setupSpaces({ ...space, group: 'Daytime' }, { extra, capacity: 14 });
  await fixture.mount();
  const user = fixture.user;
  const desk = within(await screen.findByRole('region', { name: 'Spaces desktop' }));
  await user.click(desk.getByRole('button', { name: 'Spaces' }));
  const chooser = within(await screen.findByRole('dialog', { name: 'Spaces' }));
  expect(chooser.getByRole('region', { name: 'Ungrouped' })).toBeVisible();
  expect(chooser.getByRole('button', { name: 'New space' })).toBeEnabled();
  const search = chooser.getByRole('searchbox', { name: 'Find a Space' });
  await user.type(search, 'work');
  expect(chooser.getAllByRole('button', { name: 'Work' })).toHaveLength(2);
  const daytime = within(chooser.getByRole('region', { name: 'Daytime' }));
  expect(daytime.getByRole('button', { name: 'Work' })).toHaveTextContent('⌥1');
  const evening = within(chooser.getByRole('region', { name: 'Evening' }));
  const beyondTen = evening.getByRole('button', { name: 'Work' });
  expect(beyondTen.querySelector('kbd')).toBeNull();
  await user.click(beyondTen);
  await waitFor(() => expect(fixture.doc.active_space_id).toBe('evening-work'));

  await user.click(desk.getByRole('button', { name: 'Customize' }));
  const group = within(screen.getByRole('dialog', { name: 'Customize space' })).getByRole('textbox', { name: 'Group' });
  await user.clear(group);
  await user.type(group, 'Personal');
  await user.tab();
  await user.keyboard('{Escape}');
  await waitFor(() => expect(fixture.doc.spaces.at(-1)?.group).toBe('Personal'));

  fireEvent.keyDown(document.body, { code: 'Digit9', altKey: true });
  await waitFor(() => expect(fixture.doc.active_space_id).toBe('other-7'));
});

it.each([
  ['installed', 'owner-demo', true, true],
  ['absent', 'owner-demo', false, false],
  ['prohibited', 'teen-demo', true, false],
] as const)('installs the Desk work preset when the browser is %s and keeps the original Work Space', async (_case, token, installed, hasBrowser) => {
  const browser = {
    ...makeApps()[0]!, id: 'firefox', name: 'Firefox', browser: true,
    web_port: 8080, installed, status: installed ? 'installed' : 'not_installed',
  };
  vi.spyOn(MockApi.prototype, 'apps').mockResolvedValue([browser]);
  const openBrowser = vi.fn<(id: string) => Promise<BrowserSession>>().mockResolvedValue({
    app_id: 'firefox', person_key: '0000000000000000', state: 'starting',
    url: 'https://browser.invalid/', profile: 'fixture', password: null,
  });
  const original: Space = { ...space, slots: [{ tabs: ['work', 'approvals'], active_tab: 1 }] };
  const fixture = setupSpaces(original, { token, openBrowser });
  const { mount, user } = fixture;
  const app = await mount();
  await user.click(screen.getByRole('button', { name: 'Spaces' }));
  await user.click(within(screen.getByRole('dialog', {name: 'Spaces'})).getByRole('button', { name: 'New space' }));
  await user.click(within(screen.getByRole('dialog', { name: 'New space' })).getByRole('button', { name: /^Desk work/ }));
  const files = within(await screen.findByRole('region', { name: 'Panel 2' }));
  const rightTabs = within(files.getByRole('group', { name: 'Tabs in panel 2' }));
  expect(rightTabs.getByRole('button', { name: 'Files', pressed: true })).toBeVisible();
  const left = within(screen.getByRole('region', { name: 'Panel 1' }));
  expect(left.getByRole('button', { name: 'Notes', pressed: true })).toBeVisible();
  expect(await left.findByRole('heading', { name: 'Notes' })).toBeVisible();
  const tabs = hasBrowser ? ['files', 'browser-firefox'] : ['files'];
  await waitFor(() => expect(fixture.doc.spaces[2]).toMatchObject({
    name: 'Desk work', layout: 'two', slots: [{ tabs: ['notes', 'work'] }, { tabs }],
  }));
  expect(fixture.doc.spaces[1]).toEqual(original);
  if (!hasBrowser) {
    expect(rightTabs.queryByRole('button', { name: 'Firefox' })).not.toBeInTheDocument();
    expect(openBrowser).not.toHaveBeenCalled();
    return;
  }

  await user.click(within(left.getByRole('group', { name: 'Tabs in panel 1' })).getByRole('button', { name: 'Work' }));
  expect(await left.findByRole('heading', { name: 'Work' })).toBeVisible();
  await user.click(rightTabs.getByRole('button', { name: 'Firefox' }));
  expect(openBrowser).not.toHaveBeenCalled();
  await user.click(files.getByRole('button', { name: 'Open Firefox' }));
  expect(await files.findByTitle('Firefox, your profile')).toHaveAttribute('src', 'https://browser.invalid/');
  expect(openBrowser).toHaveBeenCalledExactlyOnceWith('firefox');
  await waitFor(() => expect(fixture.doc.spaces[2]?.slots[1]?.active_tab).toBe(1));
  app.unmount();
  await mount();
  expect(await screen.findByRole('button', { name: 'Open Firefox' })).toBeVisible();
  expect(openBrowser).toHaveBeenCalledTimes(1);
});

it.each([
  { token: 'owner-demo', tools: ['terminal', 'studio'] },
  { token: 'adult-demo', tools: ['studio'] },
  { token: 'teen-demo', tools: [] },
])('installs the Forge preset for $token with permitted development tabs', async ({ token, tools }) => {
  const fixture = setupSpaces(space, { token });
  const { mount, user } = fixture;
  const app = await mount();
  await user.click(screen.getByRole('button', { name: 'Spaces' }));
  await user.click(within(screen.getByRole('dialog', { name: 'Spaces' })).getByRole('button', { name: 'New space' }));
  const kits = within(screen.getByRole('dialog', { name: 'New space' }));
  const forge = kits.getByRole('button', { name: /^Forge/ });
  expect(forge).toHaveTextContent('CI runs require a connected read-only source.');
  await user.click(forge);
  expect(await screen.findByRole('heading', { name: 'Forge' })).toBeVisible();
  expect(await within(screen.getByRole('region', { name: 'Panel 1' })).findByRole('heading', { name: 'Work' })).toBeVisible();
  expect(screen.queryByRole('group', { name: /CI runs/ })).not.toBeInTheDocument();
  await waitFor(() => expect(fixture.doc.spaces[2]).toMatchObject({
    layout: tools.length ? 'two' : 'one',
    slots: [{ tabs: ['work'], active_tab: 0 }, ...(tools.length ? [{ tabs: tools, active_tab: 0 }] : [])],
  }));
  if (!tools.includes('terminal')) {
    expect(screen.queryByRole('button', { name: 'Terminal' })).not.toBeInTheDocument();
    return;
  }

  const panel = within(screen.getByRole('region', { name: 'Panel 2' }));
  const link = await panel.findByRole<HTMLAnchorElement>('link', { name: 'Open the terminal' });
  expect(new URL(link.href).port).toBe('7443');
  await user.click(within(panel.getByRole('group', { name: 'Tabs in panel 2' })).getByRole('button', { name: 'Studio' }));
  await waitFor(() => expect(fixture.doc.spaces[2]?.slots[1]?.active_tab).toBe(1));
  app.unmount();
  await mount();
  const restored = within(await screen.findByRole('region', { name: 'Panel 2' }));
  expect(restored.getByRole('button', { name: 'Studio', pressed: true })).toBeVisible();
  expect(await restored.findByRole('heading', { name: 'Studio' })).toBeVisible();
});

it('saves a Space and its named layouts on the hub and restores panels and floating windows', async () => {
  const fixture = setupSpaces();
  const { mount, requests, user } = fixture;
  const first = await mount();
  const desk = within(await screen.findByRole('region', { name: 'Spaces desktop' }));
  await user.click(desk.getByRole('button', { name: 'Customize' }));
  const settings = within(screen.getByRole('dialog', { name: 'Customize space' }));
  await user.clear(settings.getByRole('textbox', { name: 'Name' }));
  await user.type(settings.getByRole('textbox', { name: 'Name' }), 'Workshop');
  await user.tab();
  await settings.findByRole('option', { name: 'Wall TV (HDMI-A-1)' });
  await user.selectOptions(settings.getByRole('combobox', { name: 'Layout display' }), 'HDMI-A-1');
  expect(settings.getByRole('radio', { name: 'Use desktop wallpaper' })).toBeChecked();
  settings.getByRole('radio', { name: 'Dawn' }).focus();
  await user.keyboard(' ');
  expect(settings.getByRole('radio', { name: 'Dawn' })).toBeChecked();
  await user.keyboard('{Escape}');
  await user.click(desk.getByRole('button', { name: 'Layout · One' }));
  const layout = within(screen.getByRole('dialog', { name: 'Space layout' }));
  expect(layout.getByRole('button', { name: 'One' })).toHaveAttribute('aria-pressed', 'true');
  layout.getByRole('button', { name: 'Two' }).focus();
  await user.keyboard('{Enter}');
  expect(desk.getByRole('button', { name: 'Layout · Two' })).toBeVisible();
  await user.click(desk.getAllByRole('button', { name: '+ Panel' })[0]!);
  await user.click(within(screen.getByRole('dialog', { name: 'Choose a panel' })).getByRole('button', { name: 'Approvals' }));
  await waitFor(() => expect(fixture.doc.spaces[1]).toMatchObject({ name: 'Workshop', layout: 'two', wallpaper: 'dawn', slots: [{ tabs: ['approvals'] }] }));
  expect(requests[0]).toBe('"0"');
  first.unmount();
  const second = await mount();
  expect(await screen.findByRole('heading', { name: 'Workshop' })).toBeVisible();
  expect(screen.getByRole('region', { name: 'Spaces desktop' })).toHaveAttribute('data-wallpaper', 'dawn');
  expect(screen.getByRole('button', { name: 'Layout · Two' })).toBeVisible();
  await user.click(screen.getByRole('button', { name: 'Pop out Approvals' }));
  const win = within(await screen.findByRole('region', { name: 'Approvals' }));
  await user.click(win.getByRole('button', { name: 'Make panel' }));
  expect(await screen.findByRole('region', { name: 'Panel 1' })).toBeVisible();

  const saveLayout = async (name: string) => {
    await user.click(screen.getByRole('button', { name: 'Save current as layout' }));
    const dialog = within(screen.getByRole('dialog', { name: 'Save current as layout' }));
    await user.type(dialog.getByRole('textbox', { name: 'Layout name' }), name);
    await user.click(dialog.getByRole('button', { name: 'Save layout' }));
  };
  await saveLayout('Monitor');
  await user.click(screen.getByRole('button', { name: 'Customize' }));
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
  const picker = screen.getByRole('combobox', { name: 'Saved layout' });
  await user.selectOptions(picker, layouts[0]!.id);
  expect(await screen.findByRole('region', { name: 'Panel 1' })).toBeVisible();
  expect(document.querySelector('[data-window-id=approvals]')).toBeNull();
  await user.click(screen.getByRole('button', { name: 'Close Approvals in panel 1' }));
  await user.click(screen.getByRole('button', { name: 'Reset to saved' }));
  expect(screen.getByRole('region', { name: 'Panel 1' })).toBeVisible();
  await user.keyboard('{Control>}{Alt>}2{/Alt}{/Control}');
  await waitFor(() => expect(fixture.doc.spaces[1]).toMatchObject({ active_layout_id: layouts[1]!.id, display_id: 'HDMI-A-2' }));
  expect(screen.queryByRole('region', { name: 'Panel 1' })).toBeNull();
  expect(document.querySelector('[data-window-id=approvals]')).toHaveAttribute('hidden');
  second.unmount();
  await mount();
  await waitFor(() => expect(screen.getByRole('combobox', { name: 'Saved layout' })).toHaveValue(layouts[1]!.id));
  expect(document.querySelector('[data-window-id=approvals]')).toHaveAttribute('hidden');
});

it('labels the unavailable saved hint and preserves the actual kiosk pin when changing it', async () => {
  const pins = { 'HDMI-A-1': 'work', 'HDMI-A-2': 'work' };
  const fixture = setupSpaces({ ...space, display_id: 'old-display' }, { display_pins: pins, displays: sameModelDisplays });
  const { mount, user } = fixture;
  await mount();
  const desk = within(await screen.findByRole('region', { name: 'Spaces desktop' }));
  expect(await desk.findByText('Layout display · old-display (unavailable)')).toBeVisible();
  expect(desk.getByRole('link', { name: 'Wall TV (HDMI-A-1)' })).toHaveAttribute('href', '/display/HDMI-A-1?kiosk=1');
  expect(desk.getByRole('link', { name: 'Wall TV (HDMI-A-2)' })).toHaveAttribute('href', '/display/HDMI-A-2?kiosk=1');
  await user.click(desk.getByRole('button', { name: 'Spaces' }));
  const chooser = within(screen.getByRole('dialog', { name: 'Spaces' }));
  expect(chooser.getByRole('link', { name: 'Manage display pins' })).toHaveAttribute('href', '/settings/desktop');
  await user.keyboard('{Escape}');
  await user.click(desk.getByRole('button', { name: 'Customize' }));
  const dialog = within(screen.getByRole('dialog', { name: 'Customize space' }));
  const select = dialog.getByRole('combobox', { name: 'Layout display' });
  expect(select).toHaveValue('old-display');
  expect(dialog.getByRole('option', { name: 'old-display (unavailable)' })).toBeDisabled();
  expect(dialog.queryByRole('option', { name: /Disabled panel/ })).toBeNull();
  await user.selectOptions(select, 'HDMI-A-2');
  await user.keyboard('{Escape}');
  expect(desk.getByText('Layout display · Wall TV (HDMI-A-2)')).toBeVisible();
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
    await user.click(screen.getByRole('button', { name: 'Spaces' }));
    await user.click(within(screen.getByRole('dialog', { name: 'Spaces' })).getByRole('button', { name: 'New space' }));
    return within(screen.getByRole('dialog', { name: 'New space' }));
  };
  const download = vi.fn(() => 'blob:kit');
  const revoke = vi.fn();
  vi.stubGlobal('URL', class extends URL {
    static createObjectURL = download;
    static revokeObjectURL = revoke;
  });
  const clicked = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {});
  await user.click(screen.getByRole('button', { name: 'Customize' }));
  await user.click(screen.getByRole('button', { name: 'Save as kit' }));
  expect(download).toHaveBeenCalledWith(expect.objectContaining({ type: 'application/json' }));
  expect(clicked.mock.contexts[0]).toHaveProperty('download', 'workshop.onemind-space.json');
  clicked.mockRestore();
  // the download link revokes its blob URL after 1 s; wait for that while the stub is still in place,
  // or the timer fires after unstubAllGlobals and jsdom has no URL.revokeObjectURL
  await vi.waitFor(() => expect(revoke).toHaveBeenCalledWith('blob:kit'), { timeout: 5000 });
  await user.keyboard('{Escape}');

  const kits = await openKits();
  expect(kits.getAllByRole('button', { name: /health|nats fabric|full desktop|blank/i })).toHaveLength(4);
  expect(kits.queryByRole('button', { name: /Property management/ })).toBeNull();
  await user.upload(kits.getByLabelText('Import kit file'), file('{'));
  expect(await kits.findByRole('alert')).toHaveTextContent('not valid JSON');
  await user.upload(kits.getByLabelText('Import kit file'), file(encodeSpaceKit({
    ...fixture.doc.spaces[1]!, slots: [{ tabs: ['missing-project-panel'], active_tab: 0 }],
  })));
  expect(await kits.findByText('This kit requires an unavailable panel: missing-project-panel.')).toBeVisible();
  expect(fixture.doc.spaces).toHaveLength(2);
  await user.upload(kits.getByLabelText('Import kit file'), file(encodeSpaceKit({
    ...fixture.doc.spaces[1]!, name: 'Shared workshop', slots: [{ tabs: ['app'], active_tab: 0 }],
  })));
  expect(await screen.findByRole('heading', { name: 'Shared workshop' })).toBeVisible();
  await waitFor(() => expect(fixture.doc.spaces[2]?.saved_layouts?.map(layout => layout.name)).toEqual(['Monitor', 'Incident']));
  expect(fixture.doc.spaces[2]?.id).not.toBe(fixture.doc.spaces[1]?.id);
  expect(fixture.doc.spaces[2]?.slots).toEqual([{ tabs: ['app'], active_tab: 0 }]);
  const legacy = within(screen.getByRole('region', { name: 'Panel 1' }));
  expect(legacy.getByText(/This tab is unavailable.*Add tab/)).toBeVisible();
  expect(legacy.queryByRole('button', { name: /Pop out/ })).toBeNull();
  await user.click(legacy.getByRole('button', { name: 'Add tab to panel 1' }));
  const picker = within(screen.getByRole('dialog', { name: 'Choose a panel' }));
  expect(picker.queryByRole('button', { name: 'Browser' })).toBeNull();
  await user.click(picker.getByRole('button', { name: 'Cameras' }));
  await waitFor(() => expect(fixture.doc.spaces[2]?.slots[0]).toEqual({ tabs: ['app', 'cameras'], active_tab: 1 }));
  expect(legacy.getByRole('button', { name: 'Pop out Cameras' })).toBeVisible();

  const presets = await openKits();
  await user.click(presets.getByRole('button', { name: /^Health/ }));
  await waitFor(() => expect(fixture.doc.spaces[3]).toMatchObject({ name: 'Health', layout: 'main-two' }));
  expect(within(screen.getByRole('region', { name: 'Panel 1' })).getByRole('button', { name: 'Pop out Health' })).toBeVisible();
  const greenhouse = await openKits();
  await user.click(greenhouse.getByRole('button', { name: /Greenhouse/ }));
  await waitFor(() => expect(fixture.doc.spaces[4]).toMatchObject({ name: 'Greenhouse', layout: 'grid' }));
  // Saved kit tabs open their registered screens.
  expect(within(screen.getByRole('region', { name: 'Panel 1' })).getByRole('button', { name: 'Pop out Cameras' })).toBeVisible();
  expect(await within(screen.getByRole('region', { name: 'Panel 4' })).findByRole('heading', { name: 'Projects' })).toBeVisible();
});

it('opens the same New space dialog on Overview and in the chooser, and saves only a selected type', async () => {
  const fixture = setupSpaces();
  fixture.doc.active_space_id = 'overview';
  const { mount, requests, user } = fixture;
  await mount();
  const desk = within(await screen.findByRole('region', { name: 'Spaces desktop' }));
  const overviewNew = desk.getByRole('button', { name: 'New space' });
  await user.click(overviewNew);
  expect(screen.getByRole('dialog', { name: 'New space' })).toBeVisible();
  await user.keyboard('{Escape}');
  expect(overviewNew).toHaveFocus();
  expect(desk.getByText('Saved on hub')).toBeVisible();
  expect(requests).toEqual([]);

  await user.click(overviewNew);
  within(screen.getByRole('dialog', { name: 'New space' })).getByRole('button', { name: /^Blank/ }).focus();
  await user.keyboard('{Enter}');
  await waitFor(() => expect(fixture.doc.spaces[2]).toMatchObject({ name: 'Blank', kind: 'panels', slots: [] }));
  expect(fixture.doc.active_space_id).toBe(fixture.doc.spaces[2]?.id);

  await user.click(desk.getByRole('button', { name: 'Spaces' }));
  await user.click(within(screen.getByRole('dialog', { name: 'Spaces' })).getByRole('button', { name: 'New space' }));
  await user.click(within(screen.getByRole('dialog', { name: 'New space' })).getByRole('button', { name: /^Full desktop/ }));
  await waitFor(() => expect(fixture.doc.spaces[3]).toMatchObject({ name: 'Full desktop', kind: 'desktop', slots: [] }));
  expect(fixture.doc.active_space_id).toBe(fixture.doc.spaces[3]?.id);
});

it('opens Home panels beside an existing full desktop and keeps its named layout', async () => {
  const oldHome: Space = { ...space, name: 'Home', kind: 'desktop', saved_layouts: [{
    ...space, id: 'evening', name: 'Evening', kind: 'desktop', display_id: null, windows: [],
  }] };
  const fixture = setupSpaces(oldHome);
  const { mount, user } = fixture;
  await mount();
  const desktop = within(await screen.findByRole('region', { name: 'Spaces desktop' }));
  await user.click(desktop.getByRole('button', { name: 'Spaces' }));
  await user.click(within(screen.getByRole('dialog', {name: 'Spaces'})).getByRole('button', { name: 'New space' }));
  const kits = within(screen.getByRole('dialog', { name: 'New space' }));
  expect(kits.getByRole('button', { name: /^Full desktop/ })).toBeVisible();
  await user.click(kits.getByRole('button', { name: /^Home panels/ }));

  const devices = within(await desktop.findByRole('region', { name: 'Panel 1' }));
  expect(await devices.findByRole('heading', { name: 'Devices' })).toBeVisible();
  const approvals = within(desktop.getByRole('region', { name: 'Panel 2' }));
  expect(await approvals.findByRole('heading', { name: 'Approvals' })).toBeVisible();
  const brief = within(desktop.getByRole('region', { name: 'Panel 3' }));
  expect(await brief.findByRole('heading', { name: 'Briefing' })).toBeVisible();
  await user.click(brief.getByRole('button', { name: 'Legacy' }));
  expect(await brief.findByRole('heading', { name: 'Legacy' })).toBeVisible();

  await user.click(desktop.getByRole('button', { name: 'Spaces' }));
  await user.click(within(screen.getByRole('dialog', { name: 'Spaces' })).getByRole('button', { name: /^Home(?:\s*⌥\d+)?$/ }));
  expect(await desktop.findByRole('button', { name: 'Edit Home and dock' })).toBeVisible();
  expect(desktop.getByRole('option', { name: /^Evening\b/ })).toHaveValue('evening');
  await waitFor(() => {
    expect(fixture.doc.spaces).toHaveLength(3);
    expect(fixture.doc.active_space_id).toBe(oldHome.id);
  });
  expect(fixture.doc.spaces[1]).toEqual(oldHome);
});
