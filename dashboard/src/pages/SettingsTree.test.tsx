// SPDX-License-Identifier: Apache-2.0
// The Settings tree: one list of grouped sections, each placed once, found by search, with stable and legacy routes.
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, useLocation } from 'react-router';
import { afterEach, expect, it, vi } from 'vitest';
import { SETTINGS_GROUPS, SETTINGS_SECTIONS } from '@onemind/ui';
import { App } from '../App';
import { DEMO_TOKENS } from '../api/fixtures';
import { MockApi } from '../api/mock';
import { pageIdFor, SETTINGS_PAGES, SCREENS } from '../screens/registry';
import { SETTINGS_DESTINATIONS } from '../screens/settingsDestinations';
import { SETTINGS_ALIAS, toRoute } from '../shell/routes';
import { SessionProvider } from '../session';

/** Every Settings route that existed before the restructure (27 sections): each must still reach its screen. */
const PREVIOUS_ROUTES = ['default-apps', 'desktop', 'appearance', 'region', 'account', 'users', 'devices', 'network', 'backups', 'updates', 'notifications', 'automation', 'agents', 'ai', 'storage', 'apps', 'care', 'about', 'time', 'recovery', 'security', 'sign-in-keys', 'verification', 'standing-approvals', 'permissions', 'activity-monitor', 'accessibility', 'plugin-keys', 'file-sharing'];

function Where() {
  return <p data-testid="where">{useLocation().pathname}</p>;
}
function mount(path: string, token = 'owner-demo') {
  vi.stubGlobal('fetch', vi.fn(async () => new Response('{}', { status: 404, headers: { 'content-type': 'application/json' } })));
  window.sessionStorage.setItem('onemind.token', token);
  render(
    <MemoryRouter initialEntries={[path]}>
      <SessionProvider deps={{ mock: false, makeApi: () => new MockApi(token as 'owner-demo'), knownPrincipal: () => DEMO_TOKENS[token] }}>
        <App mock={false} />
        <Where />
      </SessionProvider>
    </MemoryRouter>,
  );
}
afterEach(() => vi.unstubAllGlobals());

it.each([
  ['Installed', '/installed'],
  ['Desktop apps', '/desktop-apps'],
  ['Plugins', '/plugins'],
  ['Add a machine', '/fabric/add'],
  ['Move from a cluster', '/migrate'],
  ['Live usage', '/usage'],
  ['Troubleshoot', '/troubleshoot'],
  ['Alerts', '/alerts'],
  ['Map sources', '/world'],
  ['OneRadio', '/oneradio'],
  ['Offline library', '/library'],
])('finds %s in Settings, opens %s and returns to Settings', async (label, path) => {
  mount('/settings');
  const user = userEvent.setup();
  const search = await screen.findByRole('searchbox', { name: 'Search settings' });
  await user.click(search);
  await user.paste(label);
  const nav = within(screen.getByRole('navigation', { name: 'Settings sections' }));
  const found = nav.getByRole('link', { name: label });
  expect(found).toHaveAttribute('href', path);
  expect(found).toHaveAccessibleDescription(SETTINGS_DESTINATIONS.find(link => link.href === path)!.description);
  expect(found.querySelector('.om-set-nav-icon svg')).toBeInTheDocument();
  expect(found.querySelector('.om-set-nav-chev svg')).toBeInTheDocument();
  await user.keyboard('{Enter}');
  expect(screen.getByTestId('where').textContent).toBe(path);
  await user.click(await screen.findByRole('link', { name: 'Back to Settings' }));
  expect(screen.getByTestId('where').textContent).toBe('/settings');
});

it.each(Object.keys(DEMO_TOKENS))(
  'offers each permitted Settings destination once for %s', async (token) => {
    mount('/settings', token);
    const nav = await screen.findByRole('navigation', { name: 'Settings sections' });
    const redirects = new Map(SCREENS.flatMap(item => (item.redirects ?? []).map(({ from, to }) => [from, to] as const)));
    const links = [...nav.querySelectorAll('a[href]')].map(link => link.getAttribute('href')!);
    const canonical = links.map(path => redirects.get(path) ?? path);
    expect(canonical).toHaveLength(new Set(canonical).size);
    const allowed = token === 'owner-demo' || token === 'adult-demo'
      ? SETTINGS_DESTINATIONS.filter(item => token === 'owner-demo' || item.id !== 'troubleshoot').map(item => item.href)
      : ['/installed'];
    expect(SETTINGS_DESTINATIONS.map(item => item.href).filter(path => links.includes(path))).toEqual(allowed);
  },
);

it('keeps Troubleshoot beside About & diagnostics and finds it by its former Recovery listing', async () => {
  mount('/settings/about');
  const user = userEvent.setup();
  const nav = within(await screen.findByRole('navigation', { name: 'Settings sections' }));
  const about = nav.getByRole('link', { name: 'About & diagnostics' });
  const troubleshoot = nav.getByRole('link', { name: 'Troubleshoot' });
  expect(about).toHaveAttribute('aria-current', 'page');
  expect(troubleshoot.closest('li')).toBe(about.closest('li')?.nextElementSibling);
  expect(troubleshoot.className).toBe(about.className);
  await user.click(nav.getByRole('searchbox', { name: 'Search settings' }));
  await user.paste('Recovery and reset');
  expect(nav.getByRole('link', { name: 'Recovery and reset' })).toBeVisible();
  await user.click(nav.getByRole('link', { name: 'Troubleshoot' }));
  expect(screen.getByTestId('where')).toHaveTextContent('/troubleshoot');
});

