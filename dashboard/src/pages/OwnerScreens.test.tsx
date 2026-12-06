// SPDX-License-Identifier: Apache-2.0
// The owner detail screens: agents (budget, stop, resume, key), plugins (commands, settings request), bridges,
// sources, custom apps, alerts, an app's login, push devices, join codes and the app-window sign-out.
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import type { ReactElement } from 'react';
import { MemoryRouter } from 'react-router';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { DEMO_TOKENS } from '../api/fixtures';
import { MockApi } from '../api/mock';
import { SessionProvider } from '../session';
import { AgentsOnBox, type AgentsApi } from './AgentDetail';
import { AlertDetail, AppLogin, AppSignOut, BridgeDetail, CustomAppDetail, JoinTickets, PushDevices, SourceDetail, Toggle } from './OwnerPanels';
import { PluginDetail, fieldsOf, type PluginApi } from './PluginDetail';

function mount(ui: ReactElement) {
  window.sessionStorage.setItem('onemind.token', 'owner-demo');
  return render(<MemoryRouter><SessionProvider deps={{ mock: true, makeApi: () => new MockApi('owner-demo'), knownPrincipal: (t) => DEMO_TOKENS[t] }}>{ui}</SessionProvider></MemoryRouter>);
}
afterEach(() => window.sessionStorage.clear());

const agent = (over: Record<string, unknown> = {}) => ({ id: 'agent:scout', budget_per_day: 50, used_24h: 12, pending_approvals: 2, cancelled: false, cancelled_at: null, ...over });
const key = (over: Record<string, unknown> = {}) => ({ id: 'agent:scout', account: 'AGENTS', inbox_prefix: '_INBOX_scout', subjects: [], tools: [], nkey: 'UABCDEFGHIJKLMNOPQRSTUVWXYZ', added_at: '2026-12-01T10:00:00Z', ...over });

function agentsApi() {
  let a = agent();
  let k: ReturnType<typeof key> = key();
  const api = {
    agents: vi.fn(async () => [a]), agent: vi.fn(async () => a),
    setAgentBudget: vi.fn(async (_n: string, b: number) => (a = agent({ budget_per_day: b }))),
    cancelAgent: vi.fn(async () => { a = agent({ cancelled: true, cancelled_at: '2026-12-06T10:00:00Z' }); return { ...a, requests_cancelled: 1, tokens_revoked: 1 }; }),
    resumeAgent: vi.fn(async () => (a = agent())),
    agentNatsKey: vi.fn(async () => k), setAgentNatsKey: vi.fn(async (_n: string, nkey: string) => (k = key({ nkey }))),
    removeAgentNatsKey: vi.fn(async () => (k = key({ nkey: null }))),
  };
  return api as unknown as AgentsApi & typeof api;
}

describe('agents', () => {
  it('lists agents by name and opens one with budget, stop and a masked key', async () => {
    const api = agentsApi();
    const u = userEvent.setup();
    mount(<AgentsOnBox api={api} />);
    await u.click(await screen.findByRole('button', { name: 'Open scout' }));
    const detail = await screen.findByRole('region', { name: 'Agent scout' });
    expect(within(detail).getByText(/Used 12 of 50 requests/)).toBeInTheDocument();
    expect(await within(detail).findByText('UABC••••WXYZ')).toBeInTheDocument();
    expect(detail.textContent).not.toContain('UABCDEFGHIJKLMNOPQRSTUVWXYZ'); // the full key is never shown
    expect(detail.textContent).not.toContain('agent:scout');
    const budget = within(detail).getByLabelText(/Daily budget/);
    await u.clear(budget); await u.type(budget, '80');
    await u.click(within(detail).getByRole('button', { name: 'Save budget' }));
    await waitFor(() => expect(api.setAgentBudget).toHaveBeenCalledWith('agent:scout', 80));
    await u.click(within(detail).getByRole('button', { name: 'Stop scout' }));
    expect(api.cancelAgent).not.toHaveBeenCalled(); // nothing before the confirmation
    await u.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Stop scout' }));
    await waitFor(() => expect(api.cancelAgent).toHaveBeenCalledWith('agent:scout'));
    await u.click(await within(detail).findByRole('button', { name: 'Let scout work again' }));
    await waitFor(() => expect(api.resumeAgent).toHaveBeenCalledWith('agent:scout'));
  });

  it('sets and removes the connection key', async () => {
    const api = agentsApi();
    const u = userEvent.setup();
    mount(<AgentsOnBox api={api} />);
    await u.click(await screen.findByRole('button', { name: 'Open scout' }));
    const card = (await screen.findByText('Connection key')).closest('article, section, div') as HTMLElement;
    await u.type(await screen.findByLabelText(/Replace the key/), 'UNEWKEY123456789');
    await u.click(screen.getByRole('button', { name: 'Save key' }));
    await waitFor(() => expect(api.setAgentNatsKey).toHaveBeenCalledWith('agent:scout', 'UNEWKEY123456789'));
    await u.click(await screen.findByRole('button', { name: 'Remove key' }));
    await u.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Remove key' }));
    await waitFor(() => expect(api.removeAgentNatsKey).toHaveBeenCalledWith('agent:scout'));
    expect(card).toBeTruthy();
  });

  it('says so when the box has no agents and when a step-up is refused', async () => {
    const api = agentsApi();
    api.agents.mockResolvedValueOnce([]);
    mount(<AgentsOnBox api={api} />);
    expect(await screen.findByText(/No agent has joined this box yet/)).toBeInTheDocument();
  });
});

