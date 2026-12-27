// SPDX-License-Identifier: Apache-2.0
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { afterEach, expect, it, vi } from 'vitest';
import { App } from '../App';
import { DEMO_TOKENS } from '../api/fixtures';
import { MockApi } from '../api/mock';
import { SessionProvider } from '../session';
import { withClassicDesktop } from '../test/spacesHub';

const rule = { id: 'rule_1', revision: 1, name: 'Nightly backup check', enabled: true, trigger: { schedule: { cron: '0 3 * * *', tz: 'box' } }, actions: [{ type: 'app.restart', params: { app_id: 'whoami' } }], last_fired_at: '2026-11-19T03:00:00Z', breaker: null, failures: 0 };
const data: Record<string, unknown> = {
  '/v1/automation/state': { paused: false, changed_by: null, changed_at: '2026-11-01T00:00:00Z', reason: null },
  '/v1/automation/rules': [rule],
  '/v1/automation/schedules': [{ rule_id: 'rule_1', name: rule.name, enabled: true, cron: '0 3 * * *', tz: 'box', next_fire_at: '2026-11-20T03:00:00Z', next_match_at: '2026-11-20T03:00:00Z' }],
  '/v1/automation/runs': [{ id: 'run_1', rule_id: 'rule_1', revision: 1, fired_at: '2026-11-19T03:00:00Z', action_ids: [], outcome: 'filed' }],
};
function response(value: unknown, status = 200) { return new Response(JSON.stringify(value), { status, headers: { 'content-type': 'application/json' } }); }
function mount(override?: (path: string, init?: RequestInit) => Response, token = 'owner-demo') {
  const methods: string[] = [];
  const fetch = vi.fn(async (url: string | URL | Request, init?: RequestInit) => {
    methods.push(init?.method ?? 'GET');
    const path = new URL(String(url)).pathname;
    return override ? override(path, init) : response(data[path]);
  });
  vi.stubGlobal('fetch', withClassicDesktop(fetch));
  window.sessionStorage.setItem('onemind.token', token);
  render(<MemoryRouter initialEntries={['/automation']}><SessionProvider deps={{ mock: false, makeApi: () => new MockApi(token), knownPrincipal: () => DEMO_TOKENS[token] }}><App mock={false} /></SessionProvider></MemoryRouter>);
  return { fetch, methods };
}
afterEach(() => vi.unstubAllGlobals());

it('shows real rules, schedule, runs and kill switch, with no writes on view', async () => {
  const { fetch, methods } = mount();
  expect(await screen.findByRole('heading', { level: 1, name: 'Automation' })).toBeInTheDocument();
  expect(await screen.findByText('Nightly backup check')).toBeInTheDocument();
  expect(screen.getByText('On a schedule (0 3 * * *, box)')).toBeInTheDocument();
  expect(await screen.findByText(/^Automation is running\. Anything a rule files still needs approval unless you set a/)).toBeInTheDocument();
  expect(screen.getByRole('link', { name: 'standing approval' })).toHaveAttribute('href', '/settings/standing-approvals');
  expect(await screen.findByText(/Nightly backup check · 2026-11-19T03:00:00Z · filed/)).toBeInTheDocument();
  expect(await screen.findByRole('button', { name: 'Add rule' })).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Enable rule' })).not.toBeInTheDocument();
  expect(fetch.mock.calls.every(([url]) => { const p = new URL(String(url)).pathname; return p.startsWith('/v1/automation') || p === '/v1/windows' || p === '/v1/me/spaces'; })).toBe(true);
  expect(methods.every((m) => m === 'GET')).toBe(true);
});

it('says plainly when automation is paused', async () => {
  mount((path) => response(path === '/v1/automation/state' ? { paused: true, reason: 'away', changed_at: 'x', changed_by: null } : data[path]));
  expect(await screen.findByText(/All automation is paused/)).toHaveTextContent('Reason: away');
});

