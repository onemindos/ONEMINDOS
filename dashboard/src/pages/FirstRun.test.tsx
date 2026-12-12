// SPDX-License-Identifier: Apache-2.0
import { render, screen, waitFor, act } from '@testing-library/react';
import type { ReactNode } from 'react';
import userEvent from '@testing-library/user-event';
import { expect, it, vi } from 'vitest';
import { OneMind } from '@onemind/sdk';
import { APPEARANCE_STORAGE_SLOT, CustomizeProvider, DEFAULT_APPEARANCE, LocalPreferencesStore } from '@onemind/ui';
import { personStorage } from '../data/prefs';
import { FIRST_RUN_KITS, FirstRun, firstSite, landingAfterSetup, placeOf, requestBoxZone, useWizardPending, withFirstSpace } from './FirstRun';
import { panelScreen } from '../shell/spaces/model';

const h = vi.hoisted(() => ({
  get: vi.fn(), save: vi.fn(), state: vi.fn(), issue: vi.fn(), confirm: vi.fn(), plan: vi.fn(), request: vi.fn(), destinations: vi.fn(), done: vi.fn(), navigate: vi.fn(),
  setupStatus: vi.fn(), instanceName: vi.fn(), toast: vi.fn(),
  props: {} as Record<string, unknown>,
}));
vi.mock('../session', () => {
  const api = { onboardingSettings: h.get, saveOnboardingSettings: h.save, backupDestinations: h.destinations, onboardingState: h.state,
    issueKit: h.issue, confirmKit: h.confirm, appPlan: h.plan };
  const anon = { setupStatus: h.setupStatus, instanceName: h.instanceName };
  return { useSignedIn: () => ({ api, anon, token: 'owner-token', mock: false }) };
});
// The real gateway client: the place is saved through it (POST /v1/sites below); the recovery screen that also uses it is mocked.
vi.mock('./SignInKeys', () => ({ RecoverRemoteApprovals: () => <div>Remote approval recovery</div> }));
vi.mock('../data/hub', () => ({ useHub: () => ({ apps: { data: [] }, request: h.request }) }));
vi.mock('react-router', () => ({ useNavigate: () => h.navigate }));
vi.mock('@onemind/ui', async (actual) => ({
  ...(await actual<typeof import('@onemind/ui')>()),
  useToast: () => ({ show: h.toast }), applyTheme: vi.fn(),
  Onboarding: (props: Record<string, unknown>) => {
    h.props = props;
    return <div>Existing wizard{props.backupRecoveryAction as ReactNode}</div>;
  },
}));
const noKit = { state: 'missing', confirmed_at: null, fingerprint: null, positions: [] };
h.state.mockResolvedValue({ complete: false, settings_saved: false, backups_enabled: true, destinations: 0, kit: noKit });
h.setupStatus.mockResolvedValue({ state: 'ready', screen: true });
h.instanceName.mockResolvedValue({ name: '' });
const values = { box_name: 'home-hub', time_zone: 'UTC', backup_choice: 'usb', backup_destination_id: 'dst_0123456789abcdef' };

it('opens recovery from the headless wizard when a backup kit is still required', async () => {
  h.setupStatus.mockResolvedValueOnce({ state: 'ready', screen: false });
  h.state.mockResolvedValueOnce({ complete: false, settings_saved: true, backups_enabled: true, destinations: 1, kit: noKit });
  h.get.mockResolvedValueOnce({ ...values, saved: true });
  h.destinations.mockResolvedValueOnce([{ id: values.backup_destination_id, kind: 'usb', label: 'Existing disk' }]);
  const user = userEvent.setup();
  render(<FirstRun onDone={h.done} />);
  await user.click(await screen.findByRole('button', { name: 'Set up a proven key for the backup kit' }));
  expect(screen.getByText('Remote approval recovery')).toBeInTheDocument();
  await user.click(screen.getByRole('button', { name: 'Back to setup' }));
  expect(screen.getByText('Existing wizard')).toBeInTheDocument();
});

