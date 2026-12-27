// SPDX-License-Identifier: Apache-2.0
// WO-115: one table of addresses × apps, read in every place that lists or opens an installed app. Each place must
// show every app and give the same answer. The expected sentences are written out here, not taken from the code.
import { ToastProvider } from '@onemind/ui';
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { useState, type ReactElement } from 'react';
import { MemoryRouter, useLocation } from 'react-router';
import { afterAll, afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { appOpening, boxAddress, onBox } from '../data/adapters';
import { AppManagement } from '../pages/AppManagement';
import { HomeCommandBar } from '../pages/HomeCommandBar';
import { Installed } from '../pages/Installed';
import { ReachBoxHelp } from '../pages/ReachBoxHelp';
import { SimpleHome } from '../pages/SimpleHome';
import { AppsSpace } from '../pages/spaces/Apps';
import { AskBar } from '../shell/ask/AskBar';
import { Launchpad } from '../shell/Launchpad';
import { seriousViolations } from '../test/helpers';
import { OpenAppProvider, useOpenApp } from './appOpener';

const BOX = { name: 'onemind-nnx8em.local', url: 'https://onemind-nnx8em.local' };
const base = { version: '1', description: '', category: 'developer', icon: null, license: 'MIT', source: null, archs: ['amd64'], requires: null, links: null, tier: 'community', scan: null };
const APPS = [
  { ...base, id: 'cyberchef', name: 'CyberChef', installed: true, status: 'installed', web_port: 31080 },
  { ...base, id: 'mosquitto', name: 'Mosquitto', installed: true, status: 'installed', web_port: null },
  { ...base, id: 'kolourpaint', name: 'KolourPaint', installed: false, status: 'stopped', web_port: 31081 },
];
const api = vi.hoisted(() => ({
  instanceAddress: vi.fn(), openAppSession: vi.fn(), appSettings: vi.fn(async () => ({ fields: [], values: {} })), appLogs: vi.fn(async () => ''),
}));
const signedIn = { api, token: 't', mock: false, principal: { id: 'owner', role: 'owner' } };
const permissions = { canRequest: 'yes', freshness: 'live', actionList: [] as { params: { app_id: string }; state: string }[] };
const requestApp = vi.fn();
vi.mock('../session', () => ({ useSignedIn: () => signedIn, useSession: () => ({ signOut: vi.fn() }) }));
vi.mock('../data/hub', async (real) => ({ ...(await real<object>()), useHub: () => ({
  instance: { data: {} }, nodes: { data: [] }, actions: { data: [] }, apps: { data: APPS, loading: false },
  ...permissions, now: Date.now(), asOf: new Date().toISOString(), state: 'answering', timeOf: () => new Date().toISOString(), reloadAll: vi.fn(), appName: (id: string) => id,
}) }));
vi.mock('../shell/Shell', () => ({ useShell: () => ({ role: 'owner', view: 'pro', nav: [], requestApp, openPalette: vi.fn() }), useActivity: () => ({ events: [] }) }));
vi.mock('../shell/spacesDesktop', async (real) => ({ ...(await real<object>()), useSpacesDesktop: () => ({ enabled: true }) }));
vi.mock('../pages/HomeRecent', () => ({ HomeRecent: () => null }));
vi.mock('../pages/default-apps/DefaultApps', () => ({ OpenWith: () => null }));
vi.mock('../pages/market/AppRegistryCard', () => ({ AppRegistryCard: () => null }));
vi.mock('../pages/AppFabricState', () => ({ AppFabricState: () => null }));
vi.mock('../pages/AppRollback', () => ({ AppRollback: () => null }));
vi.mock('../pages/AppDepth', () => ({ AppDepth: () => null }));

const dom = (globalThis as unknown as { jsdom: { reconfigure(o: { url: string }): void } }).jsdom;
const firstUrl = window.location.href;
let tab: { opener: unknown; close: ReturnType<typeof vi.fn>; location: { href: string } };

beforeEach(() => {
  permissions.canRequest = 'yes';
  permissions.freshness = 'live';
  permissions.actionList = [];
  requestApp.mockClear();
  api.instanceAddress.mockReset().mockResolvedValue(BOX);
  api.openAppSession.mockReset().mockResolvedValue(undefined);
  tab = { opener: 1, close: vi.fn(), location: { href: 'about:blank' } };
  vi.spyOn(window, 'open').mockReturnValue(tab as unknown as Window);
  vi.stubGlobal('fetch', vi.fn(async () => Response.json([])));
});
afterEach(() => { cleanup(); vi.restoreAllMocks(); vi.unstubAllGlobals(); });
afterAll(() => dom.reconfigure({ url: firstUrl }));

function Path() { return <output data-testid="path">{useLocation().pathname}</output>; }
function show(at: string, page: ReactElement) {
  dom.reconfigure({ url: at });
  return render(<MemoryRouter><ToastProvider><OpenAppProvider>{page}<Path /></OpenAppProvider></ToastProvider></MemoryRouter>);
}
function CommandBar() {
  const { opening, open } = useOpenApp();
  return <HomeCommandBar apps={[{ ...APPS[0]!, id: 'hermes-agent', name: 'Hermes' }]} openPalette={() => {}} opening={opening} onOpen={open} />;
}

const NAMED = (host: string) => ({ here: `https://cyberchef.${host}/` });
const AWAY = {
  reason: "Apps open by your box's name. Open OneMind at onemind-nnx8em.local, and CyberChef opens there.",
  link: 'https://onemind-nnx8em.local/installed/cyberchef',
};
const SCREEN = { reason: "This app cannot be opened on the box's own screen yet." };
const ADDRESSES: [string, string, { here?: string; reason?: string; link?: string }][] = [
  ['the box name', 'https://onemind-nnx8em.local/', NAMED('onemind-nnx8em.local')],
  ['onemind.local', 'https://onemind.local/', NAMED('onemind.local')],
  ['an IPv4 address', 'https://192.0.2.10/', AWAY],
  ['an IPv4 address with a port', 'http://192.0.2.10:8080/', AWAY],
  ['an IPv6 address', 'https://[2001:db8::10]/', AWAY],
  ['localhost', 'https://localhost/', SCREEN],
  ['a public name', 'https://box.example.com/', AWAY],
];
const NO_PAGE = 'Mosquitto has no page of its own. It works in the background.';
const STOPPED = 'KolourPaint is stopped. Start it, and it opens.';

/** Where each place names an app, and the control that opens it. */
const PLACES: [string, () => ReactElement, (name: string) => HTMLElement | Promise<HTMLElement>][] = [
  ['the Apps page', () => <AppsSpace />, (n) => within(screen.getByRole('list', { name: /^Self-hosted$/ })).getByText(n).closest('li')!],
  ['the simple Home', () => <SimpleHome />, (n) => within(screen.getByRole('list', { name: 'My apps' })).getByText(n).closest('li')!],
  ['the Installed list', () => <Installed />, (n) => within(screen.getByRole('list', { name: 'Installed apps' })).getByRole('link', { name: n }).closest('li')!],
  ['Ask', () => <AskBar onClose={() => {}} />, async (n) => {
    const field = screen.getByRole('searchbox');
    await userEvent.clear(field);
    await userEvent.type(field, n);
    return screen.getByRole('button', { name: new RegExp(`^${n}`) });
  }],
];

const opener = (row: HTMLElement) => (row.matches('button') ? row : within(row).getByRole('button'));

/** After a click: the app in a new tab, or the message with the reason and the way there. */
async function expectAnswer(want: (typeof ADDRESSES)[number][2]) {
  if (want.here) {
    await waitFor(() => expect(tab.location.href).toBe(want.here));
    return;
  }
  const dialog = await screen.findByRole('dialog', { name: /opens at another address|does not open here/ });
  expect(dialog).toHaveAccessibleDescription(want.reason);
  expect(window.open).not.toHaveBeenCalled();
  const links = within(dialog).queryAllByRole('link');
  if (!want.link) { expect(links).toEqual([]); return; }
  expect(links.map((a) => a.getAttribute('href'))).toEqual([want.link, '/help/box-name']);
  expect(links[0]).toHaveFocus();
}
const noRawPort = () => {
  for (const a of document.querySelectorAll('a[href]')) expect(a.getAttribute('href')).not.toMatch(/:310\d\d/);
};

describe.each(ADDRESSES)('OneMind opened at %s', (_label, at, want) => {
  const known = async () => { if (want.link) await waitFor(() => expect(api.instanceAddress).toHaveBeenCalled()); };

  it.each(['Apps page', 'Launchpad'])('opens the same app from the %s menu', async surface => {
    show(at, surface === 'Apps page' ? <AppsSpace /> : <Launchpad nav={[]} apps={APPS.map(a =>
      ({ id: a.id, name: a.name, href: '/installed/' + a.id }))} onClose={() => {}} onShortcuts={() => {}} />);
    const tile = await screen.findByRole('button', { name: /CyberChef/ });
    if (want.link) await waitFor(() => expect(api.instanceAddress).toHaveBeenCalled());
    if (surface === 'Apps page' && want.reason) await waitFor(() => expect(tile).toHaveAccessibleDescription(want.reason));
    fireEvent.contextMenu(tile);
    const menu = screen.getByRole('menu', { name: 'CyberChef' });
    expect(within(menu).getAllByRole('menuitem').map(item => item.getAttribute('aria-label')))
      .toEqual(['Open', 'App settings', 'Restart', 'Stop', 'Remove…']);
    await userEvent.click(within(menu).getByRole('menuitem', { name: 'Open' }));
    await expectAnswer(want);
    noRawPort();
  });

  it.each(PLACES)('%s shows every installed app and says the same', async (_place, page, row) => {
    show(at, page());
    await known();
    const none = await row('Mosquitto');
    expect(none).toHaveTextContent(NO_PAGE);
    const stopped = await row('KolourPaint');
    expect(stopped).toHaveTextContent(STOPPED);
    noRawPort();
    let chef = await row('CyberChef');
    if (want.reason) await waitFor(async () => { chef = await row('CyberChef'); expect(chef).toHaveTextContent(want.reason!); });
    const button = opener(chef);
    if (want.reason && button !== chef) expect(button).toHaveAccessibleDescription(want.reason);
    await userEvent.click(button);
    await expectAnswer(want);
    noRawPort();
  });

  it("the app's own page says the same", async () => {
    show(at, <AppManagement appId="cyberchef" />);
    await known();
    if (want.reason) {
      expect(await screen.findByText(want.reason)).toBeVisible();
      expect(screen.getByRole('button', { name: 'Open' })).toHaveAccessibleDescription(want.reason);
    }
    await userEvent.click(screen.getByRole('button', { name: 'Open' }));
    await expectAnswer(want);
    noRawPort();
    cleanup();
    show(at, <AppManagement appId="mosquitto" />);
    expect(screen.getByText(NO_PAGE)).toBeVisible();
    expect(screen.queryByRole('button', { name: 'Open' })).toBeNull();
    cleanup();
    show(at, <AppManagement appId="kolourpaint" />);
    expect(screen.getByText(STOPPED)).toBeVisible();
    expect(screen.queryByRole('button', { name: 'Open' })).toBeNull();
  });

  it('the Home command bar says the same for the agent', async () => {
    show(at, <CommandBar />);
    await known();
    const mine = (s?: string) => s?.replace('CyberChef', 'Hermes').replace('cyberchef', 'hermes-agent');
    if (want.reason) expect(await screen.findByText(mine(want.reason)!)).toBeInTheDocument();
    await userEvent.click(screen.getByRole(want.here ? 'link' : 'button', { name: /Ask an agent/ }));
    await expectAnswer({ here: mine(want.here), reason: mine(want.reason), link: mine(want.link) });
  });
});

it.each([
  ['Restart', 'app.restart'], ['Stop', 'app.stop'], ['Remove…', 'app.remove'], ['Start', 'app.start'],
])('uses App Management’s request for %s', async (label, action) => {
  const app = label === 'Start' ? APPS[2]! : APPS[0]!;
  show(BOX.url, <><AppsSpace /><AppManagement appId={app.id} /></>);
  const tile = within(screen.getByRole('list', { name: 'OneMind apps' })).getByText(app.name);
  fireEvent.contextMenu(tile);
  if (label === 'Start') {
    expect(screen.getByRole('menuitem', { name: 'Restart' })).toHaveAttribute('aria-disabled', 'true');
    expect(screen.getByRole('button', { name: 'Restart' })).toBeDisabled();
    expect(screen.getByRole('menuitem', { name: 'Start' })).not.toHaveAttribute('aria-disabled');
    expect(screen.getByRole('button', { name: 'Start' })).toBeEnabled();
  }
  fireEvent.click(screen.getByRole('menuitem', { name: label }));
  fireEvent.click(screen.getByRole('button', { name: label }));
  expect(requestApp.mock.calls).toEqual([[action, app.id], [action, app.id]]);
});

it('hides management for an account without requests and explains a pending request', async () => {
  permissions.canRequest = 'no';
  show(BOX.url, <AppsSpace />);
  fireEvent.contextMenu(await screen.findByRole('button', { name: /CyberChef/ }));
  expect(screen.getAllByRole('menuitem').map(item => item.getAttribute('aria-label'))).toEqual(['Open']);
  cleanup();
  permissions.canRequest = 'yes';
  permissions.actionList = [{ params: { app_id: 'cyberchef' }, state: 'awaiting_approval' }];
  show(BOX.url, <><AppsSpace /><AppManagement appId="cyberchef" /></>);
  fireEvent.contextMenu(within(screen.getByRole('list', { name: 'OneMind apps' })).getByText('CyberChef'));
  const restart = screen.getByRole('menuitem', { name: 'Restart' });
  expect(restart).toHaveAccessibleDescription('A request for this app is waiting.');
  expect(screen.getByRole('button', { name: 'Restart' })).toBeDisabled();
  fireEvent.click(restart);
  expect(requestApp).not.toHaveBeenCalled();
});

it('disables app requests on stale answers in the tile menu and management page', () => {
  permissions.freshness = 'stale';
  show(BOX.url, <><AppsSpace /><AppManagement appId="cyberchef" /></>);
  fireEvent.contextMenu(within(screen.getByRole('list', { name: 'OneMind apps' })).getByText('CyberChef'));
  for (const label of ['Restart', 'Stop', 'Remove…']) {
    expect(screen.getByRole('menuitem', { name: label })).toHaveAttribute('aria-disabled', 'true');
    expect(screen.getByRole('button', { name: label })).toBeDisabled();
  }
});

it('closes Launchpad when App settings opens the management route', async () => {
  function Launcher() {
    const [open, setOpen] = useState(true);
    return open ? <Launchpad nav={[]} apps={[{ id: 'cyberchef', name: 'CyberChef', href: '/installed/cyberchef' }]}
      onClose={() => setOpen(false)} onShortcuts={() => {}} /> : null;
  }
  show(BOX.url, <Launcher />);
  fireEvent.contextMenu(await screen.findByRole('button', { name: 'CyberChef' }));
  fireEvent.click(screen.getByRole('menuitem', { name: 'App settings' }));
  expect(screen.queryByRole('dialog', { name: 'Launcher' })).toBeNull();
  expect(screen.getByTestId('path')).toHaveTextContent('/installed/cyberchef');
});

describe("the box's own screen", () => {
  const AT = 'http://localhost:8080/?kiosk=1';   // the desktop and the wall screen open the same address
  let programs: string[] | undefined;            // what the hub says this screen can open; undefined: it is not that screen
  let popup: { opener: unknown; document: { title: string }; location: { replace: ReturnType<typeof vi.fn> } };
  beforeEach(() => {
    signedIn.token = '';
    popup = { opener: 1, document: { title: '' }, location: { replace: vi.fn() } };
    vi.mocked(window.open).mockReturnValue(popup as unknown as Window);
    vi.stubGlobal('fetch', vi.fn(async (input: string) => new URL(input, AT).pathname !== '/v1/instance/screen' ? Response.json([])
      : programs ? Response.json({ programs, battery: null, network: null }) : Response.json({ error: 'not_found' }, { status: 404 })));
  });
  afterEach(() => { signedIn.token = 't'; });
  const asked = () => waitFor(() => expect(vi.mocked(fetch).mock.calls.some(([url]) => String(url).endsWith('/v1/instance/screen'))).toBe(true));

  it('opens the app in a window of its own on the desktop', async () => {
    programs = ['browser', 'files'];
    show(AT, <AppsSpace />);
    const tile = screen.getByRole('button', { name: /CyberChef/ });
    await waitFor(() => expect(tile).not.toHaveAccessibleDescription(SCREEN.reason));
    await userEvent.click(tile);
    expect(window.open).toHaveBeenCalledWith('about:blank', '_blank', 'popup');
    expect(popup.location.replace).toHaveBeenCalledWith('http://localhost:8080/.onemind/open-app/cyberchef');
    expect(popup.opener).toBeNull();
    expect(api.openAppSession).not.toHaveBeenCalled();
    expect(screen.queryByRole('dialog')).toBeNull();
  });

  it.each([
    ['a wall screen, which offers no programs', () => { programs = []; }],
    ['a page that is not on that screen', () => { programs = undefined; }],
  ])('keeps the message on %s', async (_where, set) => {
    set();
    show(AT, <AppsSpace />);
    await asked();
    await userEvent.click(screen.getByRole('button', { name: /CyberChef/ }));
    await expectAnswer(SCREEN);
  });
});

describe('the message', () => {
  it('names no box while the hub has not said its name, and still leads to the help', async () => {
    api.instanceAddress.mockRejectedValue(new Error('offline'));
    show('https://192.0.2.10/', <AppsSpace />);
    await userEvent.click(screen.getByRole('button', { name: /CyberChef/ }));
    const dialog = await screen.findByRole('dialog');
    expect(dialog).toHaveAccessibleDescription(/^Apps open by your box's own name/);
    expect(dialog).not.toHaveTextContent('onemind.local');
    expect(within(dialog).getAllByRole('link').map((a) => a.getAttribute('href'))).toEqual(['/help/box-name']);
  });

  it('works from the keyboard and has no serious accessibility problem', async () => {
    show('https://192.0.2.10/', <AppsSpace />);
    const tile = await screen.findByRole('button', { name: /CyberChef/ });
    await waitFor(() => expect(tile).toHaveAccessibleDescription(AWAY.reason));
    tile.focus();
    await userEvent.keyboard('{Enter}');
    expect(await screen.findByRole('link', { name: 'Open OneMind at onemind-nnx8em.local' })).toHaveFocus();
    expect(await seriousViolations()).toEqual([]);
    await userEvent.keyboard('{Escape}');
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    expect(tile).toHaveFocus();
  });

  it('leads to the help page, which names the box', async () => {
    show('https://192.0.2.10/', <><AppsSpace /><ReachBoxHelp /></>);
    expect(await screen.findByRole('link', { name: 'Open OneMind at onemind-nnx8em.local' })).toHaveAttribute('href', BOX.url);
    await userEvent.click(screen.getByRole('button', { name: /CyberChef/ }));
    await userEvent.click(await screen.findByRole('link', { name: 'How to reach your box by its name' }));
    expect(screen.getByTestId('path')).toHaveTextContent('/help/box-name');
    expect(screen.queryByRole('dialog')).toBeNull();
  });

  it('shows a failed app sign-in in OneMind, closes the empty tab and never uses the browser alert', async () => {
    const alert = vi.spyOn(window, 'alert').mockImplementation(() => {});
    api.openAppSession.mockRejectedValue(new Error('This app is not shared with you.'));
    show('https://onemind-nnx8em.local/', <AppsSpace />);
    await userEvent.click(screen.getByRole('button', { name: /CyberChef/ }));
    expect(await screen.findByText('OneMind could not open CyberChef')).toBeVisible();
    expect(screen.getByText('This app is not shared with you.')).toBeVisible();
    expect(tab.close).toHaveBeenCalled();
    expect(tab.location.href).toBe('about:blank');
    expect(alert).not.toHaveBeenCalled();
  });
});

describe('the answer', () => {
  it('asks the hub for the name only when this page has none, and the name is never the text of this page', async () => {
    show('https://onemind-nnx8em.local/', <AppsSpace />);
    show('https://localhost/', <AppsSpace />);
    await Promise.resolve();
    expect(api.instanceAddress).not.toHaveBeenCalled();
  });

  it('links only to a plain <name>.local address from the hub', () => {
    expect(boxAddress(BOX)).toEqual(BOX);
    expect(boxAddress({ name: 'box.local', url: 'https://box.local:8443' })).toEqual({ name: 'box.local', url: 'https://box.local:8443' });
    for (const bad of [undefined, {}, { name: 'box.local', url: 'https://other.local' }, { name: 'box.local', url: 'https://box.local.example.com' },
      { name: 'box.local', url: 'javascript:alert(1)//box.local' }, { name: '192.0.2.10', url: 'https://192.0.2.10' }]) expect(boxAddress(bad)).toBeUndefined();
  });

  it('counts an app that is not running as installed, and one that never was as not', () => {
    for (const status of ['stopped', 'failed', 'updating', 'starting', 'rolling_back']) expect(onBox({ installed: false, status })).toBe(true);
    for (const status of ['not_installed', 'installing', undefined]) expect(onBox({ installed: false, status })).toBe(false);
  });

  it('opens a browser app in its window from every address', () => {
    for (const [, at] of ADDRESSES) {
      const { protocol, hostname } = new URL(at);
      expect(appOpening({ id: 'firefox', installed: true, web_port: 3001, browser: true }, undefined, { protocol, hostname })).toEqual({ kind: 'window', path: '/browser/firefox' });
    }
  });
});