it('places every section exactly once, in a known non-empty group, in the declared group order', () => {
  const ids = SETTINGS_SECTIONS.map((s) => s.id);
  expect(new Set(ids).size).toBe(ids.length);
  const groups = [...new Set(SETTINGS_SECTIONS.map((s) => s.group))];
  expect(groups).toEqual([...SETTINGS_GROUPS]);
  expect(SETTINGS_GROUPS).toEqual(['You & people', 'Sign-in & security', 'Network & sharing', 'Apps & updates', 'Storage & backups', 'Devices & radios', 'AI', 'Display & sound', 'System']);
  const labels = SETTINGS_SECTIONS.map((s) => s.label);
  expect(new Set(labels).size).toBe(labels.length);
});

it('keeps the sign-in group together: Sign-in keys, Permissions and Approval rules', () => {
  const group = SETTINGS_SECTIONS.filter((s) => s.group === 'Sign-in & security').map((s) => s.id);
  expect(group).toEqual(expect.arrayContaining(['sign-in-keys', 'permissions', 'standing-approvals']));
});

it('keeps every previous settings route and lets the owner open Optional Features', async () => {
  for (const id of PREVIOUS_ROUTES) {
    expect(SETTINGS_SECTIONS.map((s) => s.id), id).toContain(id);
    const page = SETTINGS_PAGES.get(id)!;
    expect(page, id).toBeTruthy();
    if (page.to) {
      const screen = SCREENS.find((s) => s.path === page.to);
      expect(screen?.redirects ?? [], id).toContainEqual({ from: `/settings/${id}`, to: page.to });
    } else expect(page.load, id).toBeTypeOf('function');
  }
  expect(SETTINGS_SECTIONS.map((section) => section.id).sort()).toEqual([...PREVIOUS_ROUTES, 'lock-screen', 'optional-features'].sort());
  expect(SETTINGS_PAGES.get('optional-features')?.load).toBeTypeOf('function');
  expect(pageIdFor('/settings/optional-features')).toBe('settings');
  mount('/settings', 'owner-demo');
  const user = userEvent.setup();
  await user.type(await screen.findByRole('searchbox', { name: 'Search settings' }), 'Optional Features');
  const nav = within(screen.getByRole('navigation', { name: 'Settings sections' }));
  const link = nav.getByRole('link', { name: 'Optional Features' });
  expect(link).toHaveAttribute('href', '/settings/optional-features');
  await user.click(link);
  expect(screen.getByTestId('where')).toHaveTextContent('/settings/optional-features');
  expect(await screen.findByRole('heading', { name: 'Optional Features' })).toBeVisible();
});

it.each(['lock', 'password', 'screen', 'sleep', 'idle', 'timeout'])('finds Lock screen by searching for %s', async (term) => {
  mount('/settings');
  await userEvent.setup().type(await screen.findByRole('searchbox', { name: 'Search settings' }), term);
  expect(screen.getByRole('link', { name: 'Lock screen' })).toHaveAttribute('href', '/settings/lock-screen');
});

it('has no loose Settings route outside the tree', () => {
  const settings = SCREENS.find((s) => s.id === 'settings')!;
  expect((settings.extra ?? []).map((e) => e.path).filter((p) => !p.includes(':'))).toEqual([]);
});

it('sends every alias to a real section, and hash links through the same table', () => {
  const ids = new Set<string>(SETTINGS_SECTIONS.map((s) => s.id));
  for (const [from, to] of Object.entries(SETTINGS_ALIAS)) {
    expect(ids.has(from), `${from} shadows a section`).toBe(false);
    expect(ids.has(to), `${from} -> ${to}`).toBe(true);
    expect(toRoute(`#/settings/${from}`)).toBe(`/settings/${to}`);
  }
  expect(toRoute('#/settings/plugin-keys')).toBe('/settings/plugin-keys');
});

it('opens a previous alias at its new place', async () => {
  mount('/settings/passkeys');
  await waitFor(() => expect(screen.getByTestId('where')).toHaveTextContent('/settings/sign-in-keys'));
});

it('keeps the tab and item when an alias redirects', async () => {
  mount('/settings/privacy/rules/r1');
  await waitFor(() => expect(screen.getByTestId('where')).toHaveTextContent('/settings/permissions/rules/r1'));
});

it('shows the grouped list and finds a setting by a word in it, then opens it with Enter', async () => {
  const user = userEvent.setup();
  mount('/settings');
  const nav = await screen.findByRole('navigation', { name: 'Settings sections' });
  for (const g of SETTINGS_GROUPS) expect(within(nav).getByText(g, { selector: '.om-set-nav-title' })).toBeInTheDocument();
  await user.type(within(nav).getByRole('searchbox'), 'yubikey{Enter}');
  expect(within(nav).getAllByRole('link').map((a) => a.textContent)).toEqual(expect.arrayContaining([expect.stringContaining('Sign-in keys')]));
  await waitFor(() => expect(screen.getByTestId('where')).toHaveTextContent('/settings/sign-in-keys'));
});

it('finds a section by the name of its group', async () => {
  const user = userEvent.setup();
  mount('/settings');
  const nav = await screen.findByRole('navigation', { name: 'Settings sections' });
  await user.type(within(nav).getByRole('searchbox'), 'storage & backups');
  const links = within(nav).getAllByRole('link').map((a) => a.textContent ?? '');
  expect(links.some((t) => t.includes('Storage'))).toBe(true);
  expect(links.some((t) => t.includes('Backups'))).toBe(true);
  expect(links.some((t) => t.includes('Appearance'))).toBe(false);
});

it('serves plugin signing keys inside the Settings frame', async () => {
  mount('/settings/plugin-keys');
  const nav = await screen.findByRole('navigation', { name: 'Settings sections' });
  expect(within(nav).getByRole('link', { name: /Plugin signing keys/ })).toHaveAttribute('aria-current', 'page');
});