it('loads durable settings and actual destinations, then awaits save and verified readback before allowing completion', async () => {
  let release!: (value: unknown) => void;
  h.get.mockResolvedValueOnce({ ...values, saved: true });
  h.destinations.mockResolvedValue([{ id: values.backup_destination_id, kind: 'usb', label: 'Existing disk' }]);
  h.save.mockImplementation(() => new Promise((r) => { release = r; }));
  render(<FirstRun onDone={h.done} />);
  expect(screen.getByRole('status')).toHaveTextContent(/Loading/);
  await screen.findByText('Existing wizard');
  expect(h.props.ownerConfigured).toBe(true);
  expect(h.props.initial).toMatchObject({ boxName: 'home-hub', timeZone: 'UTC', backup: { destinationId: values.backup_destination_id, kitSaved: false } });
  expect(h.props.backupDestinations).toEqual([{ id: values.backup_destination_id, kind: 'usb', label: 'Existing disk' }]);
  const save = h.props.onSaveSettings as (d: unknown) => Promise<void>;
  let saved = false;
  const pending = save({ boxName: 'home-hub', timeZone: 'UTC', backup: { destination: 'usb', destinationId: values.backup_destination_id, kitSaved: false } }).then(() => { saved = true; });
  expect(h.save).toHaveBeenCalledWith(values);
  expect(saved).toBe(false);
  expect(h.done).not.toHaveBeenCalled();
  h.get.mockResolvedValueOnce({ ...values, saved: true });
  await act(async () => { release({ ...values, saved: true }); await pending; });
  expect(saved).toBe(true);
  expect(h.done).not.toHaveBeenCalled();
});

it('keeps the chosen look in the desktop preference store when the optional features step is skipped', async () => {
  h.get.mockResolvedValue({ ...values, saved: true });
  h.destinations.mockResolvedValue([]);
  const storage = personStorage('setup-look-test', window.sessionStorage);
  const store = new LocalPreferencesStore({ storage });
  const original = { ...DEFAULT_APPEARANCE, density: 'compact' as const, wallpaperBlur: 12 };
  await store.save(original);
  try {
    render(<CustomizeProvider store={store} saveDelay={0} apply={false}>
      <FirstRun onDone={vi.fn()} />
    </CustomizeProvider>);
    await screen.findByText('Existing wizard');
    act(() => {
      (h.props.onThemeChange as (theme: string) => void)('dark');
      (h.props.onAccentChange as ((accent: string) => void) | undefined)?.('copper');
    });
    expect((await store.load()).prefs).toEqual(original);
    act(() => (h.props.onLeave as () => void)());
    await waitFor(async () => expect((await store.load()).prefs).toEqual({
      ...original, theme: 'dark', accentSource: 'preset', accentPreset: 'copper',
    }));
  } finally {
    h.navigate.mockClear();
    storage?.removeItem(APPEARANCE_STORAGE_SLOT);
  }
});

it('shows load failure and retries without presenting an empty destination list as real data', async () => {
  h.get.mockReset().mockRejectedValueOnce(new Error('Offline')).mockResolvedValueOnce({ box_name: null, time_zone: null, backup_choice: 'later', backup_destination_id: null, saved: false });
  h.destinations.mockResolvedValue([]);
  render(<FirstRun onDone={() => {}} />);
  expect(await screen.findByRole('alert')).toHaveTextContent('Offline');
  await userEvent.setup().click(screen.getByRole('button', { name: 'Try again' }));
  await waitFor(() => expect(screen.getByText('Existing wizard')).toBeInTheDocument());
});

it.each([
  [{ name: 'Workshop Box' }, 'workshop-box'],
  [new Error('Offline'), ''],
])('uses the installer box name when available (%j)', async (answer, boxName) => {
  h.get.mockResolvedValueOnce({ box_name: null, time_zone: null, backup_choice: 'later', backup_destination_id: null, saved: false });
  h.destinations.mockResolvedValue([]);
  if (answer instanceof Error) h.instanceName.mockRejectedValueOnce(answer);
  else h.instanceName.mockResolvedValueOnce(answer);
  render(<FirstRun onDone={h.done} />);
  await screen.findByText('Existing wizard');
  expect(h.props.initial).toMatchObject({ boxName });
});