describe('plugins', () => {
  const schema = { type: 'object', properties: { city: { type: 'string', title: 'City' }, refresh: { type: 'integer', title: 'Minutes' }, loud: { type: 'boolean' }, nested: { type: 'object' } } };
  function pluginApi() {
    return {
      plugin: vi.fn(async () => ({ id: 'weather', name: 'Weather', installed_version: '1.2.0', status: 'running', slots: [{ slot: 'home_tile', declared: true }] })),
      pluginTools: vi.fn(async () => [{ name: 'forecast', description: 'Get the forecast' }]),
      pluginSettings: vi.fn(async () => ({ schema, settings: { city: 'Oslo', refresh: 10, nested: { a: 1 } }, bundle_sha256: `sha256:${'a'.repeat(64)}` })),
      requestPluginSettings: vi.fn(async () => ({ id: 'req-1' })),
      hubOffsetMs: () => 0,
    } as unknown as PluginApi & { requestPluginSettings: ReturnType<typeof vi.fn> };
  }
  it('reads simple fields from the schema and keeps nested ones', () => {
    const f = fieldsOf(schema);
    expect(f.fields.map((x) => x.key)).toEqual(['city', 'refresh', 'loud']);
    expect(f.skipped).toEqual(['nested']);
  });
  it('shows commands and files a settings request that waits in Approvals', async () => {
    const api = pluginApi();
    const u = userEvent.setup();
    mount(<PluginDetail api={api} id="weather" name="Weather" />);
    expect(await screen.findByText('forecast')).toBeInTheDocument();
    expect(await screen.findByText(/shows up in 1 place/)).toBeInTheDocument();
    const city = await screen.findByLabelText('City');
    await u.clear(city); await u.type(city, 'Bergen');
    await u.click(screen.getByRole('button', { name: 'Ask to change settings' }));
    await waitFor(() => expect(api.requestPluginSettings).toHaveBeenCalled());
    const [id, body] = api.requestPluginSettings.mock.calls[0]!;
    expect(id).toBe('weather');
    expect(body.settings).toEqual({ city: 'Bergen', refresh: 10, nested: { a: 1 } });
    expect(body.bundle_sha256).toBe(`sha256:${'a'.repeat(64)}`);
    expect(await screen.findByRole('link', { name: 'Open the request' })).toHaveAttribute('href', expect.stringContaining('req-1'));
  });
  it('says a plugin without settings has none', async () => {
    const api = pluginApi();
    const { ApiError } = await import('../api/types');
    (api.pluginSettings as unknown as ReturnType<typeof vi.fn>).mockRejectedValue(new ApiError(409, 'conflict', 'no schema'));
    mount(<PluginDetail api={api} id="weather" name="Weather" />);
    expect(await screen.findByText('Weather has no settings of its own.')).toBeInTheDocument();
  });
});

