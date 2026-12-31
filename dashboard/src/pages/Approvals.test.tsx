// SPDX-License-Identifier: Apache-2.0
// The approval loop (contract §12.4): plan in plain words, passkey step-up bound to the plan hash,
// and the sealed install-secrets form. A stub gateway records exactly what the page sends.
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { App } from '../App';
import { HttpApi } from '../api/client';
import { MockApi } from '../api/mock';
import { ApiError, type Action, type ApproveBody } from '../api/types';
import { toActionPlan } from '../data/adapters';
import { PASSKEY_NOT_USED, PASSKEY_UNAVAILABLE, approveWithStepUp } from '../lib/approve';
import { getPasskey, webauthnSupported } from '../lib/webauthn';
import { SessionProvider } from '../session';
import { withClassicDesktop } from '../test/spacesHub';

vi.mock('../lib/webauthn', async (orig) => ({
  ...(await orig<typeof import('../lib/webauthn')>()),
  webauthnSupported: vi.fn(() => true),
  getPasskey: vi.fn(async () => ({ id: 'cred-1', type: 'public-key' })),
}));

const T = { timeout: 4000 };
const PLAN = { summary: 'Install Ollama.', objects: [], images: [], volumes: [{ kind: 'PersistentVolumeClaim', effect: 'kept' }], nodes: [], warnings: ['Opens a network path: a to b', 'Needs 8 GB of memory.'], network_paths: [{ from: 'ollama', to: 'open-webui', port: 11434, requirement: 'ollama' }] };
const SHA = 'sha256:plan-one';
const future = () => new Date(Date.now() + 3600_000).toISOString();

function setup(opts: { passkey?: boolean; secrets?: boolean; serverSha?: string; hold?: { plan: boolean; stepUp?: boolean }; additionalAction?: Action; legacy?: boolean; wantsPasskey?: boolean; otherOwnerPasskey?: boolean; refuseSigned?: boolean; licenceOnSigned?: boolean; who?: { action: Partial<Action>; users?: unknown[]; agents?: unknown[] }; levelUnmet?: boolean; level?: Action['required_level'] } = {}) {
  const calls: Array<{ id: string; body?: ApproveBody }> = [];
  const options: string[] = [];
  const api = new MockApi('owner-demo');
  const action: Action = { id: 'act-plan', type: 'app.install', params: { app_id: 'ollama' }, idempotency_key: 'k', expires_at: future(), state: 'awaiting_approval', plan: PLAN, plan_sha256: SHA, requested_by: { id: 'ops-agent', kind: 'agent', role: 'agent' }, created_at: new Date().toISOString() };
  if (opts.hold) {
    action.approval = { hold: true, hold_ms: 2000, physical: false } as Action['approval'];
    if (!opts.hold.plan) { action.plan = null; action.plan_sha256 = undefined; action.params = {}; action.type = 'machine.delete'; }
  }
  if (opts.legacy) {
    action.type = 'legacy.contact.add';
    action.params = { target: 'Ana', wait_days: 60, cooling_off_days: 14 };
    action.plan = null;
    action.plan_sha256 = undefined;
    action.requested_by = { id: 'owner', kind: 'person', role: 'owner' };
  }
  if (opts.who) Object.assign(action, opts.who.action);
  if (opts.level) action.required_level = opts.level;
  const actions = opts.additionalAction ? [action, opts.additionalAction] : [action];
  const byId = (id: string) => actions.find((a) => a.id === id)!;
  Object.assign(api, {
    ...(opts.who ? { users: async () => opts.who!.users ?? [], agents: async () => opts.who!.agents ?? [] } : {}),
    actions: async () => actions,
    action: async (id: string) => byId(id),
    me: async () => ({ principal: { id: 'owner', kind: 'person', role: 'owner' }, token: null, session: null, passkeys: opts.passkey && !opts.otherOwnerPasskey ? 1 : 0, scopes: [], capabilities: [], step_up: { passkeys_active: !!opts.passkey, require_passkey_approval: false } }),
    approveOptions: async (id: string) => { options.push(id); if (opts.levelUnmet) throw new ApiError(409, 'conflict', 'this needs your proven key (L2); add one under Settings > Security > Sign-in keys', 'verification_level_unmet'); return { challenge: 'c', action_sha256: 'a', plan_sha256: opts.hold && !opts.hold.plan ? undefined : (opts.serverSha ?? (id === action.id ? SHA : byId(id).plan_sha256)), expires_at: future(), publicKey: { challenge: 'c' } }; },
    approve: async (id: string, body?: ApproveBody) => {
      if ((opts.hold?.stepUp || opts.wantsPasskey) && !body?.webauthn) { calls.push({ id, body }); throw new ApiError(401, 'unauthenticated', 'passkey needed', 'step_up_required'); }
      if (opts.refuseSigned && body?.webauthn) { calls.push({ id, body }); throw new ApiError(401, 'unauthenticated', 'passkey check failed: passkey belongs to another account', 'step_up_required'); }
      if (opts.licenceOnSigned && body?.webauthn) { calls.push({ id, body }); throw new ApiError(409, 'stale_precondition', 'app has licence class unknown', 'licence_unconfirmed'); }
      calls.push({ id, body }); return { ...byId(id), state: 'accepted' as const }; },
    appSecrets: async () => ({ app_id: 'ollama', key_id: 'k1', missing_required: opts.secrets ? ['ollama-auth/API_KEY'] : [], secrets: opts.secrets ? [{ name: 'ollama-auth', description: 'Auth', keys: [{ key: 'API_KEY', kind: 'api-key', description: 'Key', required: true, source: 'owner', set: false, version: null, updated_at: null }] }] : [] }),
    secretsPublicKey: async () => {
      const pair = (await crypto.subtle.generateKey({ name: 'X25519' }, true, ['deriveBits'])) as CryptoKeyPair;
      const raw = new Uint8Array(await crypto.subtle.exportKey('raw', pair.publicKey));
      return { alg: 'X25519' as const, key: btoa(String.fromCharCode(...raw)).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, ''), key_id: 'k1', sealed_alg: 'X25519-AES256GCM' as const };
    },
  });
  window.sessionStorage.setItem('onemind.token', 'owner-demo');
  render(<MemoryRouter initialEntries={['/approvals']}><SessionProvider deps={{ mock: false, makeApi: () => api, knownPrincipal: () => ({ id: 'owner', kind: 'person', role: 'owner' }) }}><App mock={false} /></SessionProvider></MemoryRouter>);
  return { calls, options, user: userEvent.setup() };
}

// A rejection queued by one test must not leak into the next if that test fails early.
afterEach(() => {
  vi.mocked(getPasskey).mockReset().mockImplementation(async () => ({ id: 'cred-1', type: 'public-key' }));
  vi.mocked(webauthnSupported).mockReset().mockReturnValue(true);
});