it('offers the recovery kit only when a destination exists, and the key goes through issue once, unstored', async () => {
  h.get.mockResolvedValue({ ...values, saved: true });
  h.destinations.mockResolvedValue([{ id: values.backup_destination_id, kind: 'usb', label: 'Existing disk' }]);
  h.state.mockResolvedValueOnce({ complete: false, settings_saved: true, backups_enabled: true, destinations: 1, kit: noKit });
  h.issue.mockResolvedValue({ kit: { ...noKit, state: 'issued', positions: [2, 5] }, one_time: { groups: ['AAAA'], check: 'ZZZZ', text: 'KIT TEXT' } });
  h.confirm.mockResolvedValue(undefined);
  render(<FirstRun onDone={h.done} />);
  await screen.findByText('Existing wizard');
  const kit = h.props.kit as { state: string; issue: () => Promise<unknown>; confirm: (a: Record<string, string>) => Promise<void> };
  expect(kit.state).toBe('missing');
  expect(await kit.issue()).toEqual({ groups: ['AAAA'], check: 'ZZZZ', text: 'KIT TEXT', positions: [2, 5] });
  await kit.confirm({ '2': 'AAAA', '5': 'BBBB' });
  expect(h.confirm).toHaveBeenCalledWith({ '2': 'AAAA', '5': 'BBBB' });
  expect(JSON.stringify({ ...window.sessionStorage })).not.toContain('AAAA');
});

it('offers a kit with no backup destination and passes the disk key through, once', async () => {
  h.get.mockResolvedValue({ ...values, saved: true });
  h.destinations.mockResolvedValue([]);
  h.issue.mockResolvedValue({ kit: { ...noKit, state: 'issued', positions: [1, 3] },
    one_time: { groups: ['AAAA'], check: 'ZZZZ', text: 'KIT TEXT', disk_recovery_key: 'cbdefghi-jklnrtuv' } });
  render(<FirstRun onDone={h.done} />);
  await screen.findByText('Existing wizard');
  const kit = h.props.kit as { issue: () => Promise<unknown> };
  expect(kit).toBeDefined();
  expect(await kit.issue()).toMatchObject({ disk_recovery_key: 'cbdefghi-jklnrtuv', positions: [1, 3] });
  const marker = { fingerprint: 'cafe1234cafe1234', issued_at: '2026-11-20T08:00:00Z' };
  h.issue.mockResolvedValue({ kit: { ...noKit, state: 'issued', positions: [1, 3], disk_key_kit: marker },
    one_time: { groups: ['AAAA'], check: 'ZZZZ', text: 'KIT TEXT' } });
  expect(await kit.issue()).toMatchObject({ disk_key_kit: marker });
  expect(JSON.stringify({ ...window.sessionStorage, ...window.localStorage })).not.toContain('cbdefghi');
});

it('previews each starter plan and files the install bound to the previewed plan hash', async () => {
  h.get.mockResolvedValue({ ...values, saved: true });
  h.destinations.mockResolvedValue([]);
  h.request.mockReset().mockResolvedValue({ id: 'a1' });
  const plan = (sha: string) => ({ app_id: 'notes', type: 'app.install', plan: { summary: 'Install Notes' }, plan_sha256: sha, policy_verdict: 'needs_approval', reason: null });
  h.plan.mockReset().mockResolvedValueOnce(plan('sha-1')).mockResolvedValueOnce(plan('sha-1'));
  render(<FirstRun onDone={h.done} />);
  await screen.findByText('Existing wizard');
  expect(await (h.props.previewPlan as (id: string) => Promise<string>)('notes')).toBe('Install Notes');
  const finish = h.props.onFinish as (d: unknown, r: unknown[]) => Promise<void>;
  await act(async () => { await finish({}, [{ type: 'app.install', params: { app_id: 'notes' } }]); });
  expect(h.request).toHaveBeenCalledWith('app.install', 'notes', {}, 'sha-1');
  // Filing is done before the hand-off plays; leaving (after it) closes the wizard and opens the landing.
  expect(h.done).not.toHaveBeenCalled();
  h.navigate.mockClear();
  act(() => (h.props.onLeave as () => void)());
  expect(h.done).toHaveBeenCalled();
  expect(h.navigate).toHaveBeenCalledWith(landingAfterSetup(1));
});