it('keeps a non-owner’s rules view read-only', async () => {
  mount(undefined, 'adult-demo');
  await screen.findByText('Nightly backup check');
  expect(screen.queryByRole('button', { name: /add rule|edit nightly|dry run|disable rule/i })).not.toBeInTheDocument();
});

it('keeps the last data and labels it stale when a refresh fails', async () => {
  let reads = 0;
  mount((path) => path === '/v1/automation/rules' && ++reads > 1 ? response({ error: 'unavailable', message: 'down' }, 503) : response(data[path]));
  expect(await screen.findByText('Nightly backup check')).toBeInTheDocument();
  await userEvent.setup().click(screen.getByRole('button', { name: 'Refresh automation' }));
  await waitFor(() => expect(screen.getByText(/previously fetched automation data/)).toBeInTheDocument());
  expect(screen.getByText('Nightly backup check')).toBeInTheDocument();
});

it('handles a malformed list without crashing', async () => {
  mount((path) => response(path === '/v1/automation/rules' ? {} : data[path]));
  expect(await screen.findByText(/invalid automation list/)).toBeInTheDocument();
  expect(screen.getByRole('heading', { level: 1, name: 'Automation' })).toBeInTheDocument();
});

it('creates an event rule with typed conditions, previews approvals, and only then enables it', async () => {
  const writes: Array<{ path: string; body: unknown }> = [];
  const rulePath = '/v1/automation/rules/rule_2';
  let saved: Record<string, unknown> | undefined;
  mount((path, init) => {
    const method = init?.method ?? 'GET';
    if (path === '/v1/apps') return response([{ id: 'whoami', name: 'Who Am I' }]);
    if (path === '/v1/automation/rules' && method === 'GET') return response(saved ? [saved] : []);
    if (method !== 'GET') writes.push({ path, body: init?.body ? JSON.parse(String(init.body)) : undefined });
    if (path === '/v1/automation/rules' && method === 'POST') {
      saved = { ...(writes.at(-1)?.body as object), id: 'rule_2', revision: 1, enabled: false };
      return response(saved, 201);
    }
    if (path === `${rulePath}/dry-run`) return response({
      rule_id: 'rule_2', revision: 1, would_request: [{ type: 'app.restart', at: '2026-11-20T03:00:00Z', params: { app_id: 'whoami' }, verdict: 'needs_approval' }], skipped: [],
    });
    if (path === rulePath) return response(saved);
    if (path === `${rulePath}/enable` || path === `${rulePath}/disable`) {
      saved = { ...saved, enabled: path.endsWith('/enable') };
      return response(saved);
    }
    return response(data[path]);
  });
  const user = userEvent.setup();
  await user.click(await screen.findByRole('button', { name: 'Add rule' }));
  const form = within(await screen.findByRole('dialog', { name: 'New automation rule' }));
  await user.type(form.getByRole('textbox', { name: 'Rule name' }), 'Restart an unhealthy app');
  await user.selectOptions(form.getByRole('combobox', { name: 'Trigger type' }), 'event');
  await user.type(form.getByRole('textbox', { name: 'Event type' }), 'app.unhealthy');
  await user.click(form.getByRole('button', { name: 'Add condition' }));
  await user.type(form.getByLabelText('Event field'), 'data.passes');
  await user.selectOptions(form.getByRole('combobox', { name: 'Equals' }), 'false');
  await user.type(form.getByLabelText('App ID'), 'whoami');
  await user.click(form.getByRole('button', { name: 'Save rule' }));
  await screen.findByText('Restart an unhealthy app');
  expect(writes).toEqual([{ path: '/v1/automation/rules', body: {
    name: 'Restart an unhealthy app', trigger: { event: { type: 'app.unhealthy', where: { 'data.passes': false } } },
    actions: [{ type: 'app.restart', params: { app_id: 'whoami' } }],
  } }]);
  expect(screen.getByText('Off')).toBeInTheDocument();

  await user.click(screen.getByRole('button', { name: 'Dry run' }));
  const dryRun = within(screen.getByRole('dialog', { name: 'Dry run Restart an unhealthy app' }));
  expect(dryRun.queryByRole('button', { name: 'Enable rule' })).not.toBeInTheDocument();
  await user.click(dryRun.getByRole('button', { name: 'Run preview' }));
  expect(await dryRun.findByText(/app.restart · whoami .*Needs approval/)).toBeInTheDocument();
  await user.click(dryRun.getByRole('button', { name: 'Enable rule' }));
  await user.click(await screen.findByRole('button', { name: 'Disable rule' }));
  await waitFor(() => expect(screen.getByText('Off')).toBeInTheDocument());
  expect(writes.map(write => write.path)).toEqual([
    '/v1/automation/rules', `${rulePath}/dry-run`, `${rulePath}/enable`, `${rulePath}/disable`,
  ]);
});

