// SPDX-License-Identifier: Apache-2.0
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter, Route, Routes, useLocation } from 'react-router';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, it, vi } from 'vitest';
import { App } from '../../App';
import { DEMO_TOKENS } from '../../api/fixtures';
import { MockApi } from '../../api/mock';
import { SessionProvider } from '../../session';
import { renderApp } from '../../test/helpers';
import { SpacesInfoContext } from '../spacesInfo';

function shortcut() {
  // macOS can report a non-breaking space. The shortcut uses the physical key code.
  fireEvent.keyDown(document.body, { key: '\u00a0', code: 'Space', altKey: true });
}

async function enablePreview(user: ReturnType<typeof userEvent.setup>) {
  await user.click(await screen.findByRole('checkbox', { name: 'Spaces (preview)' }));
  await user.click(screen.getByRole('button', { name: 'Close Settings' }));
}

async function ask() {
  shortcut();
  const dialog = await screen.findByRole('dialog', { name: 'Ask' });
  const field = within(dialog).getByRole('searchbox', { name: 'Ask Legacy or open anything' });
  expect(field).toHaveFocus();
  return { dialog, field };
}

afterEach(() => vi.unstubAllGlobals());

it('keeps preview routes and the keyboard shortcut disabled by default', async () => {
  renderApp({ token: 'owner-demo', route: '/legacy' });
  expect(await screen.findByRole('heading', { name: /^Good/ })).toBeVisible();
  expect(screen.queryByRole('region', { name: 'Legacy' })).not.toBeInTheDocument();
  shortcut();
  expect(screen.queryByRole('dialog', { name: 'Ask' })).not.toBeInTheDocument();
});

it('opens a named app from Ask and leaves an unrecognized request in the bar', async () => {
  const user = userEvent.setup();
  const { getApi } = renderApp({ token: 'owner-demo', route: '/settings/desktop' });
  await enablePreview(user);
  const { dialog, field } = await ask();
  expect(dialog).toHaveTextContent('Legacy sees: Desktop, panels none');
  const actionsBefore = await getApi().actions();
  await user.type(field, 'Open the greenhouse vents{Enter}');
  expect(within(dialog).getByRole('status')).toHaveTextContent('Legacy is not connected yet');
  expect(await getApi().actions()).toEqual(actionsBefore);
  await user.clear(field);
  await user.type(field, 'Switch to Work{Enter}');
  expect(within(dialog).getByRole('status')).toHaveTextContent('Spaces is not connected yet');
  await user.clear(field);
  await user.type(field, 'Open Market{Enter}');
  expect(await screen.findByRole('region', { name: 'Market' })).toBeVisible();
  expect(screen.queryByRole('dialog', { name: 'Ask' })).not.toBeInTheDocument();
  await ask();
  await user.keyboard('{Escape}');
  expect(screen.getByRole('region', { name: 'Market' })).toBeVisible();
});

it('hands conversational Ask input to Legacy and shows current discovery', async () => {
  const user = userEvent.setup();
  const requests: { path: string; method?: string }[] = [];
  vi.stubGlobal('fetch', vi.fn(async (url: string, options?: RequestInit) => {
    const path = new URL(String(url), window.location.origin).pathname;
    requests.push({ path, method: options?.method });
    if (path === '/v1/agents/discovered') {
      return Response.json({ connection: 'live', agents: [{
        id: 'agent:fixture-agent', state: 'asks_to_join', signal: 'heartbeat',
        registration: 'a'.repeat(64), scopes: [], credential_issued: false, tools_ready: false,
        first_seen: '2026-12-01T22:00:00Z', last_seen: '2026-12-01T22:00:00Z',
      }] });
    }
    if (path === '/v1/stop' || path === '/v1/sites') return Response.json([]);
    return Response.json({}, { status: 404 });
  }));
  const { getApi } = renderApp({ token: 'owner-demo', mock: false, route: '/settings/desktop' });
  await enablePreview(user);
  const { field } = await ask();
  await user.type(field, 'What needs me?{Enter}');
  const legacy = within(await screen.findByRole('region', { name: 'Legacy' }));
  expect(await legacy.findByDisplayValue('What needs me?')).toBeVisible();
  expect(requests.some(request => request.path === '/v1/legacy/turns')).toBe(false);
  const actionsBefore = await getApi().actions();
  await user.click(legacy.getByRole('tab', { name: 'Agents' }));
  expect(await legacy.findByText('fixture-agent')).toBeVisible();
  expect(requests).toContainEqual({ path: '/v1/agents/discovered', method: 'GET' });
  await waitFor(async () => expect(await getApi().actions()).toEqual(actionsBefore));
});

function TargetSpace() {
  return <p>Selected: {new URLSearchParams(useLocation().search).get('show')}</p>;
}

it('shows the current Space and panel names and switches by the Space’s displayed name', async () => {
  const user = userEvent.setup();
  const context = { name: 'Home', panels: ['Files', 'OneMap'], spaces: [{ id: 'lab', name: 'The Lab' }] };
  window.sessionStorage.setItem('onemind.token', 'owner-demo');
  render(<MemoryRouter initialEntries={['/settings/desktop']}>
    <Routes>
      <Route path="/spaces" element={<TargetSpace />} />
      <Route path="*" element={<SpacesInfoContext.Provider value={context}>
        <SessionProvider deps={{ mock: true, makeApi: token => new MockApi(token), knownPrincipal: token => DEMO_TOKENS[token] }}>
          <App mock />
        </SessionProvider>
      </SpacesInfoContext.Provider>} />
    </Routes>
  </MemoryRouter>);
  await enablePreview(user);
  const { dialog, field } = await ask();
  expect(dialog).toHaveTextContent('Legacy sees: Home, panels Files, OneMap');
  await user.type(field, 'Go to The Lab{Enter}');
  expect(await screen.findByText('Selected: lab')).toBeVisible();
});