it('refuses to file an install whose plan changed after the owner saw it', async () => {
  h.get.mockResolvedValue({ ...values, saved: true });
  h.destinations.mockResolvedValue([]);
  h.request.mockReset();
  const plan = (sha: string) => ({ app_id: 'notes', type: 'app.install', plan: { summary: 'Install Notes' }, plan_sha256: sha, policy_verdict: 'needs_approval', reason: null });
  h.plan.mockReset().mockResolvedValueOnce(plan('sha-1')).mockResolvedValueOnce(plan('sha-2'));
  render(<FirstRun onDone={h.done} />);
  await screen.findByText('Existing wizard');
  await (h.props.previewPlan as (id: string) => Promise<string>)('notes');
  await act(async () => { await (h.props.onFinish as (d: unknown, r: unknown[]) => Promise<void>)({}, [{ type: 'app.install', params: { app_id: 'notes' } }]); });
  expect(h.request).not.toHaveBeenCalled();
});

function Probe() {
  const [pending] = useWizardPending();
  return <p>{pending === undefined ? 'asking' : pending ? 'open' : 'closed'}</p>;
}
it.each([
  [{ complete: false }, 'open'],
  [{ complete: true }, 'closed'],
])('the wizard opens from the gateway state %j, with no browser flag', async (state, expected) => {
  window.sessionStorage.setItem('onemind.wizard', '1');
  h.state.mockReset().mockResolvedValue(state);
  render(<Probe />);
  await waitFor(() => expect(screen.getByText(expected)).toBeInTheDocument());
});

it('a refused or failed state read never traps anyone in the wizard', async () => {
  h.state.mockReset().mockRejectedValue(new Error('403'));
  render(<Probe />);
  await waitFor(() => expect(screen.getByText('closed')).toBeInTheDocument());
});

it('files each selected reviewed plan once and refuses an app with no preview', async () => {
  h.state.mockResolvedValue({ complete: false, settings_saved: true, backups_enabled: false, destinations: 0, kit: noKit });
  h.get.mockResolvedValue({ ...values, saved: true });
  h.destinations.mockResolvedValue([]);
  h.request.mockReset().mockResolvedValue({ id: 'a1' });
  h.plan.mockReset().mockImplementation(async (id: string) => ({
    app_id: id, type: 'app.install', plan: { summary: id }, plan_sha256: `sha-${id}`, policy_verdict: 'needs_approval',
  }));
  render(<FirstRun onDone={h.done} />);
  await screen.findByText('Existing wizard');
  const preview = h.props.previewPlan as (id: string) => Promise<string>;
  await preview('notes');
  await preview('photos');
  const finish = h.props.onFinish as (draft: unknown, requests: unknown[]) => Promise<void>;
  await act(async () => {
    await finish({}, ['notes', 'photos', 'unreviewed'].map((app_id) => ({ type: 'app.install', params: { app_id } })));
  });
  expect(h.request.mock.calls).toEqual([
    ['app.install', 'notes', {}, 'sha-notes'],
    ['app.install', 'photos', {}, 'sha-photos'],
  ]);
});

const place = { placeName: 'Rivera Home', address: '12 Orchard Lane', location: { lat: 40.7128, lon: -74.006, source: 'typed' as const } };

it('builds the first site from the place: its name, the owner\'s address text and three grid points', () => {
  expect(firstSite({ ...place, location: undefined })).toBeUndefined();
  const site = firstSite(place)!;
  expect(site).toMatchObject({ id: 'rivera-home', name: 'Rivera Home', address: '12 Orchard Lane', floors: [], areas: [] });
  expect(site.anchors).toHaveLength(3);
  expect(site.anchors[0]).toEqual({ x: 0, y: 0, lat: 40.7128, lon: -74.006 });
  expect(firstSite({ placeName: ' ', address: ' ', location: place.location })).not.toHaveProperty('address');
  expect(firstSite({ placeName: ' ', address: '', location: place.location })).toMatchObject({ id: 'home', name: 'Home' });
  expect(firstSite({ ...place, address: ' Lane\u0000 1\u202e ' })).toMatchObject({ address: 'Lane  1' });
  expect(placeOf('saved', { ...site, anchors: site.anchors.slice(1) })).toEqual({ status: 'saved', id: 'rivera-home', name: 'Rivera Home', address: '12 Orchard Lane' });
});

it('ends on the desktop Map when this build has it, otherwise on Approvals or Home', () => {
  expect(landingAfterSetup(2, [{ path: '/map' }, { path: '/approvals' }])).toBe('/map');
  expect(landingAfterSetup(0, [{ path: '/map' }])).toBe('/map');
  expect(landingAfterSetup(2, [{ path: '/approvals' }])).toBe('/approvals');
  expect(landingAfterSetup(0, [{ path: '/approvals' }])).toBe('/');
});

