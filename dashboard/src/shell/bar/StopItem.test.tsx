// SPDX-License-Identifier: Apache-2.0
// The STOP panel against a made-up hub: what it sends, and that it never says more than the hub confirmed.
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { afterEach, expect, it, vi } from 'vitest';
import { seriousViolations } from '../../test/helpers';
import { forgetStopScopes } from '../stop/namedStops';
import { StopProvider } from '../stop/StopControls';
import { BarProvider } from './barItem';
import { StopItem } from './StopItem';

vi.mock('../../session', () => { const signOut = vi.fn(); return { useSignedIn: () => ({ token: 't', signOut, mock: false }), useSession: () => ({ signOut }) }; });
afterEach(() => { vi.unstubAllGlobals(); forgetStopScopes(); });

interface Sent { call: string; body?: Record<string, unknown>; key: string | null }
interface Row { id: string; scope: { kind: string; id: string | null }; level: string; duration: string; active: boolean; created_at: string; expires_at: string | null; resumed_at: null; targets: { kind: string; id: string; status: string; detail: string }[] }
const target = (kind: string, id: string, ok = true) => ({ kind, id, status: ok ? 'confirmed' : 'unconfirmed', detail: 'said by the hub' });

function hub(start: Partial<{ stops: Row[]; down: boolean; scopes: string[] }> = {}) {
  const sent: Sent[] = [];
  const box = {
    on: false, line: true, locked: false, stops: start.stops ?? [] as Row[], down: start.down ?? false,
    /** Runs before a write is answered: throw, wait or answer something else. */
    before: undefined as undefined | ((call: string, body: Record<string, unknown> | undefined) => Promise<Response | undefined> | Response | undefined),
    targets: { apps: [target('app', 'notes')], machines: [target('machine', 'vm-1')], actions: [], agents: [target('agent', 'all'), target('nats', 'agents')], physical: [target('physical', 'all', false)] } as Record<string, Row['targets']>,
  };
  vi.stubGlobal('fetch', vi.fn(async (url: string, options?: RequestInit) => {
    const path = new URL(String(url), window.location.origin).pathname, method = options?.method ?? 'GET';
    const body = options?.body ? JSON.parse(String(options.body)) : undefined;
    if (method !== 'GET') {
      sent.push({ call: `${method} ${path}`, body, key: new Headers(options?.headers).get('Idempotency-Key') });
      const other = await box.before?.(`${method} ${path}`, body);
      if (other) return other;
    } else if (box.down) return Response.json({ error: 'unavailable', message: 'busy' }, { status: 503 });
    if (path === '/v1/agents/kill-switch') { if (method === 'PUT') box.on = body.on; return Response.json({ on: box.on, ...(method === 'PUT' ? { broker_cutoff_confirmed: box.line } : {}) }); }
    if (path === '/v1/physical/lockout') { if (method === 'PUT') box.locked = body.locked; return Response.json({ locked: box.locked }); }
    if (path === '/v1/agents') return Response.json([{ id: 'agent:cook', cancelled: false }, { id: 'agent:gardener', cancelled: false }, { id: 'agent:old', cancelled: true }]);
    if (path === '/openapi.json') return Response.json({ components: { schemas: { StopScope: { properties: { kind: { enum: start.scopes ?? ['category', 'started_by'] } } } } } });
    if (path === '/v1/apps') return Response.json([{ id: 'whoami', installed: true }, { id: 'notes', installed: true }, { id: 'absent', installed: false }]);
    if (path === '/v1/machines') return Response.json([{ name: 'guest' }, { name: 'vm-1' }]);
    if (path === '/v1/stop' && method === 'POST') {
      const row: Row = {
        id: `stop_${box.stops.length + 1}`, ...body, active: true, created_at: `2026-12-26T10:00:0${box.stops.length}Z`, resumed_at: null,
        expires_at: body.duration === 'until_resumed' ? null : new Date(Date.now() + 3_600_000).toISOString(),
        targets: body.scope.kind === 'started_by' ? [target('agent', body.scope.id)]
          : ['app', 'machine'].includes(body.scope.kind) ? [target(body.scope.kind, body.scope.id)] : box.targets[body.scope.id]!,
      };
      box.stops = [row, ...box.stops];
      return Response.json(row);
    }
    if (path === '/v1/stop') return Response.json(box.stops);
    if (path.startsWith('/v1/stop/') && method === 'DELETE') { const row = box.stops.find(one => path.endsWith(one.id))!; box.stops = box.stops.filter(one => one !== row); return Response.json({ ...row, active: false }); }
    return Response.json({ error: 'not_found', message: 'Not in the made-up hub' }, { status: 404 });
  }));
  return { sent, box };
}

