// SPDX-License-Identifier: Apache-2.0
// A sample hub for pages-fit.spec.ts. The dashboard build under test is the demo, and the demo has no data for pages
// that ask the hub themselves (Files, Plugins, Backups, Network, ...). liveHub() turns the demo off in the page and
// answers GET /v1/... with the samples below, so those pages show rows, buttons and long names, as on a real box.
// All names and addresses are made up (addresses from the documentation ranges).
import { expect, type Page } from '@playwright/test';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { DASH_TOKEN, FIXED_TIME } from './screens';

const ago = (seconds: number) => new Date(FIXED_TIME.getTime() - seconds * 1000).toISOString();
/** A long name of words, and one that has no place to break. */
export const LONG_PERSON = 'Maximiliana Constantinopoulou-Featherstonehaugh';
export const LONG_WORD = 'Donaudampfschifffahrtsgesellschaftskapitaensmuetze';
const LONG_APP = 'Household Paperwork and Receipts Archive with Text Search';

const person = (id: string, name: string, role: string, extra = {}) => ({ id, username: id, display_name: name, role, created_at: ago(9e6), last_seen_at: ago(4000), disabled: false, enrolled: true, passkeys: 1, totp: true, ...extra });
const app = (id: string, name: string, extra = {}) => ({
  id, name, version: '2.10.7-community.1', description: `${name}: keeps everything on your own box and works without the internet.`, category: 'productivity',
  license: 'AGPL-3.0-or-later', licence_class: 'L2', source: `https://example.org/${id}`, archs: ['amd64', 'arm64'], requires: { gpu: false, minMemoryMb: 1024 }, web_port: 8080,
  installed: false, status: 'not_installed', links: { docs: 'https://example.org/docs', website: 'https://example.org' }, tier: 'verified', scan: { scanned_at: ago(86400), result: 'pass' }, ...extra,
});
const action = (id: string, type: string, state: string, params: object, extra = {}) => ({
  id, type, params, state, idempotency_key: `00000000-0000-4000-8000-${id.padStart(12, '0')}`, expires_at: ago(-2700), created_at: ago(120), updated_at: ago(120),
  requested_by: { id: 'household-paperwork-agent', kind: 'agent', role: 'agent' }, ...extra,
});
const node = (node_id: string, hostname: string, role: string) => ({
  schema: 'onemind.node.status/v1', node_id, hostname, role, status: 'online', last_seen: ago(4), observed_at: ago(4), board: 'x86_64-efi', arch: 'amd64', agent_version: '0.1.0', uptime_s: 180000,
  os: { id: 'debian', version_id: '13', pretty: 'Debian GNU/Linux 13 (trixie)' }, kernel: '6.12.0-amd64', cpu_model: 'x86-64 mini PC (4 cores)', cpus: 4, mem_total_mb: 15800, mem_available_mb: 9800,
  disk_total_gb: 476.9, disk_free_gb: 401.2, tpm2: true, secure_boot: 'enabled', k3s: { present: true, role: 'server', ready: true }, rauc: { present: true, booted_slot: 'A', slots: [] }, gpu: { nvidia: false, model: null },
});
const slot = (name: string, declared: boolean, names: string[] = [], approval = 'none') => ({ slot: name, declared, names, approval });
const slots = [slot('home_tile', true, ['next-watering-of-the-vegetable-garden']), slot('map_layer', true, ['water-lines', 'soil-moisture-sensors']), slot('settings_panel', true, ['schedule', 'beds']), slot('commands', true, ['run', 'skip-the-next-run'], 'each_time'), slot('dock_item', false)];
const file = (name: string, type: 'file' | 'dir', size: number | null) => ({ name, path: `/${name}`, type, size, mtime: ago(7e5), ...(type === 'file' ? { mime: 'application/pdf' } : {}) });
const destination = (id: string, label: string, primary: boolean) => ({ id, label, kind: 's3', primary, append_only: true });