it('saves the place through POST /v1/sites with the owner token, and keeps an existing site as it is', async () => {
  h.get.mockResolvedValue({ ...values, saved: true });
  h.destinations.mockResolvedValue([]);
  const calls: Array<{ url: string; method: string; body: unknown; auth: string | null }> = [];
  const older = { ...firstSite({ ...place, address: 'Old Mill Road', location: { lat: 10.5, lon: 20.25, source: 'typed' } })!, id: 'rivera-home' };
  const replies = [Response.json(firstSite(place), { status: 201 }),
    Response.json({ key: 'box', source: 'owner', lat: 40.7128, lon: -74.006 }),
    Response.json({ error: 'conflict', message: 'Site ID already exists' }, { status: 409 }),
    Response.json([older]),
    Response.json({ error: 'conflict', reason: 'map_position_exists', message: 'The box already has a saved position.' }, { status: 409 }),
    Response.json({ error: 'permission_denied', message: 'Only an owner can write map records' }, { status: 403 })];
  vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const req = new Request(input, init);
    calls.push({ url: new URL(req.url).pathname, method: req.method, body: await req.clone().json().catch(() => undefined), auth: req.headers.get('authorization') });
    return replies.shift()!;
  }));
  try {
    render(<FirstRun onDone={h.done} />);
    await screen.findByText('Existing wizard');
    const saveLocation = h.props.onSaveLocation as (d: unknown) => Promise<unknown>;
    await expect(saveLocation(place)).resolves.toEqual({ status: 'saved', id: 'rivera-home', name: 'Rivera Home', address: '12 Orchard Lane', location: { lat: 40.7128, lon: -74.006 } });
    expect(calls[0]).toMatchObject({ url: '/v1/sites', method: 'POST', auth: 'Bearer owner-token', body: firstSite(place) });
    expect(calls[1]).toMatchObject({ url: '/v1/map/twin/places/box', method: 'PUT', auth: 'Bearer owner-token',
      body: { lat: 40.7128, lon: -74.006, create_only: true } });
    // 409: what is shown is the site already on the box, read back with GET /v1/sites.
    await expect(saveLocation(place)).resolves.toEqual({ status: 'exists', id: 'rivera-home', name: 'Rivera Home', address: 'Old Mill Road', location: { lat: 10.5, lon: 20.25 } });
    expect(calls[3]).toMatchObject({ url: '/v1/sites', method: 'GET' });
    expect(calls[4]).toMatchObject({ url: '/v1/map/twin/places/box', method: 'PUT',
      body: { lat: 10.5, lon: 20.25, create_only: true } });
    await expect(saveLocation(place)).rejects.toThrow('Only an owner can write map records');
    expect(calls).toHaveLength(6);
  } finally {
    vi.unstubAllGlobals();
  }
});

it('can finish placing the box after the site was saved and the placement failed', async () => {
  h.get.mockResolvedValue({ ...values, saved: true });
  h.destinations.mockResolvedValue([]);
  const site = firstSite(place)!;
  const attempts = vi.fn()
    .mockImplementationOnce(() => Response.json({ error: 'unavailable', message: 'Cannot save the box position yet' }, { status: 503 }))
    .mockImplementationOnce(() => Response.json({ key: 'box', source: 'owner', lat: 40.7128, lon: -74.006 }));
  let created = false;
  vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const req = new Request(input, init);
    const path = new URL(req.url).pathname;
    if (path === '/v1/map/twin/places/box' && req.method === 'PUT') return attempts(await req.json());
    if (path === '/v1/sites' && req.method === 'GET') return Response.json([site]);
    if (path === '/v1/sites' && req.method === 'POST') {
      if (created) return Response.json({ error: 'conflict' }, { status: 409 });
      created = true;
      return Response.json(site, { status: 201 });
    }
    return Response.json({ error: 'not_found' }, { status: 404 });
  }));
  try {
    render(<FirstRun onDone={vi.fn()} />);
    await screen.findByText('Existing wizard');
    const saveLocation = h.props.onSaveLocation as (d: unknown) => Promise<unknown>;
    await expect(saveLocation(place)).rejects.toThrow('Cannot save the box position yet');
    await expect(saveLocation(place)).resolves.toMatchObject({ status: 'exists', id: site.id });
    const position = { lat: 40.7128, lon: -74.006, create_only: true };
    expect(attempts.mock.calls).toEqual([[position], [position]]);
  } finally {
    vi.unstubAllGlobals();
  }
});