async function open(owner = true) {
  const user = userEvent.setup();
  render(<MemoryRouter><StopProvider active owner={owner} showing={false}><BarProvider><StopItem /></BarProvider></StopProvider></MemoryRouter>);
  await user.click(screen.getByRole('button', { name: /^STOP/ }));
  return { user, panel: within(screen.getByRole('group', { name: 'Stop' })) };
}
type User = Awaited<ReturnType<typeof open>>;
const tick = ({ user, panel }: User, name: string) => user.click(panel.getByRole('checkbox', { name }));
const press = ({ user, panel }: User, name: string) => user.click(panel.getByRole('button', { name }));
const confirm = async (user: User['user'], name: string) => user.click(within(await screen.findByRole('alertdialog')).getByRole('button', { name }));

it('stops the selected app and virtual machine by exact scope and resumes just one hold', async () => {
  const { sent, box } = hub({ scopes: ['category', 'app', 'machine'] });
  const view = await open();
  await view.user.click(await view.panel.findByRole('button', { name: 'Names of the Apps' }));
  await view.user.click(await view.panel.findByRole('button', { name: 'Names of the Virtual machines' }));
  expect(view.panel.queryByRole('checkbox', { name: 'App absent' })).toBeNull();
  await tick(view, 'AI agents');
  await tick(view, 'App whoami');
  await tick(view, 'Virtual machine guest');
  await press(view, 'Stop App whoami and Virtual machine guest');
  await view.panel.findByRole('button', { name: 'Resume App whoami' });
  await view.panel.findByRole('button', { name: 'Resume Virtual machine guest' });
  expect(sent.map(write => write.body?.scope)).toEqual([{ kind: 'app', id: 'whoami' }, { kind: 'machine', id: 'guest' }]);
  const appHold = box.stops.find(row => row.scope.kind === 'app')!;
  await press(view, 'Resume App whoami');
  expect(sent).toHaveLength(2);
  await confirm(view.user, 'Resume App whoami');
  await waitFor(() => expect(view.panel.queryByRole('button', { name: 'Resume App whoami' })).toBeNull());
  expect(sent.at(-1)?.call).toBe(`DELETE /v1/stop/${appHold.id}`);
  expect(view.panel.getByRole('button', { name: 'Resume Virtual machine guest' })).toBeVisible();
});

it('offers only the named scope advertised by the hub', async () => {
  hub({ scopes: ['category', 'machine'] });
  const { panel } = await open();
  expect(await panel.findByRole('button', { name: 'Names of the Virtual machines' })).toBeVisible();
  expect(panel.queryByRole('button', { name: 'Names of the Apps' })).toBeNull();
  expect(panel.getByRole('checkbox', { name: 'Apps' })).toBeVisible();
});

it('stops the AI agents at once, without a question, and shows in the bar what is stopped', async () => {
  const { sent } = hub();
  const view = await open();
  const { panel } = view;
  expect(await panel.findByText('Allowed to work')).toBeVisible();
  expect(panel.getAllByRole('checkbox').map(box => [box.getAttribute('aria-label'), box.getAttribute('aria-checked')])).toEqual([
    ['Everything below', 'mixed'], ['AI agents', 'true'], ['Apps', 'false'], ['Virtual machines', 'false'], ['Things that move', 'false'], ['Waiting requests', 'false'],
  ]);
  expect(panel.getByRole('button', { name: 'Until I resume' })).toHaveAttribute('aria-pressed', 'true');
  expect(await seriousViolations()).toEqual([]);
  await press(view, 'Stop AI agents');
  expect(await panel.findByText('Stopped and confirmed by the hub.')).toBeVisible();
  expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument();
  expect(sent).toEqual([{ call: 'PUT /v1/agents/kill-switch', body: { on: true }, key: null }]);
  expect(screen.getByRole('button', { name: 'STOP. Stopped now: AI agents' })).toHaveTextContent('1 stopped');
  // Nothing is ticked now: the button is off and says why, and a press sends nothing.
  expect(panel.getByRole('button', { name: 'Stop' })).toHaveAttribute('aria-disabled', 'true');
  expect(panel.getByRole('button', { name: 'Stop' })).toHaveAccessibleDescription('Nothing is ticked. Tick what you want to stop.');
  await press(view, 'Stop');
  expect(sent).toHaveLength(1);
});

it('sends each part by itself, with a key of its own, and "Everything below" never touches sessions, tokens or the network', async () => {
  const { sent } = hub();
  const view = await open();
  await tick(view, 'Everything below');
  expect(view.panel.getByText(/Signing out other sessions, taking back tokens and cutting the network are not part of this/)).toBeVisible();
  await press(view, 'Stop everything above');
  expect(await view.panel.findByText('All 5 stopped and confirmed by the hub.')).toBeVisible();
  expect(sent.map(one => [one.call, one.body])).toEqual([
    ['PUT /v1/agents/kill-switch', { on: true }], ['PUT /v1/physical/lockout', { locked: true }],
    ...['actions', 'machines', 'apps'].map(id => ['POST /v1/stop', { scope: { kind: 'category', id }, level: 'pause', duration: 'until_resumed' }]),
  ]);
  const keys = sent.slice(2).map(one => one.key);
  expect(keys.every(Boolean) && new Set(keys).size === 3).toBe(true);
});