describe('Approvals page', () => {
  const storageType = 'storage.network.connect' as Action['type'];
  const storageAction = { type: storageType, params: { target: 'fixture-tag' }, requested_by: { id: 'owner', kind: 'person', role: 'owner' } } as const;
  const preview = { action_id: 'act-plan', plan_sha256: SHA, host: 'first.example.test', share: 'Photos', protocol: 'smb', access: 'ro' };
  function deferredResponse() {
    let finish!: (response: Response) => void;
    const response = new Promise<Response>((resolve) => { finish = resolve; });
    return { response, finish };
  }
  function storageFetch(reply: (path: string) => Response | Promise<Response>) {
    vi.stubGlobal('fetch', withClassicDesktop(vi.fn(async (url: string) => {
      const path = new URL(url).pathname;
      return path.startsWith('/v1/storage/network/requests/') ? reply(path) : Response.json([]);
    })));
  }
  const card = () => within(screen.getByRole('article'));
  const canApprove = () => card().queryByRole('button', { name: /^Approve / });

  it.each([404, 'wrong action', 'wrong plan'])('gates Storage approval during loading and %s, then recovers on an exact preview', async (failure) => {
    const pending = deferredResponse();
    let count = 0;
    storageFetch(() => count++ === 0 ? pending.response : Response.json(preview));
    try {
      const { user, calls, options } = setup({ passkey: true, who: { action: storageAction } });
      expect(await screen.findByText('Reading the exact NAS and share.', {}, T)).toBeVisible();
      expect(canApprove()).toBeNull();
      expect(card().getByRole('button', { name: /^Deny / })).toBeEnabled();
      await act(async () => pending.finish(failure === 404 ? Response.json({ error: 'not_found' }, { status: 404 }) :
        Response.json({ ...preview, ...(failure === 'wrong action' ? { action_id: 'another-action' } : { plan_sha256: 'sha256:another-plan' }) })));
      expect(await screen.findByText(/cannot be shown|This request is not valid/, {}, T)).toBeVisible();
      expect(canApprove()).toBeNull();
      expect(card().getByRole('button', { name: /^Deny / })).toBeEnabled();
      expect(options).toEqual([]);
      expect(calls).toEqual([]);
      await user.click(card().getByRole('button', { name: 'Retry exact preview' }));
      expect(await screen.findByText(preview.host, {}, T)).toBeVisible();
      await user.click(card().getByRole('button', { name: /^Approve / }));
      await waitFor(() => expect(calls).toEqual([{ id: preview.action_id,
        body: { plan_sha256: SHA, webauthn: { id: 'cred-1', type: 'public-key' } } }]), T);
    } finally {
      vi.unstubAllGlobals();
    }
  });

  it('ignores a stale Storage preview and refuses dispatch if the displayed request changes during signing', async () => {
    const first = deferredResponse(), next = deferredResponse();
    const second = { ...preview, action_id: 'act-second', plan_sha256: 'sha256:second', host: 'second.example.test' };
    let firstReads = 0;
    storageFetch((path) => path.endsWith('/act-second') ? next.response : ++firstReads === 1 ? first.response : Response.json(preview));
    try {
      const { user, calls, options } = setup({ passkey: true, who: { action: storageAction }, additionalAction: {
        ...storageAction, id: second.action_id, plan_sha256: second.plan_sha256, state: 'awaiting_approval',
        idempotency_key: 'second', created_at: '2026-01-01', expires_at: future(), plan: null,
      } });
      await screen.findByText('Reading the exact NAS and share.', {}, T);
      const rows = () => within(screen.getByRole('list', { name: 'Waiting requests' })).getAllByRole('button');
      await user.click(rows()[1]!);
      await act(async () => first.finish(Response.json(preview)));
      expect(screen.queryByText(preview.host)).toBeNull();
      expect(canApprove()).toBeNull();
      await act(async () => next.finish(Response.json(second)));
      expect(await screen.findByText(second.host, {}, T)).toBeVisible();
      let finishSign!: (value: Record<string, unknown>) => void;
      vi.mocked(getPasskey).mockImplementationOnce(() => new Promise((resolve) => { finishSign = resolve; }));
      await user.click(card().getByRole('button', { name: /^Approve / }));
      await waitFor(() => expect(getPasskey).toHaveBeenCalledOnce(), T);
      await user.click(rows()[0]!);
      expect(await screen.findByText(preview.host, {}, T)).toBeVisible();
      await act(async () => finishSign({ id: 'cred-1', type: 'public-key' }));
      expect(calls).toEqual([]);
      expect(options).toEqual([second.action_id]);
      expect(screen.queryByRole('alertdialog', { name: /passkey to approve/ })).toBeNull();
      await user.click(card().getByRole('button', { name: /^Approve / }));
      await waitFor(() => expect(calls).toEqual([{ id: preview.action_id,
        body: { plan_sha256: SHA, webauthn: { id: 'cred-1', type: 'public-key' } } }]), T);
    } finally {
      vi.unstubAllGlobals();
    }
  });

  it('shows a built-in record proposal before approval', async () => {
    const fetch = vi.fn(async () => new Response(JSON.stringify({
      change: 'create',
      record: { kind: 'note', title: 'Garden proposal', body: 'Add a watering schedule.', shared_roles: ['adult'], shared_agents: [] },
    }), { headers: { 'Content-Type': 'application/json' } }));
    vi.stubGlobal('fetch', withClassicDesktop(fetch));
    try {
      const { calls } = setup({ who: { action: { type: 'builtin_record.change' as Action['type'],
        params: { app_id: 'notes', change: 'create' }, plan: null, plan_sha256: undefined } } });
      expect(await screen.findByText('Garden proposal', {}, T)).toBeInTheDocument();
      expect(screen.getByText('Add a watering schedule.')).toBeInTheDocument();
      expect(screen.getByText('adult')).toBeInTheDocument();
      expect(fetch.mock.calls).toEqual(expect.arrayContaining([
        expect.arrayContaining([expect.stringMatching(/\/v1\/builtin-apps\/notes\/record-requests\/act-plan$/)]),
      ]));
      expect(calls).toEqual([]);
    } finally {
      vi.unstubAllGlobals();
    }
  });

  it.each([
    [{ from_version: null }, 'Bring this deleted item back as it was.'],
    [{ from_version: 2 }, /Make version 2 the newest version\./],
  ])('says what bringing a built-in record back will do: %j', async (extra, words) => {
    vi.stubGlobal('fetch', withClassicDesktop(vi.fn(async () => new Response(JSON.stringify({
      change: 'restore', record_id: 'rec-1', version: 4, ...extra,
    }), { headers: { 'Content-Type': 'application/json' } }))));
    try {
      setup({ who: { action: { type: 'builtin_record.change' as Action['type'],
        params: { app_id: 'notes', change: 'restore', record_id: 'rec-1' }, plan: null, plan_sha256: undefined } } });
      expect(await screen.findByText(words, {}, T)).toBeInTheDocument();
    } finally {
      vi.unstubAllGlobals();
    }
  });

  it('shows the contact, waits and potential export before a legacy invite is approved', async () => {
    setup({ legacy: true });
    const approve = await screen.findByRole('button', { name: 'Approve Add legacy contact Ana' }, T);
    expect(approve).toBeVisible();
    const impact = screen.getByText(/14-day cooling-off period/);
    expect(impact).toBeVisible();
    expect(impact).toHaveTextContent('60-day claim wait');
    expect(impact).toHaveTextContent('read-only export of your personal files');
    expect(screen.queryByText(/The hub has not described what this request will change/)).toBeNull();
    expect(screen.getByText('Technical details').closest('details')).not.toHaveAttribute('open');
  });

  it('shows the person display name and plain words, not usr_ ids or dotted request names', async () => {
    setup({ who: { action: { type: 'backup.destination.add' as Action['type'], params: {}, requested_by: { id: 'usr_8f2c', kind: 'person', role: 'adult' } }, users: [{ id: 'usr_8f2c', display_name: 'Alex' }] } });
    expect(await screen.findByRole('button', { name: 'Approve Add a backup destination' }, T)).toBeInTheDocument();
    expect((await screen.findAllByText('Alex', { exact: false }, T)).length).toBeGreaterThan(0);
    await waitFor(() => expect(document.body.textContent).not.toContain('usr_8f2c'), T);
    // The raw name stays in the technical details only.
    expect(within(document.querySelector('details.om-details') as HTMLElement).getByText(/backup\.destination\.add/)).toBeInTheDocument();
  });

  it('shows an agent by its name, without the agent: prefix', async () => {
    setup({ who: { action: { type: 'node.frobnicate' as Action['type'], params: {}, requested_by: { id: 'agent:ops-agent', kind: 'agent', role: 'agent' } } } });
    expect(await screen.findByRole('button', { name: 'Approve Node frobnicate' }, T)).toBeInTheDocument();
    expect((await screen.findAllByText('ops-agent', { exact: false }, T)).length).toBeGreaterThan(0);
    expect(document.body.textContent).not.toContain('agent:ops-agent');
  });

  it('a person the hub does not list still shows by id', async () => {
    setup({ who: { action: { type: 'node.frobnicate' as Action['type'], params: {}, requested_by: { id: 'usr_x', kind: 'person', role: 'adult' } }, users: [{ id: 'usr_other', display_name: 'Sam' }] } });
    expect(await screen.findByRole('button', { name: 'Approve Node frobnicate' }, T)).toBeInTheDocument();
    expect((await screen.findAllByText('usr_x', { exact: false }, T)).length).toBeGreaterThan(0);
  });

  it('Recent decisions shows the decider by display name, never the usr_ id', async () => {
    setup({ who: { action: { state: 'succeeded' as Action['state'], type: 'backup.destination.add' as Action['type'], params: {}, requested_by: { id: 'usr_a1', kind: 'person', role: 'adult' }, decided_by: { id: 'usr_o9', kind: 'person', role: 'owner' } }, users: [{ id: 'usr_a1', display_name: 'Alex' }, { id: 'usr_o9', display_name: 'Zeus' }] } });
    const list = await screen.findByRole('list', { name: 'Recent decisions' }, T);
    await waitFor(() => expect(list).toHaveTextContent('Asked by Alex · decided by Zeus'), T);
    expect(document.body.textContent).not.toMatch(/usr_/);
  });

  it('a card shows the key level the request needs before the owner tries (required_level, D-028)', async () => {
    setup({ hold: { plan: true }, level: 'L2' });
    expect(await screen.findByText('Needs L2 · Proven key', undefined, T)).toBeVisible();
  });

  it('shows the selected configuration changes and signs the displayed plan fingerprint', async () => {
    const patch = {
      box: { before: { box_name: 'Old hub', time_zone: 'UTC' }, after: { box_name: 'New hub', time_zone: 'America/New_York' } },
      updates: { before: null, after: { cool_off_hours: 48 } },
      copy_cadence: { dst_0123456789abcdef: { before: 'manual', after: 'daily' } },
    };
    const action: Action = {
      id: 'act-config', type: 'config.apply', state: 'awaiting_approval', idempotency_key: 'config',
      params: { patch: { box: { before: { box_name: 'Unbound old value' }, after: { box_name: 'Unbound new value' } } } },
      plan: { type: 'config.apply', params: { patch } }, plan_sha256: 'sha256:config-plan',
      created_at: new Date().toISOString(), expires_at: future(), requested_by: { id: 'owner', kind: 'person', role: 'owner' },
    };
    const { calls, options, user } = setup({ passkey: true, additionalAction: action });
    const queue = await screen.findByRole('list', { name: 'Waiting requests' }, T);
    const initialCard = within(screen.getByRole('article')).getByRole('region', { name: 'What will happen' });
    expect(within(initialCard).queryByText('New hub')).toBeNull();
    await user.click(within(queue).getByRole('button', { name: /configuration|config\.apply/i }));
    const card = within(screen.getByRole('article'));
    const effects = within(card.getByRole('region', { name: 'What will happen' }));
    for (const value of ['Box name', 'Old hub', 'New hub', 'UTC', 'America/New_York',
      'Default policy', /"cool_off_hours": 48/, 'manual', 'daily', 'sha256:config-plan']) {
      expect(effects.getByText(value)).toBeVisible();
    }
    expect(effects.getByText('Old hub').closest('div')).toHaveTextContent('Before');
    expect(effects.getByText('New hub').closest('div')).toHaveTextContent('After');
    expect(effects.queryByText(/Unbound (old|new) value/)).toBeNull();
    expect(effects.queryByText('No changes beyond the action itself.')).toBeNull();
    expect(effects.queryByText('Can be undone with one request.')).toBeNull();
    expect(effects.getByText(/compare your earlier YAML.*approve the new plan/)).toBeVisible();
    expect(effects.getByText(/Saved copy cadence for/)).toBeVisible();
    expect(effects.getByText(/takes effect when the sovereign-copy publisher is available/)).toBeVisible();
    await user.click(card.getByRole('button', { name: /^Approve / }));
    await waitFor(() => expect(calls).toEqual([{
      id: action.id, body: { plan_sha256: action.plan_sha256, webauthn: { id: 'cred-1', type: 'public-key' } },
    }]), T);
    expect(options).toEqual([action.id]);
  });

  it('a hold card replaces Approve with Hold to approve, and a plain click approves nothing', async () => {
    const { calls, user } = setup({ hold: { plan: true } });
    const hold = await screen.findByRole('button', { name: /^Hold to approve/ }, T);
    expect(screen.queryByRole('button', { name: /^Approve / })).toBeNull();
    await user.click(hold);
    await user.keyboard('{Enter}');
    await new Promise((r) => setTimeout(r, 50));
    expect(calls).toEqual([]);
  });

  it('a destructive hold card with no plan can still be held and goes through unsigned without a passkey', async () => {
    const { calls } = setup({ hold: { plan: false } });
    const hold = await screen.findByRole('button', { name: /^Hold to approve/ }, T);
    expect(hold).toBeEnabled();
    hold.focus();
    fireEvent.keyDown(hold, { key: 'Enter' });
    await new Promise((r) => setTimeout(r, 2050));
    fireEvent.keyUp(hold, { key: 'Enter' });
    await waitFor(() => expect(calls).toHaveLength(1), T);
    expect(calls[0]!.body).toMatchObject({ hold_ms: expect.any(Number) });
    expect(calls[0]!.body).not.toHaveProperty('webauthn');
    expect(calls[0]!.body).not.toHaveProperty('plan_sha256');
  });

  it('practises the hold gesture, not a click, and sends nothing', async () => {
    const { calls, user } = setup();
    expect(await screen.findByRole('button', { name: 'Practice: Hold to approve' }, T)).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Practice: Hold to approve' }));
    expect(screen.queryByText('Practice approved.')).toBeNull();
    expect(calls).toEqual([]);
  });
  it('shows the plan as plain effects, with the raw JSON only under Advanced and no developer copy', async () => {
    setup();
    expect(await screen.findByText('Keeps this app\'s files and databases', {}, T)).toBeInTheDocument();
    expect(screen.getByText(/Opens a path from ollama to open-webui/)).toBeInTheDocument();
    expect(screen.getByText('Needs 8 GB of memory.')).toBeInTheDocument();
    expect(screen.queryByText(/CORE-SEC-2/)).toBeNull();
    expect(screen.queryByText(/gateway scan check/)).toBeNull();
    const adv = screen.getByText(/Advanced: raw plan/).closest('details')!;
    expect(adv).not.toHaveAttribute('open');
    expect(adv).toHaveTextContent(SHA);
  });

  it('an approval that needs a proven key says so in plain words and the card shows the level', async () => {
    const { calls, user } = setup({ passkey: true, levelUnmet: true });
    await user.click(await screen.findByRole('button', { name: /^Approve(?! and remember)/ }, T));
    expect(await screen.findByText(/needs your proven key \(L2\).*Settings > Security > Sign-in keys/, {}, T)).toBeInTheDocument();
    expect(await screen.findByText('Needs L2 · Proven key', {}, T)).toBeInTheDocument();
    expect(calls).toEqual([]);
  });

  it('with a passkey: approve-options, then approve carrying the plan hash and the signed assertion', async () => {
    const { calls, options, user } = setup({ passkey: true });
    await screen.findByText('Keeps this app\'s files and databases', {}, T);
    await waitFor(() => expect(screen.getByText(/signs exactly this plan with your passkey/)).toBeInTheDocument(), T);
    await user.click(screen.getByRole('button', { name: /^Approve(?! and remember)/ }));
    await waitFor(() => expect(calls).toHaveLength(1), T);
    expect(options).toEqual(['act-plan']);
    expect(calls[0]!.body).toEqual({ plan_sha256: SHA, webauthn: { id: 'cred-1', type: 'public-key' } });
  });

  it('the first passkey prompt was dismissed: shows the passkey prompt, then approves with it', async () => {
    const { calls, user } = setup({ passkey: true });
    await screen.findByText('Keeps this app\'s files and databases', {}, T);
    // The browser does not produce a passkey on the first try (no tap, or it was dismissed).
    vi.mocked(getPasskey).mockRejectedValueOnce(new DOMException('dismissed', 'NotAllowedError'));
    await user.click(screen.getByRole('button', { name: /^Approve(?! and remember)/ }));
    const dlg = await screen.findByRole('alertdialog', { name: 'Use your passkey to approve' }, T);
    expect(calls.filter((c) => c.body?.webauthn)).toEqual([]);
    await user.click(within(dlg).getByRole('button', { name: 'Use your passkey' }));
    await waitFor(() => expect(calls.some((c) => c.body?.webauthn)).toBe(true), T);
    expect(calls.at(-1)!.body).toMatchObject({ plan_sha256: SHA, webauthn: { id: 'cred-1' } });
    await waitFor(() => expect(screen.queryByRole('alertdialog', { name: 'Use your passkey to approve' })).toBeNull(), T);
  });

  it('signed in with a password and no passkey: says so in plain words, with no dead prompt', async () => {
    const { calls, user } = setup({ passkey: false, wantsPasskey: true });
    await screen.findByText('Keeps this app\'s files and databases', {}, T);
    await waitFor(() => expect(screen.getByText(/Add a passkey in Account and security/)).toBeInTheDocument(), T);
    vi.mocked(getPasskey).mockRejectedValueOnce(new DOMException('dismissed', 'NotAllowedError'));
    await user.click(screen.getByRole('button', { name: /^Approve(?! and remember)/ }));
    expect(await screen.findByText(/You have no passkey yet/, {}, T)).toBeInTheDocument();
    expect(screen.queryByRole('alertdialog', { name: 'Use your passkey to approve' })).toBeNull();
    expect(calls.filter((c) => c.body?.webauthn)).toEqual([]);
  });

  it('the page does not sign at first and the gateway asks for a passkey: signs the retry with no prompt', async () => {
    const { calls, user } = setup({ passkey: false, wantsPasskey: true });
    await screen.findByText('Keeps this app\'s files and databases', {}, T);
    await user.click(screen.getByRole('button', { name: /^Approve(?! and remember)/ }));
    await waitFor(() => expect(calls.some((c) => c.body?.webauthn)).toBe(true), T);
    expect(calls[0]!.body).not.toHaveProperty('webauthn');
    expect(screen.queryByRole('alertdialog', { name: 'Use your passkey to approve' })).toBeNull();
  });

  it('the forced retry fails again: says the passkey was not used, closes the prompt, approves nothing', async () => {
    const { calls, user } = setup({ passkey: true });
    await screen.findByText('Keeps this app\'s files and databases', {}, T);
    vi.mocked(getPasskey).mockRejectedValueOnce(new DOMException('dismissed', 'NotAllowedError')).mockRejectedValueOnce(new DOMException('dismissed', 'NotAllowedError'));
    await user.click(screen.getByRole('button', { name: /^Approve(?! and remember)/ }));
    const dlg = await screen.findByRole('alertdialog', { name: 'Use your passkey to approve' }, T);
    await user.click(within(dlg).getByRole('button', { name: 'Use your passkey' }));
    expect(await screen.findByText('Your passkey was not used', {}, T)).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByRole('alertdialog', { name: 'Use your passkey to approve' })).toBeNull(), T);
    expect(calls).toEqual([]);
  });

  it('Cancel on the passkey prompt closes it and sends nothing', async () => {
    const { calls, user } = setup({ passkey: true });
    await screen.findByText('Keeps this app\'s files and databases', {}, T);
    vi.mocked(getPasskey).mockRejectedValueOnce(new DOMException('dismissed', 'NotAllowedError'));
    await user.click(screen.getByRole('button', { name: /^Approve(?! and remember)/ }));
    const dlg = await screen.findByRole('alertdialog', { name: 'Use your passkey to approve' }, T);
    await user.click(within(dlg).getByRole('button', { name: 'Cancel' }));
    await waitFor(() => expect(screen.queryByRole('alertdialog', { name: 'Use your passkey to approve' })).toBeNull(), T);
    expect(calls).toEqual([]);
  });

  it('a browser without WebAuthn (the page signs nothing, the hub asks): plain message, not the raw TypeError, no dead prompt', async () => {
    vi.mocked(webauthnSupported).mockReturnValue(false);
    // What a browser with no navigator.credentials throws when getPasskey reaches for it.
    vi.mocked(getPasskey).mockRejectedValue(new TypeError("Cannot read properties of undefined (reading 'get')"));
    const { calls, user } = setup({ passkey: true, wantsPasskey: true });
    await screen.findByText('Keeps this app\'s files and databases', {}, T);
    await user.click(screen.getByRole('button', { name: /^Approve(?! and remember)/ }));
    expect(await screen.findByText(/cannot use a passkey/, {}, T)).toBeInTheDocument();
    expect(screen.queryByText(/Cannot read properties/)).toBeNull();
    expect(screen.queryByRole('alertdialog', { name: 'Use your passkey to approve' })).toBeNull();
    expect(calls.filter((c) => c.body?.webauthn)).toEqual([]);
  });

  it('another owner has a passkey but this person has none: says "no passkey yet", no prompt loop', async () => {
    const { calls, user } = setup({ passkey: true, otherOwnerPasskey: true });
    await screen.findByText('Keeps this app\'s files and databases', {}, T);
    vi.mocked(getPasskey).mockRejectedValueOnce(new DOMException('dismissed', 'NotAllowedError'));
    await user.click(screen.getByRole('button', { name: /^Approve(?! and remember)/ }));
    expect(await screen.findByText(/You have no passkey yet/, {}, T)).toBeInTheDocument();
    expect(screen.queryByRole('alertdialog', { name: 'Use your passkey to approve' })).toBeNull();
    expect(calls).toEqual([]);
  });

  it('the typed install secrets survive the passkey prompt and are sent sealed with the passkey', async () => {
    const { calls, user } = setup({ secrets: true, passkey: true });
    await screen.findByText('Keeps this app\'s files and databases', {}, T);
    await user.click(screen.getByRole('button', { name: /^Approve(?! and remember)/ }));
    const form = await screen.findByRole('dialog', { name: 'Secrets for Ollama' }, T);
    await user.type(within(form).getByLabelText('API_KEY'), 'sk-live-secret-value');
    vi.mocked(getPasskey).mockRejectedValueOnce(new DOMException('dismissed', 'NotAllowedError'));
    await user.click(within(form).getByRole('button', { name: 'Approve and install' }));
    const dlg = await screen.findByRole('alertdialog', { name: 'Use your passkey to approve' }, T);
    expect(screen.getByRole('dialog', { name: 'Secrets for Ollama' })).toBeInTheDocument();
    await user.click(within(dlg).getByRole('button', { name: 'Use your passkey' }));
    await waitFor(() => expect(calls).toHaveLength(1), T);
    expect(calls[0]!.body).toMatchObject({ sealed: { alg: 'X25519-AES256GCM' }, webauthn: { id: 'cred-1' } });
    expect(JSON.stringify(calls[0]!.body)).not.toContain('sk-live-secret-value');
    await waitFor(() => expect(screen.queryByRole('dialog', { name: 'Secrets for Ollama' })).toBeNull(), T);
  });

  it('a signed request the hub refuses shows the hub\'s reason, not "passkey not used", and no prompt', async () => {
    const { calls, user } = setup({ passkey: true, refuseSigned: true });
    await screen.findByText('Keeps this app\'s files and databases', {}, T);
    await user.click(screen.getByRole('button', { name: /^Approve(?! and remember)/ }));
    expect(await screen.findByText(/passkey belongs to another account/, {}, T)).toBeInTheDocument();
    expect(screen.queryByText('Your passkey was not used')).toBeNull();
    expect(screen.queryByRole('alertdialog', { name: 'Use your passkey to approve' })).toBeNull();
    expect(calls).toHaveLength(1);
  });

  it('after the passkey prompt the hub asks for the licence: the prompt closes and only the licence dialog is left', async () => {
    const { user } = setup({ passkey: true, licenceOnSigned: true });
    await screen.findByText('Keeps this app\'s files and databases', {}, T);
    vi.mocked(getPasskey).mockRejectedValueOnce(new DOMException('dismissed', 'NotAllowedError'));
    await user.click(screen.getByRole('button', { name: /^Approve(?! and remember)/ }));
    const dlg = await screen.findByRole('alertdialog', { name: 'Use your passkey to approve' }, T);
    await user.click(within(dlg).getByRole('button', { name: 'Use your passkey' }));
    await screen.findByRole('alertdialog', { name: /Accept the licence/ }, T);
    expect(screen.queryByRole('alertdialog', { name: 'Use your passkey to approve' })).toBeNull();
  });

  it('refuses to approve when the plan changed since the card was loaded', async () => {
    const { calls, user } = setup({ passkey: true, serverSha: 'sha256:plan-two' });
    await screen.findByText('Keeps this app\'s files and databases', {}, T);
    await user.click(screen.getByRole('button', { name: /^Approve(?! and remember)/ }));
    expect(await screen.findByText('Could not approve', {}, T)).toBeInTheDocument();
    expect(calls).toEqual([]);
  });

  it('an install that needs secrets opens the form and sends them sealed, never as plain text', async () => {
    const { calls, user } = setup({ secrets: true });
    await screen.findByText('Keeps this app\'s files and databases', {}, T);
    await user.click(screen.getByRole('button', { name: /^Approve(?! and remember)/ }));
    const dlg = await screen.findByRole('dialog', { name: 'Secrets for Ollama' }, T);
    expect(calls).toEqual([]);
    await user.type(within(dlg).getByLabelText('API_KEY'), 'sk-live-secret-value');
    await user.click(within(dlg).getByRole('button', { name: 'Approve and install' }));
    await waitFor(() => expect(calls).toHaveLength(1), T);
    const body = calls[0]!.body!;
    expect(body.plan_sha256).toBe(SHA);
    expect(body.sealed).toMatchObject({ alg: 'X25519-AES256GCM', kid: 'k1' });
    expect(JSON.stringify(body)).not.toContain('sk-live-secret-value');
  });
});