it('asks the box to use the setup time zone only when its clock runs in another zone (C-07)', async () => {
  const calls: Array<{ url: string; method: string; body: unknown }> = [];
  const replies = [
    Response.json({ available: true, zone: 'UTC' }),
    Response.json({ id: 'act_zone', type: 'system.set_timezone', state: 'awaiting_approval' }, { status: 202 }),
    Response.json({ available: true, zone: 'America/New_York' }),
  ];
  vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const req = new Request(input, init);
    calls.push({ url: new URL(req.url).pathname, method: req.method, body: await req.clone().json().catch(() => undefined) });
    return replies.shift()!;
  }));
  try {
    const sdk = new OneMind({ baseUrl: window.location.origin, token: 'owner-token', retries: 0 });
    await expect(requestBoxZone(sdk, 'America/New_York')).resolves.toMatchObject({ id: 'act_zone', state: 'awaiting_approval' });
    expect(calls[0]).toMatchObject({ url: '/v1/system/time', method: 'GET' });
    expect(calls[1]).toMatchObject({ url: '/v1/system/time/zone', method: 'POST', body: { zone: 'America/New_York' } });
    // The box already runs in the chosen zone: nothing is filed.
    await expect(requestBoxZone(sdk, 'America/New_York')).resolves.toBeUndefined();
    expect(calls).toHaveLength(3);
  } finally {
    vi.unstubAllGlobals();
  }
});

it('says the clock could not be changed only when the owner leaves setup, so no toast covers the wizard buttons (golden path)', async () => {
  h.get.mockReset().mockResolvedValue({ ...values, time_zone: 'Europe/Berlin', saved: true });
  h.save.mockReset().mockResolvedValue({});
  h.destinations.mockResolvedValue([]);
  h.state.mockResolvedValue({ complete: false, settings_saved: true, backups_enabled: false, destinations: 0, kit: noKit });
  h.toast.mockReset();
  vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL) => new URL(new Request(input).url).pathname === '/v1/system/time'
    ? Response.json({ available: true, zone: 'UTC' })
    : Response.json({ error: { code: 'conflict', message: 'the host service cannot set it', reason: 'host_unavailable' } }, { status: 409 })));
  try {
    render(<FirstRun onDone={h.done} />);
    await screen.findByText('Existing wizard');
    const save = h.props.onSaveSettings as (d: unknown) => Promise<void>;
    await act(async () => { await save({ boxName: 'home-hub', timeZone: 'Europe/Berlin', backup: { destination: 'usb', destinationId: values.backup_destination_id, kitSaved: false } }); });
    await new Promise((r) => setTimeout(r, 50));
    expect(h.toast).not.toHaveBeenCalled();
    await act(async () => { (h.props.onLeave as () => void)(); await new Promise((r) => setTimeout(r, 50)); });
    expect(h.toast).toHaveBeenCalledExactlyOnceWith(expect.objectContaining({ tone: 'warn', title: 'The box clock still uses its old time zone' }));
  } finally {
    vi.unstubAllGlobals();
  }
});

// Build the map (founder decision 2026-12-02): the first Space and "A few new things" save on the box.
const spacesDoc = { version: 1 as const, classic_desktop: false, active_space_id: 'overview', display_pins: {}, spaces: [
  { id: 'overview', name: 'Overview', place_id: null, kind: 'panels' as const, layout: 'one' as const, split: 0.6, wallpaper: 'dusk', slots: [] },
] };

it('only offers starter Spaces whose tabs can open on the desktop', () => {
  expect(FIRST_RUN_KITS.map((kit) => kit.id)).toContain('full-desktop');
  const brokenTabs = FIRST_RUN_KITS.flatMap(({ id }) => {
    const { doc } = withFirstSpace(spacesDoc, id, null);
    return doc.spaces[1]!.slots.flatMap(({ tabs }) => tabs.filter((tab) => {
      const screen = panelScreen(tab);
      return !screen || screen.path.includes(':');
    }));
  });
  expect(brokenTabs).toEqual([]);
  expect(() => withFirstSpace(spacesDoc, 'family', null)).toThrow(/not offered/);
  expect(() => withFirstSpace(spacesDoc, 'desk-work', null)).toThrow(/not offered/);
});

