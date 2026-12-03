// SPDX-License-Identifier: Apache-2.0
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { ToastProvider } from '@onemind/ui';
import { MemoryRouter } from 'react-router';
import { MockApi } from '../../api/mock';
import { SessionProvider } from '../../session';
import definition from '../../screens/studio/screen';

async function mount({ role = 'owner', blocked = false }: { role?: 'owner' | 'adult'; blocked?: boolean } = {}) {
  const fake = vi.fn(async (input: string, init?: RequestInit) => {
    const p = new URL(input).pathname;
    if (p === '/v1/studio/templates') return Response.json({
      templates: [{ id: 'private-web', name: 'Private web service', description: 'A bundled service', image: 'example.test/web@sha256:digest' }],
    });
    if (p === '/v1/studio/plan' && init?.method === 'POST') return Response.json({
      revision: 1, app_id: 'my-website', verdict: blocked ? 'blocked' : 'ready', action_type: blocked ? null : 'app.install',
      scan: { result: blocked ? 'fail' : 'pass' }, problems: blocked ? ['Image scanner unavailable'] : [],
    });
    return new Response('{}', { status: 404 });
  });
  vi.stubGlobal('fetch', fake);
  window.sessionStorage.setItem('onemind.token', 'owner-demo');
  const { default: Studio } = await definition.load();
  render(<MemoryRouter initialEntries={[definition.path]}>
    <SessionProvider deps={{ mock: false, makeApi: () => new MockApi('owner-demo'), knownPrincipal: () => ({ id: 'test-user', kind: 'person', role }) }}>
      <ToastProvider><Studio /></ToastProvider>
    </SessionProvider>
  </MemoryRouter>);
  return fake;
}

afterEach(() => vi.unstubAllGlobals());

it.each([false, true])('shows approval only after a passing scan (blocked=%s)', async (blocked) => {
  const fetch = await mount({ blocked });
  const user = userEvent.setup();
  await user.type(await screen.findByLabelText('App ID'), 'my-website');
  await user.type(screen.getByLabelText('App name'), 'My website');
  await user.click(screen.getByRole('button', { name: 'Check template' }));
  const post = fetch.mock.calls.find(([, opts]) => opts?.method === 'POST');
  expect(post?.[0]).toContain('/v1/studio/plan');
  expect(JSON.parse(String(post?.[1]?.body))).toEqual({ template: 'private-web', app_id: 'my-website', name: 'My website' });
  if (blocked) {
    expect(await screen.findByText('Image scanner unavailable')).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Request installation' })).toBeNull();
  } else {
    expect(await screen.findByRole('link', { name: 'Request installation' })).toHaveAttribute('href', '/market/my-website');
  }
  expect(fetch.mock.calls.some(([url]) => new URL(url).pathname === '/v1/actions')).toBe(false);
});

it('shows the template but gives an adult no planning form', async () => {
  await mount({ role: 'adult' });
  expect(await screen.findByRole('heading', { name: 'Private web service' })).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Check template' })).toBeNull();
});