describe('family invitations through Approvals', () => {
  it.each([
    { replacement: false, name: 'Sam', title: 'Invite Sam' },
    { replacement: true, name: 'Alex', title: 'Replace invite for Alex' },
  ])('shows the one-time link after the owner approves $title', async ({ replacement, name, title }) => {
    const api = new MockApi('owner-demo');
    const row = (await api.users()).find((p) => p.id === 'alex')!;
    const invitePath = '/v1/users/invites/act-invite/claim';
    const replacePath = '/v1/users/alex/invite';
    const optsPath = '/v1/actions/act-invite/approve-options';
    const approvePath = '/v1/actions/act-invite/approve';
    const code = 'family-invite-fixture';
    const link = `https://box.example/signin#enrol=${code}`;
    const writes: Array<[string, unknown]> = [];
    const pending = { id: 'act-invite', type: replacement ? 'users.reinvite' : 'users.invite', state: 'awaiting_approval',
      params: replacement ? { user_id: 'alex', display_name: name, credential_revision: 2 } : { display_name: name, role: 'teen', username: null },
      expires_at: future(), created_at: '2026-11-27T10:00:00Z', updated_at: '2026-11-27T10:00:00Z' };
    const other = { ...pending, id: 'act-other', type: 'app.install', params: { app_id: 'ollama' }, created_at: '2026-11-27T10:01:00Z' };
    // A queued creation from another client is already in Approvals. Replacements
    // still originate in People because they revoke the old credentials.
    let action = replacement ? undefined : pending;
    const http = new HttpApi({ token: 'owner-demo', fetchFn: async (url, req) => {
      const path = new URL(url, window.location.origin).pathname;
      if (req?.method === 'GET' && path === '/v1/actions') return Response.json(action ? [other, action] : [other]);
      if (req?.method === 'POST') {
        const body = req.body ? JSON.parse(String(req.body)) : undefined;
        writes.push([path, body]);
        if (replacement && path === replacePath) {
          action = pending;
          return Response.json(pending, { status: 202 });
        }
        if (path === optsPath) return Response.json({ challenge: 'c', action_sha256: 'invite-fingerprint', expires_at: future(), publicKey: { challenge: 'c' }, password_totp_available: false });
        if (path === approvePath) {
          if (!body.webauthn) return Response.json({ error: 'unauthenticated', reason: 'step_up_required', message: 'Verify this approval.' }, { status: 401 });
          action = { ...pending, state: 'succeeded', updated_at: '2026-11-27T10:02:00Z' };
          return Response.json(action);
        }
        if (path === invitePath && action?.state === 'succeeded' && new Headers(req.headers).get('Authorization') === 'Bearer owner-demo') {
          return Response.json({ ...row, display_name: name, one_time: { enrolment_url: link, enrolment_code: code, expires_at: future() } });
        }
      }
      return Response.json({ error: 'not_found', message: 'Not found.' }, { status: 404 });
    } });
    Object.assign(api, {
      actions: http.actions.bind(http), reissueInvite: http.reissueInvite,
      claimInvite: http.claimInvite, approveOptions: http.approveOptions.bind(http), approve: http.approve.bind(http),
    });
    window.sessionStorage.setItem('onemind.token', 'owner-demo');
    render(<MemoryRouter initialEntries={[replacement ? '/settings/users' : '/approvals?highlight=act-invite']}><SessionProvider deps={{ mock: false, makeApi: () => api, knownPrincipal: () => ({ id: 'owner', kind: 'person', role: 'owner' }) }}><App mock={false} /></SessionProvider></MemoryRouter>);
    const user = userEvent.setup();
    if (replacement) {
      await user.click(await screen.findByRole('button', { name: `Send a new invite to ${name}` }, T));
      await user.click(within(screen.getByRole('alertdialog')).getByRole('button', { name: 'New invite' }));
    }
    const approve = await screen.findByRole('button', { name: `Approve ${title}` }, T);
    expect(screen.getByText(replacement ? /signs this person out and clears their existing sign-in credentials/ : /Create a teen account with a one-time invitation/)).toBeVisible();
    expect(screen.queryByText(code)).not.toBeInTheDocument();
    const requests = replacement ? [[replacePath, undefined]] : [];
    expect(writes).toEqual(requests);

    await user.click(approve);
    const dialog = within(await screen.findByRole('dialog', { name: 'Invite a person' }, T));
    expect(dialog.getByLabelText('Invite link')).toHaveValue(link);
    expect(dialog.getByText(code)).toBeVisible();
    expect(dialog.getByRole('img', { name: 'Invite QR code' })).toBeVisible();
    expect(writes).toEqual([...requests, [optsPath, {}], [approvePath, {}],
      [approvePath, { webauthn: { id: 'cred-1', type: 'public-key' } }], [invitePath, undefined]]);
    expect(JSON.stringify({ ...window.sessionStorage, ...window.localStorage })).not.toContain(code);
    await user.click(dialog.getByRole('button', { name: 'Done' }));
    expect(screen.queryByText(code)).not.toBeInTheDocument();
  });
});