it('edits a saved schedule and retains the draft when the gateway refuses the update', async () => {
  let patch: unknown;
  mount((path, init) => {
    if (path === '/v1/apps') return response([]);
    if (path === '/v1/automation/rules/rule_1') {
      if (init?.method !== 'PATCH') return response(rule);
      patch = JSON.parse(String(init.body));
      return response({ error: 'conflict', message: 'Choose a valid schedule.' }, 422);
    }
    return response(data[path]);
  });
  const user = userEvent.setup();
  await user.click(await screen.findByRole('button', { name: 'Edit Nightly backup check' }));
  const form = within(screen.getByRole('dialog', { name: 'Edit Nightly backup check' }));
  const cron = form.getByRole('textbox', { name: 'Cron schedule' });
  expect(cron).toHaveValue('0 3 * * *');
  await user.clear(cron);
  await user.type(cron, 'not a schedule');
  await user.click(form.getByRole('button', { name: 'Save rule' }));
  expect(await form.findByRole('alert')).toHaveTextContent('Choose a valid schedule.');
  expect(cron).toHaveValue('not a schedule');
  expect(patch).toMatchObject({ trigger: { schedule: { cron: 'not a schedule', tz: 'box' } } });
});

it('lets an owner pause all automation with a reason and resume it', async () => {
  let paused = false;
  const sent: Array<[string, unknown]> = [];
  mount((path, init) => {
    if (init?.method === 'POST' && (path === '/v1/automation/pause' || path === '/v1/automation/resume')) {
      paused = path === '/v1/automation/pause';
      sent.push([path, JSON.parse(String(init.body ?? '{}'))]);
      return response({ paused });
    }
    return response(path === '/v1/automation/state' ? { paused, reason: paused ? 'away' : null, changed_at: 'x', changed_by: null } : data[path]);
  });
  const user = userEvent.setup();
  await user.type(await screen.findByLabelText(/Reason/), 'away');
  await user.click(screen.getByRole('button', { name: 'Pause all automation' }));
  expect(await screen.findByText(/All automation is paused/)).toBeInTheDocument();
  await user.click(screen.getByRole('button', { name: 'Resume automation' }));
  expect(await screen.findByText(/^Automation is running\./)).toBeInTheDocument();
  expect(sent).toEqual([['/v1/automation/pause', { reason: 'away' }], ['/v1/automation/resume', {}]]);
});

it('deletes a rule only after the owner confirms', async () => {
  let gone = false;
  const deletes: string[] = [];
  mount((path, init) => {
    if (init?.method === 'DELETE') { deletes.push(path); gone = true; return new Response(null, { status: 204 }); }
    return response(path === '/v1/automation/rules' && gone ? [] : data[path]);
  });
  const user = userEvent.setup();
  await user.click(await screen.findByRole('button', { name: 'Delete Nightly backup check' }));
  expect(deletes).toEqual([]);
  await user.click(within(await screen.findByRole('alertdialog')).getByRole('button', { name: 'Delete rule' }));
  await waitFor(() => expect(deletes).toEqual(['/v1/automation/rules/rule_1']));
  expect(await screen.findByText('No automation rules yet.')).toBeInTheDocument();
});