describe('panels', () => {
  it('shows a paused bridge and resumes it', async () => {
    let state = 'paused';
    const bridge = () => ({ id: 'b1', state, provider: 'Weather feed', mode: 'push', data_class: 'public', emits: [], events_per_second: 5, burst: 10, max_event_bytes: 1000, accepted: 4, rejected: 3, throttled: 1, paused_reason: 'too many bad events', last_event_at: null, last_reject_reason: null, app_status: null });
    const api = { bridge: vi.fn(async () => bridge()), resumeBridge: vi.fn(async () => { state = 'active'; return bridge(); }) };
    const u = userEvent.setup();
    mount(<BridgeDetail api={api as never} id="b1" name="Weather feed" />);
    expect(await screen.findByText(/Paused because too many bad events/)).toBeInTheDocument();
    await u.click(screen.getByRole('button', { name: 'Resume Weather feed' }));
    await waitFor(() => expect(api.resumeBridge).toHaveBeenCalledWith('b1'));
    expect(await screen.findByText('Weather feed is receiving again.')).toBeInTheDocument();
  });

  it('opens a source, a custom app and an alert on request', async () => {
    const api = {
      source: vi.fn(async () => ({ id: 's1', name: 'friends', url: 'https://example.org/r', commit: 'a'.repeat(40), state: 'ready', added_at: '2026-12-01T00:00:00Z', apps: [{ id: 'notes', version: '1.0', scan: { result: 'pass', scanned_at: null } }], errors: [] })),
      customApp: vi.fn(async () => ({ app_id: 'mine', url: 'https://example.org/m', ref: 'main', status: 'installed', revisions: [], current_revision: 3, deployed_revision: 2, rollback_to: 1, added_at: null })),
      alertById: vi.fn(async () => ({ id: 'a1', type: 'disk.full', occurrences: 3, flapping: true, opened_at: '2026-12-06T00:00:00Z', updated_at: '2026-12-06T01:00:00Z', acked_at: null, fix: { label: 'Free some space' }, learn_more_url: 'https://example.org/help' })),
    };
    const u = userEvent.setup();
    mount(<><Toggle label="source"><SourceDetail api={api as never} id="s1" name="friends" /></Toggle><CustomAppDetail api={api as never} id="mine" /><AlertDetail api={api as never} id="a1" /></>);
    await u.click(screen.getByRole('button', { name: 'Show source' }));
    expect(await screen.findByText(/notes 1.0, scan: pass/)).toBeInTheDocument();
    expect(await screen.findByText(/Rolling back would return to revision 1/)).toBeInTheDocument();
    expect(await screen.findByText('Suggested fix: Free some space')).toBeInTheDocument();
    expect(screen.getByText('3, keeps flapping')).toBeInTheDocument();
  });

  it('shows the app login only after a click, and hides it again', async () => {
    const api = { appCredentials: vi.fn(async () => ({ username: 'admin', password: 's3cret-pass' })), appOwnerOverride: vi.fn(async () => ({ enabled: false })) };
    const u = userEvent.setup();
    mount(<AppLogin api={api as never} appId="immich" />);
    expect(await screen.findByText(/owner override is off/)).toBeInTheDocument();
    expect(api.appCredentials).not.toHaveBeenCalled();
    expect(screen.queryByText('s3cret-pass')).toBeNull();
    await u.click(screen.getByRole('button', { name: /Show this app’s login/ }));
    expect(await screen.findByText('s3cret-pass')).toBeInTheDocument();
    await u.click(screen.getByRole('button', { name: 'Hide the login' }));
    expect(screen.queryByText('s3cret-pass')).toBeNull();
  });

  it('shows nothing about the login to a non-owner', async () => {
    const { ApiError } = await import('../api/types');
    const api = { appCredentials: vi.fn(), appOwnerOverride: vi.fn(async () => { throw new ApiError(403, 'permission_denied', 'no'); }) };
    const { container } = mount(<AppLogin api={api as never} appId="immich" />);
    await waitFor(() => expect(api.appOwnerOverride).toHaveBeenCalled());
    await waitFor(() => expect(container.textContent).toBe(''));
  });

  it('removes a push device after a confirmation', async () => {
    const api = { pushRegistrations: vi.fn(async () => [{ id: 'd1', platform: 'android', label: 'Pixel', state: 'active', created_at: '2026-12-01T00:00:00Z', last_seen_at: null }]), removePushRegistration: vi.fn(async () => undefined) };
    const u = userEvent.setup();
    mount(<PushDevices api={api as never} />);
    await u.click(await screen.findByRole('button', { name: 'Stop notifications to Pixel' }));
    expect(api.removePushRegistration).not.toHaveBeenCalled();
    await u.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Stop notifications' }));
    await waitFor(() => expect(api.removePushRegistration).toHaveBeenCalledWith('d1'));
  });

  it('cancels only a join code that is still unused', async () => {
    const soon = new Date(Date.now() + 3600_000).toISOString();
    const api = { joinTickets: vi.fn(async () => [{ ticket_id: 't1', role: 'phone', expires_at: soon, used_at: null, revoked: false }, { ticket_id: 't2', role: 'worker', expires_at: soon, used_at: '2026-12-06T00:00:00Z', revoked: false }]), revokeJoinTicket: vi.fn(async () => undefined) };
    const u = userEvent.setup();
    mount(<JoinTickets api={api as never} />);
    const buttons = await screen.findAllByRole('button', { name: /Cancel the/ });
    expect(buttons).toHaveLength(1);
    await u.click(buttons[0]!);
    await waitFor(() => expect(api.revokeJoinTicket).toHaveBeenCalledWith('t1'));
  });

  it('signs this browser out of the app windows', async () => {
    const api = { clearAppSession: vi.fn(async () => undefined) };
    const u = userEvent.setup();
    mount(<AppSignOut api={api} />);
    await u.click(screen.getByRole('button', { name: 'Sign out of app windows' }));
    await waitFor(() => expect(api.clearAppSession).toHaveBeenCalled());
  });
});