const SPACES = {
  version: 1, classic_desktop: true, active_space_id: 'overview', display_pins: { 'HDMI-A-1': 'wall' },
  spaces: [
    { id: 'overview', name: 'Overview', place_id: null, kind: 'panels', layout: 'one', split: 0.5, wallpaper: 'dawn', slots: [] },
    { id: 'wall', name: 'Kitchen wall', place_id: null, kind: 'panels', layout: 'two', split: 0.5, wallpaper: 'default', display_id: 'HDMI-A-1', slots: [{ active_tab: 0, tabs: ['activity'] }, { active_tab: 0, tabs: ['nodes'] }] },
  ],
};
/** What a hub hands out that starts everybody on the Desktop: the Desktop first, and one Space of each other sort. */
const plain = { place_id: null, split: 0.5, wallpaper: 'dawn', slots: [] };
const DESKTOP_FIRST = {
  ...SPACES, classic_desktop: false, active_space_id: 'desktop', display_pins: {},
  spaces: [
    { ...plain, id: 'desktop', name: 'Desktop', kind: 'desktop', layout: 'one' }, { ...plain, id: 'home', name: 'Home', kind: 'desktop', layout: 'one' },
    { ...plain, id: 'work', name: LONG_WORD, kind: 'panels', layout: 'two', slots: [{ active_tab: 0, tabs: ['activity'] }, { active_tab: 0, tabs: ['nodes'] }] },
    { ...plain, id: 'overview', name: 'Overview', kind: 'panels', layout: 'one' },
  ],
};
const joined = (id: string, kind: string, name: string, health = 'online') => ({ id, kind, name, health, last_seen: ago(90), detail: null, role: null, os: null, rollout: null, location: null, actions: [] });
const JOINED = [
  joined('node:hub', 'hub', 'living-room-cupboard-top-shelf-hub'), joined('node:garage', 'node', 'garage-workbench-raspberry-pi', 'offline'), joined('vm:web', 'vm', LONG_WORD),
  joined('phone:nia', 'phone', `Phone of ${LONG_PERSON}`), joined('app:dashboard', 'app_device', 'dashboard', 'unknown'),
];
const SAMPLES: Record<string, unknown> = {
  '/v1/me': {
    principal: { id: 'owner', kind: 'person', role: 'owner', display_name: LONG_PERSON, username: 'owner' }, token: null, session: { id: 's1', expires_at: ago(-86400), auth_method: 'password', passkey_at: null },
    passkeys: 1, scopes: ['*'], capabilities: ['can_approve', 'can_request'], step_up: { passkeys_active: true, require_passkey_approval: false }, setup_pending: false, email: null, email_verified: false, totp: true,
  },
  '/v1/me/home': { home: { recent: [] } },
  '/v1/me/spaces': SPACES,
  '/v1/instance': { name: 'The Featherstonehaugh Family Box', version: '0.1.0', hub_node_id: 'hub' },
  '/v1/instance/name': { name: 'The Featherstonehaugh Family Box' },
  '/v1/onboarding/settings': { completed: true },
  '/v1/onboarding/state': { complete: true },
  '/v1/nodes': [node('hub', 'living-room-cupboard-top-shelf-hub', 'hub'), node('garage', 'garage-workbench-raspberry-pi', 'node')],
  '/v1/apps': [
    app('paperwork', LONG_APP, { installed: true, status: 'installed' }), app('photos', `${LONG_WORD} Photos`, { installed: true, status: 'installed' }), app('notes', 'Notes'), app('recipes', LONG_WORD),
    app('garden', 'Garden Planner for the Whole Neighbourhood Association', { tier: 'community' }), app('music', 'Music', { category: 'media' }), app('films', 'Films, Series and Home Videos', { category: 'media' }),
  ],
  '/v1/actions': [
    action('1', 'app.install', 'awaiting_approval', { app_id: 'garden' }), action('2', 'app.remove', 'awaiting_approval', { app_id: 'photos' }), action('3', 'app.install', 'awaiting_approval', { app_id: 'recipes' }),
    action('4', 'app.install', 'succeeded', { app_id: 'paperwork' }, { decided_by: { id: 'owner', kind: 'person', role: 'owner' }, updated_at: ago(80000), result: { outcome: 'succeeded', message: 'applied', steps: [] } }),
  ],
  '/v1/users': [person('owner', LONG_PERSON, 'owner'), person('alex', LONG_WORD, 'adult'), person('kai', 'Kai', 'child', { enrolled: false, last_seen_at: null }), person('sam', 'Samantha Featherstonehaugh', 'guest', { disabled: true })],
  '/v1/fleet': { members: JOINED, sources: [{ name: 'nodes', state: 'ok' }], counts: { total: JOINED.length, online: 3 }, versions: [], active_rollout_id: null },
  '/v1/agents': [],
  '/v1/alerts': [],
  '/v1/notifications': [],
  '/v1/sites': [],
  '/v1/plugins': [
    { id: 'irrigation', name: 'Irrigation and Soil Moisture for the Vegetable Garden', installed_version: '1.2.0-beta.14', status: 'installed', slots },
    { id: 'solar', name: LONG_WORD, installed_version: null, status: 'stopped', slots }, { id: 'zigbee', name: 'Zigbee', installed_version: '1.2.0', status: 'failed', slots },
  ],
  '/v1/files/roots': [
    { root: 'home:owner', kind: 'home', name: `Files of ${LONG_PERSON}`, path: '/', access: 'read-write', writable: true, used_bytes: 2e9, quota_bytes: 5e10, free_bytes: 4.8e10 },
    { root: 'shared', kind: 'shared', name: 'Shared with everybody at home', path: '/', access: 'read-write', writable: true, used_bytes: 2e9, quota_bytes: null, free_bytes: 4.8e10 },
  ],
  '/v1/files/list': [
    file('Holiday photographs and videos of the whole family', 'dir', null), file(`${LONG_WORD}_${LONG_WORD}.pdf`, 'file', 48_000_000),
    file('Insurance letter about the roof, second reminder, scanned on both sides.pdf', 'file', 1_200_000), file('notes.txt', 'file', 12),
  ],
  '/v1/files/trash': [],
  '/v1/files/grants': [{ id: 'g1', subject: { kind: 'app', id: 'household-paperwork-archive' }, slot: null, root: 'shared', path: '/Household paperwork/Scanned letters', access: 'read-only', revoked_at: null }],
  '/v1/files/requests': [],
  '/v1/files/shares': [{ id: 's1', name: 'Insurance letter for the roofing company', created_by: 'owner', state: 'active', items: [{ kind: 'file', root: 'home:owner', path: '/Insurance letter.pdf' }], password: true, created_at: ago(9000), expires_at: ago(-900000), opened_count: 3 }],
  '/v1/files/quotas': [{ person_id: 'alex', root: 'home:alex', limit_bytes: 5e10, used_bytes: 1e9 }],
  '/v1/files/downloads': { downloads: [] },
  '/v1/backups/status': {
    health: 'ok', agent: 'ok', reason: null, last_success_at: ago(40000), last_verified_restore_at: ago(400000), next_run_at: ago(-40000), badges: { box: { state: 'backed_up' } },
    destinations: [{ id: 'd1', status: 'ok', last_success_at: ago(40000) }],
  },
  '/v1/backups/destinations': [destination('d1', 'Encrypted archive in the storage room of the neighbours across the street', true), destination('d2', LONG_WORD, false)],
  '/v1/backups/runs': [{ id: 'run-1', state: 'succeeded', destination_id: 'd1', started_at: ago(40100), finished_at: ago(40000), error: null }],
  '/v1/backups/verifications': [],
  '/v1/backups/content': [],
  '/v1/backups/snapshots': [{ id: 'a1b2c3d4e5f6', app_id: 'paperwork', taken_at: ago(40000), destination_id: 'd1', reason: 'before the update of the paperwork archive' }],
  '/v1/restores': [],
  '/v1/network': {
    available: true, reason: null, message: null, at: ago(20), dropped: 0,
    interfaces: [
      { name: 'enp0s31f6', kind: 'ethernet', state: 'up', mac: '00:00:5e:00:53:01', mtu: 1500, addresses: ['192.0.2.10/24', '2001:db8:85a3:8d3:1319:8a2e:370:7348/64'], wifi: null },
      { name: 'wlp0s20f3', kind: 'wifi', state: 'down', mac: '00:00:5e:00:53:02', mtu: 1500, addresses: [], wifi: { signal_dbm: -61 } },
    ],
    gateways: [{ interface: 'enp0s31f6', via: '192.0.2.1', family: 'ipv4' }], dns: ['192.0.2.53', '2001:db8:85a3:8d3:1319:8a2e:370:53'],
    ports: [{ proto: 'tcp', addr: '0.0.0.0', port: 22, scope: 'any' }, { proto: 'tcp', addr: '192.0.2.10', port: 443, scope: 'address' }],
  },
  '/v1/network/firewall': {
    available: true, reason: null, message: null, at: ago(20), dropped: 0, truncated: 0, editable: false, exposure: 'lan_and_mesh_only', default_action: 'drop', open_to_anywhere: [],
    headline: 'Blocked by default. Only your home network (LAN), your mesh and this box itself can reach anything.', sets: [{ name: 'lan4', elements: ['198.51.100.0/24'] }],
    chains: [{ name: 'lan', base: false, hook: null, policy: null, audience: 'lan', rules: 1 }],
    rules: [{ chain: 'lan', position: 1, action: 'accept', kind: 'open_port', audience: 'lan', proto: 'tcp', ports: ['443'], understood: true, summary: 'Devices on your home network (LAN) can reach TCP 443 (the OneMind dashboard and gateway, HTTPS).' }],
    other_tables: [{ family: 'ip', name: 'kube-proxy', chains: 3, rules: 12 }],
  },
  '/v1/domains': { enabled: false, acme: { account_thumbprint: null, issuance: 'not_available_yet' }, domains: [] },
  '/v1/mesh': {
    mode: 'lan', box: 'family-box', control: { state: 'off', checked_at: null }, relay: null, nodes: [], devices: [], names: { lan: ['family-box.local'], mesh: [] }, apps: [], https: true, ca_sha256: 'ab'.repeat(32),
    settings: { enabled: false, provider: null, control_url: '', saved: false }, setup: { state: 'not_set_up', reason: 'no_provider', next_step: 'Choose a mesh provider.', detail: 'No mesh provider is chosen.' },
  },
  '/v1/mesh/devices': { mesh: 'off', control: 'off', devices: [], pending_keys: [] },
};

