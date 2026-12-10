// SPDX-License-Identifier: Apache-2.0
import { afterEach, expect, it, vi } from 'vitest';
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { renderApp } from '../../test/helpers';
import { addPanel, clampSplit, LAYOUTS, layoutSpace, selectSpace, type Space, type SpacesDocument } from './model';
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

function setupSpaces(initial: Space = space, token = 'owner-demo') {
  let revision = 0;
  let doc: SpacesDocument = { version: 1, classic_desktop: false, active_space_id: 'work', spaces: [overview, initial] };
  const requests: string[] = [];
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    const path = new URL(url).pathname;
    if (path === '/v1/sites') return Response.json([]);
    if (path === '/v1/studio/templates') return Response.json({ templates: [] });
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
    const app = renderApp({ token, route: '/settings/desktop', mock: false });
    const toggle = await screen.findByRole('checkbox', { name: 'Spaces desktop' });
    if (!(toggle as HTMLInputElement).checked) await user.click(toggle);
    await user.click(await screen.findByRole('button', { name: 'Close Settings' }));
    return app;
  }
  return { requests, user, mount, get doc() { return doc; } };
}

it.each([
  { token: 'owner-demo', tools: ['terminal', 'studio'] },
  { token: 'adult-demo', tools: ['studio'] },
  { token: 'teen-demo', tools: [] },
])('installs the Forge preset for $token with permitted development tabs', async ({ token, tools }) => {
  const fixture = setupSpaces(space, token);
  const { mount, user } = fixture;
  const app = await mount();
  await user.click(screen.getByRole('button', { name: 'Spaces' }));
  await user.click(screen.getByRole('button', { name: 'New space from kit' }));
  const kits = within(screen.getByRole('dialog', { name: 'New space from kit' }));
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
    expect(screen.queryByRole('button', { name: 'Terminal', exact: true })).not.toBeInTheDocument();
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
  await user.selectOptions(settings.getByRole('combobox', { name: 'Layout' }), 'two');
  await user.type(settings.getByRole('textbox', { name: 'Layout display ID' }), 'HDMI-A-1');
  await user.tab();
  await user.keyboard('{Escape}');
  await user.click(desk.getAllByRole('button', { name: '+ Panel' })[0]!);
  await user.click(within(screen.getByRole('dialog', { name: 'Choose a panel' })).getByRole('button', { name: 'Approvals' }));
  await waitFor(() => expect(fixture.doc.spaces[1]).toMatchObject({ name: 'Workshop', layout: 'two', slots: [{ tabs: ['approvals'] }] }));
  expect(requests[0]).toBe('"0"');
  first.unmount();
  const second = await mount();
  expect(await screen.findByRole('heading', { name: 'Workshop' })).toBeVisible();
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
  const display = screen.getByRole('textbox', { name: 'Layout display ID' });
  await user.clear(display);
  await user.type(display, 'HDMI-A-2');
  await user.tab();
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
    await user.click(screen.getByRole('button', { name: 'New space from kit' }));
    return within(screen.getByRole('dialog', { name: 'New space from kit' }));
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
  expect(kits.getAllByRole('button', { name: /operations|greenhouse|warehouse|property management|family|wellness|health|nats fabric|desk work|forge|full desktop|blank/i })).toHaveLength(12);
  await user.upload(kits.getByLabelText('Import kit file'), file('{'));
  expect(await kits.findByRole('alert')).toHaveTextContent('not valid JSON');
  await user.upload(kits.getByLabelText('Import kit file'), file(encodeSpaceKit({ ...fixture.doc.spaces[1]!, name: 'Shared workshop' })));
  expect(await screen.findByRole('heading', { name: 'Shared workshop' })).toBeVisible();
  await waitFor(() => expect(fixture.doc.spaces[2]?.saved_layouts?.map(layout => layout.name)).toEqual(['Monitor', 'Incident']));
  expect(fixture.doc.spaces[2]?.id).not.toBe(fixture.doc.spaces[1]?.id);

  const presets = await openKits();
  await user.click(presets.getByRole('button', { name: /Greenhouse/ }));
  await waitFor(() => expect(fixture.doc.spaces[3]).toMatchObject({ name: 'Greenhouse', layout: 'grid' }));
  // Cameras is a built-in screen now (Frigate availability), so its panel hosts it; Projects has no screen yet.
  expect(within(screen.getByRole('region', { name: 'Panel 1' })).getByRole('button', { name: 'Pop out Cameras' })).toBeVisible();
  expect(within(screen.getByRole('region', { name: 'Panel 4' })).getByText('Panel is not connected yet.')).toBeVisible();
});