it('uses the scoped stop for a time, and says that apps stay off after it', async () => {
  const { sent } = hub();
  const view = await open();
  await tick(view, 'Apps'); await tick(view, 'Things that move');
  await press(view, '1 hour');
  expect(view.panel.getByText('Apps stay off after that time, until you press Resume.')).toBeVisible();
  await press(view, 'Stop AI agents, Apps and Things that move');
  // The hub never confirms a timed stop of what moves by itself, so the panel does not either.
  expect(await view.panel.findByText('2 of 3 stopped and confirmed. Not confirmed: Things that move.')).toBeVisible();
  expect(sent.map(one => [one.call, (one.body!.scope as { id: string }).id, one.body!.duration])).toEqual([['POST /v1/stop', 'agents', '1h'], ['POST /v1/stop', 'physical', '1h'], ['POST /v1/stop', 'apps', '1h']]);
});

it('says exactly what failed, and tries only that again', async () => {
  const { sent, box } = hub();
  box.targets.apps = [target('app', 'notes'), target('app', 'photos', false)];
  box.before = (call, body) => call === 'POST /v1/stop' && (body!.scope as { id: string }).id === 'machines' ? Response.json({ error: 'conflict', message: 'KubeVirt is busy' }, { status: 409 }) : undefined;
  const view = await open();
  await tick(view, 'Apps'); await tick(view, 'Virtual machines');
  await press(view, 'Stop AI agents, Apps and Virtual machines');
  expect(await view.panel.findByText('1 of 3 stopped and confirmed. Not confirmed: Apps and Virtual machines.')).toBeVisible();
  expect(view.panel.getByText('1 of 2 stopped. Not confirmed: photos.')).toBeVisible();
  expect(view.panel.getByText('Not stopped: KubeVirt is busy')).toBeVisible();
  expect(screen.getByRole('button', { name: /^STOP.*Something is not confirmed$/ })).toHaveTextContent('2 stopped, not confirmed');
  box.before = undefined;
  await press(view, 'Try again: Virtual machines');
  expect(await view.panel.findByText('2 of 3 stopped and confirmed. Not confirmed: Apps.')).toBeVisible();
  expect(sent.filter(one => one.call === 'POST /v1/stop').map(one => (one.body!.scope as { id: string }).id)).toEqual(['machines', 'apps', 'machines']);
});

it('waits for a slow hub without sending twice, and repeats with the same key when no answer came', async () => {
  const { sent, box } = hub();
  let answer = () => {};
  box.before = () => new Promise((_, reject) => { answer = () => reject(new TypeError('no answer')); });
  const view = await open();
  await tick(view, 'AI agents'); await tick(view, 'Apps');
  const button = view.panel.getByRole('button', { name: 'Stop Apps' });
  await view.user.dblClick(button);
  expect(view.panel.getByText('0 of 1 stopped and confirmed. Waiting for the hub: Apps.')).toBeVisible();
  expect(view.panel.queryByRole('checkbox', { name: 'Apps' })).not.toBeInTheDocument();
  expect(sent).toHaveLength(1);
  // The others can still be stopped meanwhile.
  expect(view.panel.getByRole('checkbox', { name: 'AI agents' })).toBeEnabled();
  answer();
  expect(await view.panel.findByText('Not confirmed: the hub did not answer.')).toBeVisible();
  box.before = undefined;
  await press(view, 'Try again: Apps');
  expect(await view.panel.findByText('Stopped and confirmed by the hub.')).toBeVisible();
  expect(sent).toHaveLength(2);
  expect(sent[1]!.key).toBe(sent[0]!.key);
});

it('can stop while the state cannot be read, and never guesses that state', async () => {
  const { sent } = hub({ down: true });
  const view = await open();
  await waitFor(() => expect(view.panel.getAllByText('Not confirmed')).toHaveLength(3));
  expect(view.panel.queryByText('Allowed to work')).not.toBeInTheDocument();
  await press(view, 'Stop AI agents');
  await waitFor(() => expect(sent.map(one => one.call)).toEqual(['PUT /v1/agents/kill-switch']));
});