/** Every list of the gateway's description (sdk/openapi), empty: a hub on its first day. Pages then show their forms, not an error. */
function emptyLists(): Record<string, unknown> {
  interface Spec { paths: Record<string, { get?: { responses?: Record<string, { content?: Record<string, { schema?: { type?: string } }> }> } }> }
  const spec = JSON.parse(readFileSync(fileURLToPath(new URL('../../../sdk/openapi/onemind-v1.json', import.meta.url)), 'utf8')) as Spec;
  return Object.fromEntries(Object.entries(spec.paths)
    .filter(([path, way]) => !path.includes('{') && way.get?.responses?.['200']?.content?.['application/json']?.schema?.type === 'array').map(([path]) => [path, []]));
}

const BOOKS: Record<string, unknown> = {
  '/v1/builtin-apps': [{ id: 'library', name: 'Library', route: '/apps/library', state: 'existing' }],
  '/v1/native-library/library': { engine: 'Calibre-Web', state: 'ready', items: [{ id: 'sample-book', title: 'The sample book' }] },
};

/** The one place in the built main file that turns the demo on (dashboard/src/main.tsx). */
const DEMO_SWITCH = /mock:[\w$]+,makeApi:[\w$]+=>new [\w$]+\([\w$]+,\{stepMs:\w+\}\)/g;