it('adds the picked kit as a new active Space whose place is the saved site, within the 10-Space limit', () => {
  expect(FIRST_RUN_KITS.find((k) => k.id === 'health')).toMatchObject({ name: 'Health' });
  const { doc, name } = withFirstSpace(spacesDoc, 'health', 'rivera-home');
  expect(name).toBe('Health');
  expect(doc.spaces).toHaveLength(2);
  expect(doc.spaces[1]).toMatchObject({
    name: 'Health', place_id: 'rivera-home', layout: 'main-two',
    slots: [
      { tabs: ['health'], active_tab: 0 },
      { tabs: ['activity'], active_tab: 0 },
      { tabs: ['updates', 'approvals'], active_tab: 0 },
    ],
  });
  expect(doc.active_space_id).toBe(doc.spaces[1]!.id);
  expect(doc.spaces[1]!.id).toMatch(/^[a-z0-9][a-z0-9-]{0,63}$/);
  expect(withFirstSpace(spacesDoc, 'blank', null).doc.spaces[1]!.place_id).toBeNull();
  expect(() => withFirstSpace(spacesDoc, 'no-such-kit', null)).toThrow(/not offered/);
  const full = { ...spacesDoc, spaces: Array.from({ length: 10 }, (_, i) => ({ ...spacesDoc.spaces[0]!, id: i ? `s${i}` : 'overview' })) };
  expect(() => withFirstSpace(full, 'health', null)).toThrow(/10 Spaces/);
});

it('saves the first Space with the ETag it read, and the brief and theme in the Home document', async () => {
  h.get.mockResolvedValue({ ...values, saved: true });
  h.destinations.mockResolvedValue([]);
  const calls: Array<{ url: string; method: string; body: unknown; match: string | null }> = [];
  const home = { version: 3, layout: 'desktop', appearance: { theme: 'system', wallpaper: 'om-dusk-01', accent: 'wallpaper', density: 'comfortable', reduce_transparency: false, reduce_motion: 'system' },
    dock: [], grid: { order: [], hidden: [] }, widgets: [], recent: [], links: [], seen: { whats_new: null, welcome_tips_closed: ['tip-a'] }, default_apps: {} };
  vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const req = new Request(input, init);
    const url = new URL(req.url).pathname;
    calls.push({ url, method: req.method, body: await req.clone().json().catch(() => undefined), match: req.headers.get('if-match') });
    if (url === '/v1/me/spaces') return Response.json(req.method === 'GET' ? spacesDoc : await req.json(), { headers: { etag: '"1-abc"' } });
    if (url === '/v1/me/home') return Response.json(req.method === 'GET' ? home : await req.json(), { headers: { etag: '"home-1"' } });
    return Response.json({}, { status: 404 });
  }));
  try {
    render(<FirstRun onDone={h.done} />);
    await screen.findByText('Existing wizard');
    expect(h.props.spaceKits).toEqual(FIRST_RUN_KITS);
    expect(h.props.networkHref).toBe('/network');
    const saveSpace = h.props.onSaveSpace as (kit: string, place?: unknown) => Promise<unknown>;
    await expect(saveSpace('health', { status: 'saved', id: 'rivera-home', name: 'Rivera Home' })).resolves.toEqual({ name: 'Health', placed: true });
    const put = calls.find((c) => c.url === '/v1/me/spaces' && c.method === 'PUT')!;
    expect(put.match).toBe('"1-abc"');
    expect((put.body as typeof spacesDoc).spaces[1]).toMatchObject({ name: 'Health', place_id: 'rivera-home' });
    await expect(saveSpace('health')).resolves.toEqual({ name: 'Health', placed: false });

    const saveFeatures = h.props.onSaveFeatures as (d: unknown) => Promise<void>;
    await saveFeatures({ brief: false, theme: 'dark' });
    const homePut = calls.find((c) => c.url === '/v1/me/home' && c.method === 'PUT')!;
    expect(homePut.match).toBe('"home-1"');
    expect(homePut.body).toMatchObject({ appearance: { theme: 'dark', wallpaper: 'om-dusk-01' }, seen: { welcome_tips_closed: ['tip-a', 'overview-brief'] } });
  } finally {
    vi.unstubAllGlobals();
  }
});