it('issues an invitation directly from People after verifying the exact change', async () => {
  const api = new MockApi('owner-demo');
  const input = { display_name: 'Sam', role: 'teen' };
  const operation = { op: 'users.create', target: '', body: { ...input, username: null } };
  const code = 'one-use-invite';
  const link = `https://box.example/signin#enrol=${code}`;
  const writes: Array<[string, unknown, string | null]> = [];
  const http = new HttpApi({ token: 'owner-demo', fetchFn: async (url, req) => {
    const path = new URL(url, window.location.origin).pathname;
    const proof = new Headers(req?.headers).get('OneMind-Step-Up');
    writes.push([path, req?.body ? JSON.parse(String(req.body)) : undefined, proof]);
    if (path === '/v1/auth/step-up/options') return Response.json({ challenge: 'c', publicKey: { challenge: 'c' } });
    if (path === '/v1/auth/step-up') return Response.json({ step_up: 'verified-invite' });
    if (path === '/v1/users' && proof === 'verified-invite') {
      return Response.json({ id: 'sam', ...input, one_time: { enrolment_url: link, enrolment_code: code, expires_at: future() } }, { status: 201 });
    }
    return Response.json({ error: 'unauthenticated', reason: 'step_up_required', message: 'Confirm the invitation',
      details: [{ step_up: { ...operation, required_level: 'L2' } }] }, { status: 401 });
  } });
  Object.assign(api, { createUser: http.createUser.bind(http) });
  window.sessionStorage.setItem('onemind.token', 'owner-demo');
  render(<MemoryRouter initialEntries={['/settings/users']}><SessionProvider deps={{ mock: false, makeApi: () => api, knownPrincipal: () => ({ id: 'owner', kind: 'person', role: 'owner' }) }}><App mock={false} /></SessionProvider></MemoryRouter>);
  const user = userEvent.setup();
  await user.click(await screen.findByRole('button', { name: 'Invite a person' }, T));
  const form = within(screen.getByRole('dialog', { name: 'Invite a person' }));
  await user.type(form.getByLabelText('Name'), 'Sam');
  await user.selectOptions(form.getByLabelText('Role'), 'teen');
  await user.click(form.getByRole('button', { name: 'Create invite' }));
  expect(await screen.findByLabelText('Invite link', {}, T)).toHaveValue(link);
  expect(writes).toEqual([
    ['/v1/users', input, null],
    ['/v1/auth/step-up/options', operation, null],
    ['/v1/auth/step-up', { credential: { id: 'cred-1', type: 'public-key' } }, null],
    ['/v1/users', input, 'verified-invite'],
  ]);
  expect(JSON.stringify({ ...window.sessionStorage, ...window.localStorage })).not.toContain(code);
});