/** Opens the dashboard with the sample answers and optional overrides. Call it before page.goto(). */
export async function liveHub(page: Page, { spaces = false, wallpaper = 'dawn', desktop = false, books = false, more = {} as Record<string, unknown>, lists = false } = {}): Promise<{ switched: () => number }> {
  let switched = 0;
  const empty = lists ? emptyLists() : {};
  await page.route(/\/assets\/index-[^/]+\.js$/, async (route) => {
    const answer = await route.fetch();
    let inFile = 0;
    const body = (await answer.text()).replace(DEMO_SWITCH, () => (inFile++, 'mock:!1,makeApi:void 0'));
    switched = inFile; // per file: WebKit asks for the same file twice
    await route.fulfill({ response: answer, body });
  });
  await page.route('**/v1/**', async (route) => {
    const { pathname } = new URL(route.request().url());
    const answer = more[pathname] ?? (books ? BOOKS[pathname] : undefined) ?? SAMPLES[pathname] ?? empty[pathname];
    const sample = pathname === '/v1/me/spaces'
      ? desktop ? DESKTOP_FIRST : { ...SPACES, classic_desktop: !spaces, spaces: SPACES.spaces.map((s) => (s.id === 'overview' ? { ...s, wallpaper } : s)) }
      : answer;
    await route.fulfill(sample === undefined || route.request().method() !== 'GET'
      ? { status: 404, json: { error: 'not_found', message: 'The sample hub has no answer for this.' } }
      : { status: 200, json: sample, headers: { etag: '"1"' } });
  });
  return { switched: () => switched };
}

/** The names a browser keeps this person's settings under (dashboard/src/data/prefs.ts, personKey): in the demo, and on a hub. */
const PERSON_KEYS = ['owner', `token-${Array.from(DASH_TOKEN).reduce((h, c) => Math.imul(h ^ c.charCodeAt(0), 0x01000193) >>> 0, 0x811c9dc5).toString(16).padStart(8, '0')}`];

/** Signs in with choices made in Settings, Appearance. Call it before page.goto(). */
export async function signIn(page: Page, appearance: { wallpaper?: string; transparency?: 'off' } = {}): Promise<void> {
  await page.addInitScript(([token, keys, saved]) => {
    window.sessionStorage.setItem('onemind.token', token as string);
    for (const key of keys as string[]) window.localStorage.setItem(`onemind.person.${key}:onemind.appearance.v1`, saved as string);
  }, [DASH_TOKEN, PERSON_KEYS, JSON.stringify({ appearance })] as const);
}

export function expectLive(hub: { switched: () => number }): void {
  expect(hub.switched(), 'the demo switch of dashboard/src/main.tsx was not found in the build: change DEMO_SWITCH in sample-hub.ts').toBe(1);
}