it('stops one agent alone, by name', async () => {
  const { sent } = hub();
  const view = await open();
  await press(view, 'Names of the AI agents');
  const names = within(await view.panel.findByRole('group', { name: 'AI agents by name' }));
  expect(await names.findByRole('checkbox', { name: 'cook' })).toBeChecked(); // all are ticked with AI agents
  expect(names.getByText('agent:old: cancelled on the Stop page')).toBeVisible();
  await view.user.click(names.getByRole('checkbox', { name: 'gardener' }));
  expect(view.panel.getByRole('checkbox', { name: 'AI agents' })).toHaveAttribute('aria-checked', 'mixed');
  await press(view, 'Stop cook');
  expect(await names.findByText('Stopped, confirmed by the hub.')).toBeVisible();
  expect(sent.map(one => [one.call, one.body!.scope])).toEqual([['POST /v1/stop', { kind: 'started_by', id: 'agent:cook' }]]);
  expect(view.panel.getByText('Allowed to work')).toBeVisible();
});

it('resumes one, then all, after one question; a refusal is said and the stop stays', async () => {
  const { sent, box } = hub({ stops: [{ id: 'stop_all', scope: { kind: 'everything', id: null }, level: 'pause', duration: 'until_resumed', active: true, created_at: '2026-12-26T09:00:00Z', expires_at: null, resumed_at: null, targets: [target('agent', 'all')] }] });
  box.on = true; box.locked = true;
  const view = await open();
  expect(await view.panel.findByText('Locked, confirmed by the hub.')).toBeVisible();
  await press(view, 'Resume Things that move');
  expect(sent).toEqual([]);
  box.before = () => Response.json({ error: 'permission_denied', message: 'a proven key', reason: 'verification_level_unmet' }, { status: 403 });
  await confirm(view.user, 'Resume Things that move');
  expect(await view.panel.findByText(/^Not resumed: this needs your proven key/)).toBeVisible();
  expect(view.panel.getByRole('button', { name: 'Resume Things that move' })).toBeVisible();
  box.before = undefined; sent.length = 0;
  await press(view, 'Resume all');
  await confirm(view.user, 'Resume all');
  expect(await view.panel.findByText('Allowed to work')).toBeVisible();
  await waitFor(() => expect(view.panel.getByText('Allowed')).toBeVisible());
  expect(view.panel.queryByRole('button', { name: /^Resume/ })).not.toBeInTheDocument();
  expect(sent.map(one => one.call)).toEqual(['DELETE /v1/stop/stop_all', 'PUT /v1/agents/kill-switch', 'PUT /v1/physical/lockout']);
  expect(sent[1]!.body).toEqual({ on: false });
  expect(screen.getByRole('button', { name: 'STOP' })).toBeInTheDocument();
});

it('works from the keyboard alone, and Esc gives the focus back', async () => {
  const { sent } = hub();
  const { user, panel } = await open();
  await panel.findByText('Allowed to work');
  await user.keyboard('{Escape}');
  expect(screen.getByRole('button', { name: 'STOP' })).toHaveFocus();
  await user.keyboard('{Enter}');
  expect(panel.getByRole('checkbox', { name: 'Everything below' })).toHaveFocus();
  await user.keyboard('{ArrowDown} '); // AI agents off
  while (document.activeElement !== panel.getByRole('checkbox', { name: 'Waiting requests' })) await user.keyboard('{ArrowDown}');
  await user.keyboard(' ');
  const go = panel.getByRole('button', { name: 'Stop Waiting requests' });
  while (document.activeElement !== go) await user.tab();
  await user.keyboard('{Enter}');
  expect(await panel.findByText('Stopped and confirmed by the hub.')).toBeVisible();
  expect(sent.map(one => one.body!.scope)).toEqual([{ kind: 'category', id: 'actions' }]);
});

it('shows somebody who is not the owner the state and who can stop, and asks the hub for nothing else', async () => {
  const { sent } = hub();
  const { panel } = await open(false);
  expect(await panel.findByText('Allowed to work')).toBeVisible();
  expect(panel.getByText(/^Only the owner of this box can stop and resume/)).toBeVisible();
  expect(panel.queryByRole('checkbox')).not.toBeInTheDocument();
  expect(panel.queryByRole('button')).not.toBeInTheDocument();
  expect(vi.mocked(fetch).mock.calls.map(([url]) => new URL(String(url), window.location.origin).pathname)).toEqual(['/v1/agents/kill-switch']);
  expect(sent).toEqual([]);
});

it('leads to the page on a narrow screen', () => {
  hub();
  vi.stubGlobal('matchMedia', (query: string) => ({ matches: query.includes('720px'), addEventListener: () => {}, removeEventListener: () => {} }));
  render(<MemoryRouter><StopProvider active owner showing={false}><BarProvider><StopItem /></BarProvider></StopProvider></MemoryRouter>);
  expect(screen.getByRole('link', { name: 'STOP' })).toHaveAttribute('href', '/stop');
});