describe('approveWithStepUp', () => {
  const opts = { challenge: 'c', action_sha256: 'a', plan_sha256: SHA, expires_at: '', publicKey: { challenge: 'c' } };
  const act = { id: 'x', plan_sha256: SHA };

  it('uses a fresh password and authenticator plus the local box code for an L2 approval without a passkey', async () => {
    const availability = { required_level: 'L2', box_available: true, password_totp_available: true };
    const approveOptions = vi.fn()
      .mockRejectedValueOnce(new ApiError(409, 'conflict', 'This needs L2', 'verification_level_unmet', [{ approval_verification: availability }]))
      .mockResolvedValueOnce({ ...opts, challenge: 'mfa-challenge', publicKey: {}, box_code_required: true });
    const approve = vi.fn(async () => ({ id: 'x' }));
    const sign = vi.fn();
    const boxCode = vi.fn(async () => '482913');
    const verification = vi.fn(async () => ({ method: 'password+totp' as const, password: 'a test passphrase', totp: '012345', atBox: true }));
    await approveWithStepUp({ approveOptions, approve }, act, { sign, boxCode, verification });
    expect(verification).toHaveBeenCalledWith(expect.objectContaining({ required_level: 'L2', box: 'alt' }));
    expect(approveOptions).toHaveBeenNthCalledWith(2, 'x', { method: 'password+totp', at_box: true });
    expect(approve).toHaveBeenCalledExactlyOnceWith('x', { plan_sha256: SHA, box_code: '482913',
      password_totp: { challenge: 'mfa-challenge', password: 'a test passphrase', totp: '012345' } });
    expect(sign).not.toHaveBeenCalled();
  });

  it('asks for the password when the gateway offers password-only approval (D-045)', async () => {
    const availability = { required_level: 'L1', box_available: false, password_totp_available: false, password_available: true };
    const approveOptions = vi.fn()
      .mockResolvedValueOnce(opts)
      .mockResolvedValueOnce({ ...opts, challenge: 'pw-challenge', publicKey: {} });
    const approve = vi.fn()
      .mockRejectedValueOnce(new ApiError(401, 'unauthenticated', 'confirm with your password', 'step_up_required', [{ approval_verification: availability }]))
      .mockResolvedValueOnce({ id: 'x' });
    const sign = vi.fn();
    const password = vi.fn(async () => 'a test passphrase');
    await approveWithStepUp({ approveOptions, approve }, act, { sign, password });
    expect(password).toHaveBeenCalledWith(expect.objectContaining({ required_level: 'L1' }));
    expect(approveOptions).toHaveBeenNthCalledWith(2, 'x', { method: 'password' });
    expect(approve).toHaveBeenLastCalledWith('x', { plan_sha256: SHA, password: { challenge: 'pw-challenge', password: 'a test passphrase' } });
    expect(sign).not.toHaveBeenCalled();
  });

  it('never asks for the password when the gateway does not offer it', async () => {
    const approveOptions = vi.fn(async () => { throw new ApiError(409, 'conflict', 'this needs your proven key (L2)', 'verification_level_unmet', [{ approval_verification: { required_level: 'L2', box_available: false, password_totp_available: false, password_available: false } }]); });
    const approve = vi.fn();
    const password = vi.fn(async () => 'a test passphrase');
    await expect(approveWithStepUp({ approveOptions, approve }, act, { sign: vi.fn(), password })).rejects.toMatchObject({ reason: 'verification_level_unmet' });
    expect(password).not.toHaveBeenCalled();
    expect(approve).not.toHaveBeenCalled();
  });

  it('sends a measured hold with the passkey and reviewed fingerprint', async () => {
    const approve = vi.fn(async () => ({ id: 'x' }));
    const sign = vi.fn(async () => ({ id: 'sig' }));
    const api = { approveOptions: async () => opts, approve } as never;
    await approveWithStepUp(api, act, { passkey: true, hold: { ms: 2000, plan: SHA }, sign });
    expect(approve).toHaveBeenCalledExactlyOnceWith('x', { plan_sha256: SHA, hold_ms: 2000, webauthn: { id: 'sig' } });
    await expect(approveWithStepUp(api, act, { passkey: true, hold: { ms: 2000, plan: 'old' }, sign })).rejects.toThrow('current plan');
    expect(approve).toHaveBeenCalledTimes(1);
  });

  it('during the grace (N-1 b) the code on the box\'s screen goes with the passkey', async () => {
    const approve = vi.fn(async () => ({ id: 'x' }));
    const sign = vi.fn(async () => ({ id: 'sig' }));
    const boxCode = vi.fn(async () => '482913');
    const api = { approveOptions: async () => ({ ...opts, required_level: 'L1', box_code_required: true }), approve } as never;
    await approveWithStepUp(api, act, { passkey: true, sign, boxCode });
    expect(boxCode).toHaveBeenCalledExactlyOnceWith('approve x');
    expect(approve).toHaveBeenCalledExactlyOnceWith('x', { plan_sha256: SHA, box_code: '482913', webauthn: { id: 'sig' } });
  });

  it('a hold without a passkey goes unsigned, and is retried signed only when the gateway asks for step-up', async () => {
    const sign = vi.fn(async () => ({ id: 'sig' }));
    const ok = vi.fn(async () => ({ id: 'x' }));
    await approveWithStepUp({ approveOptions: async () => opts, approve: ok } as never, act, { hold: { ms: 2000, plan: SHA }, sign });
    expect(sign).not.toHaveBeenCalled();
    expect(ok).toHaveBeenCalledExactlyOnceWith('x', { plan_sha256: SHA, hold_ms: 2000 });
    const approve = vi.fn()
      .mockRejectedValueOnce(new ApiError(401, 'unauthenticated', 'passkey needed', 'step_up_required'))
      .mockResolvedValueOnce({ id: 'x' });
    await approveWithStepUp({ approveOptions: async () => opts, approve } as never, act, { hold: { ms: 2000, plan: SHA }, sign });
    expect(approve).toHaveBeenNthCalledWith(2, 'x', { plan_sha256: SHA, hold_ms: 2000, webauthn: { id: 'sig' } });
  });

  it('a restore copy goes unsigned even with a passkey (data-first, design 25b); other types still sign', async () => {
    const sign = vi.fn(async () => ({ id: 'sig' }));
    const approve = vi.fn(async () => ({ id: 'x' }));
    const api = { approveOptions: async () => opts, approve } as never;
    await approveWithStepUp(api, { ...act, type: 'backup.restore.copy' }, { passkey: true, sign });
    expect(sign).not.toHaveBeenCalled();
    expect(approve).toHaveBeenLastCalledWith('x', { plan_sha256: SHA });
    await approveWithStepUp(api, { ...act, type: 'backup.restore' }, { passkey: true, sign });
    expect(approve).toHaveBeenLastCalledWith('x', { plan_sha256: SHA, webauthn: { id: 'sig' } });
  });

  it('a hold on an action with no plan carries hold_ms and no plan binding', async () => {
    const approve = vi.fn(async () => ({ id: 'x' }));
    await approveWithStepUp({ approveOptions: async () => ({ ...opts, plan_sha256: undefined }), approve } as never, { id: 'x', plan_sha256: undefined }, { hold: { ms: 2000 } });
    expect(approve).toHaveBeenCalledExactlyOnceWith('x', { hold_ms: 2000 });
  });

  it('a hold on a client without approve-options says passkey approval is unavailable, not that the plan changed', async () => {
    const approve = vi.fn();
    const err = await approveWithStepUp({ approve } as never, act, { hold: { ms: 2000, plan: SHA } }).catch((e: unknown) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect((err as ApiError).reason).not.toBe('plan_changed');
    expect((err as ApiError).message).toMatch(/not available on this client/);
    expect(approve).not.toHaveBeenCalled();
  });

  it('retries once with a passkey when the gateway asks for step-up', async () => {
    const approve = vi.fn()
      .mockRejectedValueOnce(new ApiError(401, 'unauthenticated', 'passkey needed', 'step_up_required'))
      .mockResolvedValueOnce({ id: 'x' });
    const sign = vi.fn(async () => ({ id: 'sig' }));
    await approveWithStepUp({ approveOptions: async () => opts, approve } as never, act, { sign });
    expect(approve).toHaveBeenNthCalledWith(1, 'x', { plan_sha256: SHA });
    expect(approve).toHaveBeenNthCalledWith(2, 'x', { plan_sha256: SHA, webauthn: { id: 'sig' } });
  });

  it('does not approve when signing is cancelled', async () => {
    const approve = vi.fn();
    const sign = vi.fn(async () => { throw new Error('cancelled'); });
    await expect(approveWithStepUp({ approveOptions: async () => opts, approve } as never, act, { passkey: true, sign })).rejects.toThrow('cancelled');
    expect(approve).not.toHaveBeenCalled();
  });

  it('maps only a cancelled or dismissed passkey to passkey_not_used, other sign errors pass through', async () => {
    const approve = vi.fn();
    const api = { approveOptions: async () => opts, approve } as never;
    const cancelled = await approveWithStepUp(api, act, { passkey: true, sign: async () => { throw new DOMException('dismissed', 'NotAllowedError'); } }).catch((e: unknown) => e);
    expect(cancelled).toBeInstanceOf(ApiError);
    expect((cancelled as ApiError).reason).toBe(PASSKEY_NOT_USED);
    const wrongHost = new DOMException('The relying party ID is not a registrable domain suffix', 'SecurityError');
    const other = await approveWithStepUp(api, act, { passkey: true, sign: async () => { throw wrongHost; } }).catch((e: unknown) => e);
    expect(other).toBe(wrongHost);
    expect(approve).not.toHaveBeenCalled();
  });

  it('with no WebAuthn in the browser, a signing TypeError becomes passkey_unavailable', async () => {
    const approve = vi.fn();
    vi.mocked(webauthnSupported).mockReturnValue(false);
    vi.mocked(getPasskey).mockRejectedValue(new TypeError("Cannot read properties of undefined (reading 'get')"));
    const api = { approveOptions: async () => opts, approve } as never;
    for (const o of [{ passkey: true }, {}]) {
      const rejected = o.passkey ? api : { approveOptions: async () => opts, approve: vi.fn().mockRejectedValue(new ApiError(401, 'unauthenticated', 'passkey needed', 'step_up_required')) } as never;
      const err = await approveWithStepUp(rejected, act, o).catch((e: unknown) => e);
      expect(err).toBeInstanceOf(ApiError);
      expect((err as ApiError).reason).toBe(PASSKEY_UNAVAILABLE);
    }
    expect(approve).not.toHaveBeenCalled();
  });

  it('falls back to a plain approve, bound to the plan, on a gateway without approve-options', async () => {
    const approve = vi.fn(async () => ({ id: 'x' }));
    await approveWithStepUp({ approve } as never, act);
    expect(approve).toHaveBeenCalledWith('x', { plan_sha256: SHA });
  });
});

describe('toActionPlan', () => {
  it('explains how to restore a snapshot that had an unset box name or time zone', () => {
    const action: Action = {
      id: 'config', type: 'config.apply', params: {}, state: 'awaiting_approval',
      idempotency_key: 'config', expires_at: future(), plan_sha256: SHA,
      plan: { params: { patch: { box: {
        before: { box_name: null, time_zone: null }, after: { box_name: 'Home', time_zone: 'UTC' },
      } } } },
    };
    expect(toActionPlan(action)?.effects).toContainEqual(expect.objectContaining({
      label: 'Choose a box name and time zone to restore a snapshot that had either field unset.',
    }));
  });

  it('maps a deleted volume to a high-risk, one-way effect and is undefined without a plan', () => {
    const a = { id: '1', type: 'app.delete_data', params: {}, idempotency_key: 'k', expires_at: '', state: 'awaiting_approval', plan: { summary: 's', volumes: [{ effect: 'deleted' }], warnings: ['All files and databases of this app are deleted. There is no undo.'] }, plan_sha256: 'h' } as unknown as Action;
    const p = toActionPlan(a)!;
    expect(p.undo).toBe('one-way');
    expect(p.effects.find((e) => e.kind === 'data-delete')?.risk).toBe('high');
    expect(toActionPlan({ ...a, plan: undefined })).toBeUndefined();
  });

  it('asks the owner to type the app id when the licence is not green, then approves with accept_licence (#173)', async () => {
    const calls: Array<ApproveBody | undefined> = [];
    const api = new MockApi('owner-demo');
    const action: Action = { id: 'act-lic', type: 'app.install', params: { app_id: 'esphome' }, idempotency_key: 'k', expires_at: future(), state: 'awaiting_approval', plan: PLAN, plan_sha256: SHA, requested_by: { id: 'ops-agent', kind: 'agent', role: 'agent' }, created_at: new Date().toISOString() };
    Object.assign(api, {
      actions: async () => [action], action: async () => action,
      me: async () => ({ principal: { id: 'owner', kind: 'person', role: 'owner' }, token: null, session: null, passkeys: 0, scopes: [], capabilities: [], step_up: { passkeys_active: false, require_passkey_approval: false } }),
      approveOptions: undefined,
      appSecrets: async () => ({ app_id: 'esphome', key_id: 'k1', missing_required: [], secrets: [] }),
      approve: async (_id: string, body?: ApproveBody) => {
        calls.push(body);
        if (body?.accept_licence !== 'esphome') throw new ApiError(409, 'stale_precondition', 'app has licence class unknown', 'licence_unconfirmed');
        return { ...action, state: 'accepted' as const };
      },
    });
    window.sessionStorage.setItem('onemind.token', 'owner-demo');
    render(<MemoryRouter initialEntries={['/approvals']}><SessionProvider deps={{ mock: false, makeApi: () => api, knownPrincipal: () => ({ id: 'owner', kind: 'person', role: 'owner' }) }}><App mock={false} /></SessionProvider></MemoryRouter>);
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: /^approve/i }, T));
    const dialog = await screen.findByRole('alertdialog', {}, T);
    const accept = within(dialog).getByRole('button', { name: /accept licence/i });
    expect(accept).toBeDisabled();
    await user.type(within(dialog).getByLabelText('App id'), 'esphome');
    await user.click(accept);
    await waitFor(() => expect(calls[calls.length - 1]).toEqual({ accept_licence: 'esphome', plan_sha256: SHA }), T);
    // Approvals are bound to the plan the owner read (#1615), so even the first, refused try names it.
    expect(calls[0]).toEqual({ plan_sha256: SHA });
  });

  it('asks the owner to confirm the shipped scan date of a preloaded app, then approves with accept_scan (alpha item 9)', async () => {
    const calls: Array<ApproveBody | undefined> = [];
    const api = new MockApi('owner-demo');
    const action: Action = { id: 'act-scan', type: 'app.install', params: { app_id: 'memos' }, idempotency_key: 'k', expires_at: future(), state: 'awaiting_approval', plan: PLAN, plan_sha256: SHA, requested_by: { id: 'owner', kind: 'person', role: 'owner' }, created_at: new Date().toISOString() };
    Object.assign(api, {
      actions: async () => [action], action: async () => action,
      me: async () => ({ principal: { id: 'owner', kind: 'person', role: 'owner' }, token: null, session: null, passkeys: 0, scopes: [], capabilities: [], step_up: { passkeys_active: false, require_passkey_approval: false } }),
      approveOptions: undefined,
      appSecrets: async () => ({ app_id: 'memos', key_id: 'k1', missing_required: [], secrets: [] }),
      approve: async (_id: string, body?: ApproveBody) => {
        calls.push(body);
        if (body?.accept_scan !== 'memos') throw new ApiError(409, 'stale_precondition', "app 'memos' installs offline with the scan the release shipped from 2026-11-21", 'scan_unconfirmed');
        return { ...action, state: 'accepted' as const };
      },
    });
    window.sessionStorage.setItem('onemind.token', 'owner-demo');
    render(<MemoryRouter initialEntries={['/approvals']}><SessionProvider deps={{ mock: false, makeApi: () => api, knownPrincipal: () => ({ id: 'owner', kind: 'person', role: 'owner' }) }}><App mock={false} /></SessionProvider></MemoryRouter>);
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: /^approve/i }, T));
    const dialog = await screen.findByRole('alertdialog', { name: /with its shipped scan/ }, T);
    expect(within(dialog).getByText(/2026-11-21/)).toBeInTheDocument();
    const accept = within(dialog).getByRole('button', { name: /install with this scan/i });
    expect(accept).toBeDisabled();
    await user.type(within(dialog).getByLabelText('App id'), 'memos');
    await user.click(accept);
    await waitFor(() => expect(calls[calls.length - 1]).toEqual({ accept_scan: 'memos', plan_sha256: SHA }), T);
    expect(calls[0]).toEqual({ plan_sha256: SHA });
  });
});

it('offers Approve and remember on an agent request when the owner has a passkey, and opens the sheet', async () => {
  const { user, calls } = setup({ passkey: true });
  await user.click(await screen.findByRole('button', { name: /^Approve and remember/ }, T));
  const sheet = await screen.findByRole('alertdialog', { name: 'Approve and remember' });
  expect(within(sheet).getByLabelText('30 days')).toBeChecked();
  expect(within(sheet).getByLabelText('End if unused for 14 days')).toBeChecked();
  expect(calls).toEqual([]); // nothing is approved until the rule is shown and the passkey signs it
});

it('offers no Approve and remember without a passkey', async () => {
  setup();
  await screen.findByRole('button', { name: /^Approve(?! and remember)/ }, T);
  expect(screen.queryByRole('button', { name: /^Approve and remember/ })).toBeNull();
});
