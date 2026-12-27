// SPDX-License-Identifier: Apache-2.0
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { App } from '../../App';
import { DEMO_TOKENS } from '../../api/fixtures';
import { MockApi } from '../../api/mock';
import type { CatalogApp } from '../../api/types';
import * as adapters from '../../data/adapters';
import { SessionProvider } from '../../session';
import { withClassicDesktop } from '../../test/spacesHub';

const openUrl = adapters.openUrl;
const FRIGATE = {
  id: 'frigate', name: 'Frigate', web_port: 8971, status: 'not_installed', installed: false, tier: 'community',
} as CatalogApp;

function mount(app: CatalogApp, who = 'owner-demo') {
  const api = new MockApi(who);
  const openSession = vi.fn(async () => {});
  Object.assign(api, { apps: async () => [app], openAppSession: openSession });
  window.sessionStorage.setItem('onemind.token', who);
  const request = vi.fn(async () => new Response(JSON.stringify([{ id: 'cameras' }]), {
    headers: { 'Content-Type': 'application/json' },
  }));
  vi.stubGlobal('fetch', withClassicDesktop(request));
  vi.spyOn(adapters, 'openUrl').mockImplementation((entry) => openUrl(entry, { protocol: 'https:', hostname: 'hub.local' }));
  render(<MemoryRouter initialEntries={['/cameras']}>
    <SessionProvider deps={{ mock: false, makeApi: () => api, knownPrincipal: () => DEMO_TOKENS[who] }}>
      <App mock={false} />
    </SessionProvider>
  </MemoryRouter>);
  return { openSession, request };
}

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

it.each([
  ['community', 'Install Frigate'],
  ['blocked', 'Frigate installation is blocked'],
] as const)('shows the Market path for a missing %s Frigate without a camera feed', async (tier, title) => {
  const { openSession } = mount({ ...FRIGATE, tier });
  expect(await screen.findByText(title)).toBeInTheDocument();
  expect(screen.getByRole('link', { name: 'View Frigate in Market' })).toHaveAttribute('href', '/market/frigate');
  expect(screen.queryByRole('button', { name: 'Open Frigate live view' })).toBeNull();
  expect(openSession).not.toHaveBeenCalled();
});

it('opens installed Frigate on the secure app host after the gateway prepares the app session', async () => {
  const { openSession } = mount({ ...FRIGATE, status: 'installed', installed: true }, 'adult-demo');
  const tab = { opener: window, location: { href: 'about:blank' }, close: vi.fn() };
  const popup = vi.spyOn(window, 'open').mockReturnValue(tab as unknown as Window);
  await userEvent.setup().click(await screen.findByRole('button', { name: 'Open Frigate live view' }));
  await waitFor(() => expect(tab.location.href).toBe('https://frigate.hub.local/'));
  expect(popup).toHaveBeenCalledWith('about:blank', '_blank');
  expect(openSession).toHaveBeenCalledTimes(1);
  expect(tab.opener).toBeNull();
});

it('offers no unauthenticated upstream and does not show engine state to a teen', async () => {
  const { request } = mount({ ...FRIGATE, status: 'installed', installed: true, web_port: 5000 }, 'teen-demo');
  expect(await screen.findByText('Cameras is available to owners and adults.')).toBeInTheDocument();
  expect(screen.queryByText(/Frigate/)).toBeNull();
  // The shell reads the person's own desktop choice; nothing about the cameras is read for a teen.
  expect((request.mock.calls as unknown as [string][]).filter(([url]) => new URL(String(url), 'http://hub.test').pathname !== '/v1/me/spaces')).toEqual([]);
});

it('refuses a catalog route on an unauthenticated port even for an owner', async () => {
  const { openSession } = mount({ ...FRIGATE, status: 'installed', installed: true, web_port: 5000 });
  expect(await screen.findByText('The authenticated Frigate portal is unavailable on this hub.')).toBeInTheDocument();
  expect(openSession).not.toHaveBeenCalled();
  expect(screen.queryByRole('button', { name: 'Open Frigate live view' })).toBeNull();
});
