// SPDX-License-Identifier: Apache-2.0
// Synthetic answers only: no hub, no NAS, no real sign-in.
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { afterEach, expect, it, vi } from 'vitest';
import { OneMindError, type OneMind } from '@onemind/sdk';
import { App } from '../../App';
import { DEMO_TOKENS } from '../../api/fixtures';
import { MockApi } from '../../api/mock';
import { SessionProvider, useSignedIn } from '../../session';
import { withClassicDesktop } from '../../test/spacesHub';
import { NetworkLocationProposal, NetworkLocations } from './NetworkLocations';

const { sealValues } = vi.hoisted(() => ({ sealValues: vi.fn() }));
vi.mock('@onemind/ui', async (original) => ({ ...await original<typeof import('@onemind/ui')>(), sealValues }));

const NETWORK = '/v1/storage/network';
const PASSWORD = 'fixture-nas-passphrase';
const SEALED = { alg: 'X25519-AES256GCM', epk: 'fixture', ct: 'fixture' };
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'content-type': 'application/json' } });
const nas = { id: `net-${'a'.repeat(32)}`, generation: `sha256:${'1'.repeat(64)}`, protocol: 'nfs', host: 'nas.example.test', share: '/export/photos', access: 'ro',
  state: 'connected', message: 'Connected, read-only. The box read the share just now.', reason: null, can_disconnect: true, action_id: 'act_1',
  checked_at: '2026-12-29T12:00:00Z', confirmed_at: '2026-12-29T12:00:00Z' };
const answer = (locations: unknown[] = [], extra = {}) => ({ enabled: true, available: true, message: null, locations, limits: ['Not shown in Files yet.'],
  protocols: [{ protocol: 'smb', available: true, message: null }, { protocol: 'nfs', available: true, message: null }], ...extra });

interface Sent { path: string; body: string; key: string | null }
function mount(network: (method: string, path: string) => Response | Promise<Response>, token: 'owner-demo' | 'adult-demo' = 'owner-demo') {
  const sent: Sent[] = [];
  const reads: string[] = [];
  vi.stubGlobal('fetch', withClassicDesktop(vi.fn(async (url: string | URL | Request, init?: RequestInit) => {
    const path = new URL(String(url)).pathname;
    const method = init?.method ?? 'GET';
    if (path === '/v1/secrets/public-key') return json({ alg: 'X25519', key: 'fixture', key_id: 'sk_fixture', sealed_alg: 'X25519-AES256GCM' });
    if (path.startsWith(NETWORK)) {
      if (method === 'POST') sent.push({ path, body: String(init?.body), key: new Headers(init?.headers).get('Idempotency-Key') });
      else reads.push(path);
      return network(method, path);
    }
    if (path === '/v1/storage') return json({ node_id: 'n', enabled: true, available: true, state: 'protected', members: [] });
    return json([]);
  })));
  sealValues.mockResolvedValue(SEALED);
  window.sessionStorage.setItem('onemind.token', token);
  render(<MemoryRouter initialEntries={['/storage']}><SessionProvider deps={{ mock: false, makeApi: () => new MockApi(token), knownPrincipal: () => DEMO_TOKENS[token] }}><App mock={false} /></SessionProvider></MemoryRouter>);
  return { sent, reads };
}
const card = () => screen.findByRole('article', { name: 'Network locations' });
afterEach(() => { vi.unstubAllGlobals(); sealValues.mockReset(); });

it('files a sealed SMB request and leaves the password nowhere', async () => {
  const { sent } = mount((method) => method === 'POST' ? json({ id: 'act_7', state: 'awaiting_approval' }, 202) : json(answer()));
  const user = userEvent.setup();
  const box = within(await card());
  await user.type(await box.findByLabelText('NAS name or IPv4 address'), 'nas.example.test');
  await user.type(box.getByLabelText('Share name'), 'Photos');
  await user.type(box.getByLabelText('NAS user name'), 'fixture-user');
  await user.type(box.getByLabelText('NAS password'), PASSWORD);
  await user.click(box.getByRole('button', { name: 'Ask to connect read-only' }));
  expect(await box.findByText(/Nothing is connected yet/)).toBeVisible();
  expect(box.getByRole('link', { name: 'Review and approve the request' })).toHaveAttribute('href', '/approvals?highlight=act_7');
  expect(sealValues).toHaveBeenCalledWith(expect.objectContaining({ key_id: 'sk_fixture' }), 'storage:network', { smb: { user: 'fixture-user', password: PASSWORD } });
  expect(JSON.parse(sent[0]!.body)).toEqual({ protocol: 'smb', host: 'nas.example.test', share: 'Photos', sealed: SEALED });
  expect(box.getByLabelText('NAS password')).toHaveValue('');
  expect(JSON.stringify([{ ...window.sessionStorage }, { ...window.localStorage }, sent])).not.toContain(PASSWORD);
});

it('repeats an unchanged request with the same key, and a changed one with a new key', async () => {
  let posts = 0;
  const { sent } = mount((method) => {
    if (method !== 'POST') return json(answer());
    return ++posts === 1 ? json({ error: 'policy_refused', message: 'The storage service on this box does not answer.' }, 409) : json({ id: 'act_8' }, 202);
  });
  const user = userEvent.setup();
  const box = within(await card());
  await user.selectOptions(await box.findByLabelText('Protocol'), 'nfs');
  await user.type(box.getByLabelText('NAS name or IPv4 address'), 'nas.example.test');
  await user.type(box.getByLabelText('Export path'), '/export/photos');
  expect(box.queryByLabelText('NAS password')).not.toBeInTheDocument();
  await user.click(box.getByRole('button', { name: 'Ask to connect read-only' }));
  expect(await box.findByText(/does not answer/)).toBeVisible();
  await user.click(box.getByRole('button', { name: 'Ask to connect read-only' }));
  await box.findByText(/Nothing is connected yet/);
  expect(sent[1]!.key).toBe(sent[0]!.key);
  await user.type(box.getByLabelText('NAS name or IPv4 address'), 'other.example.test');
  await user.type(box.getByLabelText('Export path'), '/export/other');
  await user.click(box.getByRole('button', { name: 'Ask to connect read-only' }));
  await waitFor(() => expect(sent).toHaveLength(3));
  expect(sent[2]!.key).not.toBe(sent[0]!.key);
  expect(sealValues).not.toHaveBeenCalled();
});

it('disconnects only the confirmed connection, by its generation', async () => {
  let gone = false;
  const { sent } = mount((method) => {
    if (method === 'POST') { gone = true; return json({ ...nas, state: 'disconnected', message: 'Disconnected.', can_disconnect: false }); }
    return json(answer(gone ? [] : [nas]));
  });
  const user = userEvent.setup();
  const box = within(await card());
  await user.click(await box.findByRole('button', { name: 'Disconnect nas.example.test:/export/photos' }));
  expect(sent).toEqual([]);
  await user.click(box.getByRole('button', { name: 'Confirm disconnect nas.example.test:/export/photos' }));
  expect(await box.findByText('No network location is connected.')).toBeVisible();
  expect(sent.map((s) => [s.path, JSON.parse(s.body)])).toEqual([[`${NETWORK}/${nas.id}/disconnect`, { generation: nas.generation }]]);
});

it('says when a disconnect was not confirmed', async () => {
  const uncertain = { ...nas, state: 'uncertain', message: 'The box did not confirm the last change.' };
  mount((method) => method === 'POST' ? json(uncertain) : json(answer([nas])));
  const user = userEvent.setup();
  const box = within(await card());
  await user.click(await box.findByRole('button', { name: /^Disconnect/ }));
  await user.click(box.getByRole('button', { name: /^Confirm disconnect/ }));
  expect(await box.findByText(/did not confirm that nas.example.test:\/export\/photos is disconnected/)).toBeVisible();
});

it('shows a lost connection, and never calls an old reading connected', async () => {
  let reads = 0;
  mount(() => {
    reads += 1;
    if (reads === 1) return json(answer([{ ...nas, state: 'lost', reason: 'unreachable', message: 'The NAS does not answer.' }]));
    return reads === 2 ? json(answer([nas])) : json({ error: 'unavailable', message: 'node down' }, 503);
  });
  const user = userEvent.setup();
  const box = within(await card());
  expect(await box.findByText('Connection lost')).toBeVisible();
  await user.click(box.getByRole('button', { name: 'Check network locations' }));
  expect(await box.findByText('Connected')).toBeVisible();
  await user.click(box.getByRole('button', { name: 'Check network locations' }));
  expect(await box.findByText(/states below are from the last check/)).toBeVisible();
  expect(box.queryByText('Connected')).not.toBeInTheDocument();
  expect(box.getByText('Not known')).toBeVisible();
});

it('offers nothing while the box cannot connect', async () => {
  const why = 'The storage service is off on this box.';
  mount(() => json(answer([], { enabled: false, available: false, message: why, protocols: ['smb', 'nfs'].map((protocol) => ({ protocol, available: false, message: why })) })));
  const box = within(await card());
  expect(await box.findByText(why)).toBeVisible();
  expect(box.queryByRole('button', { name: 'Ask to connect read-only' })).not.toBeInTheDocument();
});

it('shows the server proof required before using SMB or NFS', async () => {
  const why = 'The box cannot prove which machine answers at a NAS’s address yet.';
  mount(() => json(answer([], { available: false, protocols: ['smb', 'nfs'].map((protocol) => ({ protocol, available: false, message: why })) })));
  const box = within(await card());
  expect(await box.findByText(`SMB 3: ${why}`)).toBeVisible();
  expect(box.getByText(`NFS 4: ${why}`)).toBeVisible();
  expect(box.getByText(/wait until this box can verify the named NAS/)).toBeVisible();
  expect(box.queryByRole('button', { name: 'Ask to connect read-only' })).not.toBeInTheDocument();
});

it('does not even ask the hub for a person who is not an owner', async () => {
  const { reads } = mount(() => json(answer([nas])), 'adult-demo');
  expect(within(await card()).getByText(/Only an owner/)).toBeVisible();
  expect(reads).toEqual([]);
});

const PLAN = `sha256:${'2'.repeat(64)}`;
const asked = { id: 'act_9', plan_sha256: PLAN };
const target = { action_id: 'act_9', plan_sha256: PLAN, protocol: 'smb', host: 'nas.example.test', share: 'Photos', access: 'ro' };
function proposal(answered: () => Promise<unknown>) {
  const call = vi.fn(answered);
  const token = 'owner-demo';
  render(<SessionProvider deps={{ mock: false, makeApi: () => new MockApi(token), knownPrincipal: () => DEMO_TOKENS[token] }}>
    <NetworkLocationProposal client={{ call } as unknown as OneMind} action={asked} />
  </SessionProvider>);
  return call;
}

it('reads the exact target for the owner who approves it', async () => {
  const call = proposal(async () => target);
  expect(await screen.findByText('nas.example.test')).toBeVisible();
  expect(screen.getByText('Photos')).toBeVisible();
  expect(screen.getByText('SMB 3')).toBeVisible();
  expect(call).toHaveBeenCalledWith({ method: 'GET', path: '/v1/storage/network/requests/act_9' });
});

it.each([
  ['another request', { ...target, action_id: 'act_8' }],
  ['another plan', { ...target, plan_sha256: `sha256:${'3'.repeat(64)}` }],
  ['a writable share', { ...target, access: 'rw' }],
])('shows no target when the answer is for %s', async (_what, answered) => {
  proposal(async () => answered);
  expect(await screen.findByText('This request is not valid. Deny it.')).toBeVisible();
  expect(screen.queryByText('nas.example.test')).not.toBeInTheDocument();
});

it('says when the exact target is gone', async () => {
  proposal(async () => { throw new OneMindError(409, 'stale_precondition', 'gone'); });
  expect(await screen.findByText(/exact NAS and share cannot be shown/)).toBeVisible();
});

it('keeps what was typed and its key while the hub does not answer', async () => {
  let down = false;
  const { sent } = mount((method) => {
    if (method === 'POST') { if (!down) { down = true; throw new TypeError('offline'); } return json({ id: 'act_7' }, 202); }
    return down && sent.length < 2 ? json({ error: 'unavailable', message: 'node down' }, 503) : json(answer());
  });
  const user = userEvent.setup();
  const box = within(await card());
  await user.selectOptions(await box.findByLabelText('Protocol'), 'nfs');
  await user.type(box.getByLabelText('NAS name or IPv4 address'), 'nas.example.test');
  await user.type(box.getByLabelText('Export path'), '/export/photos');
  await user.click(box.getByRole('button', { name: 'Ask to connect read-only' }));
  expect(await box.findByText(/did not confirm the request/)).toBeVisible();
  await user.click(box.getByRole('button', { name: 'Check network locations' }));
  expect(await box.findByText(/states below are from the last check/)).toBeVisible();
  expect(box.getByLabelText('NAS name or IPv4 address')).toHaveValue('nas.example.test');
  await user.click(box.getByRole('button', { name: 'Ask to connect read-only' }));
  expect(await box.findByText(/Nothing is connected yet/)).toBeVisible();
  expect(sent).toHaveLength(2);
  expect(sent[1]).toEqual(sent[0]);
});

it('starts a new request when the hub says the old one is over', async () => {
  let posts = 0;
  const { sent } = mount((method) => {
    if (method !== 'POST') return json(answer());
    return ++posts === 1 ? json({ error: 'conflict', reason: 'request_over', message: 'That request is over.' }, 409) : json({ id: 'act_8' }, 202);
  });
  const user = userEvent.setup();
  const box = within(await card());
  await user.selectOptions(await box.findByLabelText('Protocol'), 'nfs');
  await user.type(box.getByLabelText('NAS name or IPv4 address'), 'nas.example.test');
  await user.type(box.getByLabelText('Export path'), '/export/photos');
  await user.click(box.getByRole('button', { name: 'Ask to connect read-only' }));
  expect(await box.findByText(/That request is over\./)).toBeVisible();
  await user.click(box.getByRole('button', { name: 'Ask to connect read-only' }));
  await box.findByText(/Nothing is connected yet/);
  expect(sent[1]!.key).not.toBe(sent[0]!.key);
});

it('withdraws every name and typed field when the hub refuses this person', async () => {
  let refused = false;
  mount((method) => {
    if (method === 'POST') { refused = true; return json({ error: 'permission_denied', message: 'only an owner' }, 403); }
    return refused ? json({ error: 'permission_denied', message: 'only an owner' }, 403) : json(answer([nas]));
  });
  const user = userEvent.setup();
  const box = within(await card());
  await user.click(await box.findByRole('button', { name: /^Disconnect/ }));
  await user.click(box.getByRole('button', { name: /^Confirm disconnect/ }));
  expect(await box.findByText('Only an owner can see and connect network locations.')).toBeVisible();
  expect(box.queryByText(/nas\.example\.test/)).not.toBeInTheDocument();
  expect(box.queryByLabelText('NAS name or IPv4 address')).not.toBeInTheDocument();
});

it('does not take an answer about another connection as this disconnect', async () => {
  mount((method) => method === 'POST'
    ? json({ ...nas, generation: `sha256:${'9'.repeat(64)}`, state: 'disconnected', message: 'Disconnected.', can_disconnect: false }) : json(answer([nas])));
  const user = userEvent.setup();
  const box = within(await card());
  await user.click(await box.findByRole('button', { name: /^Disconnect/ }));
  await user.click(box.getByRole('button', { name: /^Confirm disconnect/ }));
  expect(await box.findByText(/did not confirm that nas.example.test:\/export\/photos is disconnected/)).toBeVisible();
});

function deferred<T>() {
  let resolve!: (value: T) => void;
  let reject!: (reason: Error) => void;
  const promise = new Promise<T>((ok, fail) => { resolve = ok; reject = fail; });
  return { promise, resolve, reject };
}

const refusal = () => new OneMindError(403, 'permission_denied', 'owner only');
const outage = () => new OneMindError(503, 'unavailable', 'temporarily offline');
const previousLocation = { ...nas, state: 'lost' };
const recoveredLocation = { ...nas, host: 'current.example.test' };

function mountCard(call: OneMind['call']) {
  const token = 'owner-demo';
  window.sessionStorage.setItem('onemind.token', token);
  function SwitchSession() {
    const { signIn } = useSignedIn();
    return <button onClick={() => void signIn('owner-next')}>Switch owner session</button>;
  }
  render(<MemoryRouter><SessionProvider deps={{ mock: false, makeApi: () => new MockApi(token), knownPrincipal: () => DEMO_TOKENS[token] }}>
    <NetworkLocations client={{ call } as unknown as OneMind} />
    <SwitchSession />
  </SessionProvider></MemoryRouter>);
}

it.each([
  ['403', refusal()],
  ['locked 401', new OneMindError(401, 'unauthenticated', 'locked', { reason: 'screen_locked' })],
] as const)('keeps names, confirmation time and controls withdrawn after %s and an outage', async (_what, denied) => {
  const older = deferred<unknown>();
  const denial = deferred<unknown>();
  const younger = deferred<unknown>();
  const call = vi.fn()
    .mockResolvedValueOnce(answer([previousLocation]))
    .mockReturnValueOnce(older.promise)
    .mockReturnValueOnce(denial.promise)
    .mockReturnValueOnce(younger.promise)
    .mockRejectedValueOnce(outage())
    .mockResolvedValueOnce(answer([recoveredLocation]));
  mountCard(call);
  const user = userEvent.setup();
  const box = within(await card());
  const check = box.getByRole('button', { name: 'Check network locations' });
  expect(await box.findByText(`Last confirmed: ${nas.confirmed_at}`)).toBeVisible();
  await user.type(box.getByLabelText('NAS name or IPv4 address'), 'draft.example.test');
  await user.click(box.getByRole('button', { name: /^Disconnect/ }));
  await user.click(check);
  await user.click(check);
  await user.click(check);
  await act(async () => { denial.reject(denied); });
  expect(await box.findByText(/Only an owner/)).toBeVisible();
  await act(async () => {
    older.resolve(answer([previousLocation]));
    younger.resolve(answer([previousLocation]));
  });
  expect(box.queryAllByText(/nas\.example\.test|Last confirmed/)).toHaveLength(0);
  await act(async () => { fireEvent.click(check); });
  expect(box.queryAllByText(/nas\.example\.test|Last confirmed/)).toHaveLength(0);
  expect(box.queryByRole('button', { name: /disconnect/i })).not.toBeInTheDocument();
  expect(box.queryByLabelText('NAS name or IPv4 address')).not.toBeInTheDocument();
  await user.click(check);
  expect(await box.findByText('current.example.test:/export/photos')).toBeVisible();
  expect(box.getByLabelText('NAS name or IPv4 address')).toHaveValue('');
  expect(box.queryByRole('button', { name: /^Confirm disconnect/ })).not.toBeInTheDocument();
});

it('ignores a stale refusal after a newer authorized answer', async () => {
  const older = deferred<unknown>();
  mountCard(vi.fn().mockResolvedValueOnce(answer([nas])).mockReturnValueOnce(older.promise)
    .mockResolvedValueOnce(answer([recoveredLocation])));
  const user = userEvent.setup();
  const box = within(await card());
  const check = box.getByRole('button', { name: 'Check network locations' });
  await box.findByText('nas.example.test:/export/photos');
  await user.click(check);
  await user.click(check);
  expect(await box.findByText('current.example.test:/export/photos')).toBeVisible();
  await act(async () => { older.reject(refusal()); });
  expect(box.getByText('current.example.test:/export/photos')).toBeVisible();
  expect(box.queryByText(/Only an owner/)).not.toBeInTheDocument();
});

it('applies a refusal even when a newer check has only reported an outage', async () => {
  const older = deferred<unknown>();
  mountCard(vi.fn().mockResolvedValueOnce(answer([nas])).mockReturnValueOnce(older.promise)
    .mockRejectedValueOnce(outage()));
  const user = userEvent.setup();
  const box = within(await card());
  const check = box.getByRole('button', { name: 'Check network locations' });
  await box.findByText('nas.example.test:/export/photos');
  await user.click(check);
  await user.click(check);
  expect(await box.findByText(/states below are from the last check/)).toBeVisible();
  await act(async () => { older.reject(refusal()); });
  expect(box.queryByText('nas.example.test:/export/photos')).not.toBeInTheDocument();
  expect(box.getByText(/Only an owner/)).toBeVisible();
});

it('does not carry a snapshot or late read into a new session for the same owner', async () => {
  const oldSession = deferred<unknown>();
  const newSession = deferred<unknown>();
  mountCard(vi.fn().mockResolvedValueOnce(answer([nas])).mockReturnValueOnce(oldSession.promise)
    .mockReturnValueOnce(newSession.promise));
  const user = userEvent.setup();
  const box = within(await card());
  await box.findByText('nas.example.test:/export/photos');
  await user.click(box.getByRole('button', { name: 'Check network locations' }));
  await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Switch owner session' })); });
  expect(screen.queryByText('nas.example.test:/export/photos')).not.toBeInTheDocument();
  await act(async () => { oldSession.resolve(answer([nas])); });
  expect(screen.queryByRole('button', { name: /^Disconnect/ })).not.toBeInTheDocument();
  await act(async () => { newSession.resolve(answer([recoveredLocation])); });
  expect(await screen.findByText('current.example.test:/export/photos')).toBeVisible();
});

it('drops a late disconnect result after withdrawal and recovery', async () => {
  const disconnecting = deferred<unknown>();
  const call = vi.fn().mockResolvedValueOnce(answer([nas])).mockReturnValueOnce(disconnecting.promise)
    .mockRejectedValueOnce(refusal()).mockResolvedValueOnce(answer([recoveredLocation]))
    .mockResolvedValue(answer([nas]));
  mountCard(call);
  const user = userEvent.setup();
  const box = within(await card());
  const check = box.getByRole('button', { name: 'Check network locations' });
  await user.click(await box.findByRole('button', { name: /^Disconnect/ }));
  await user.click(box.getByRole('button', { name: /^Confirm disconnect/ }));
  await user.click(check);
  expect(await box.findByText(/Only an owner/)).toBeVisible();
  await user.click(check);
  expect(await box.findByText('current.example.test:/export/photos')).toBeVisible();
  await act(async () => { disconnecting.reject(outage()); });
  expect(call).toHaveBeenCalledTimes(4);
  expect(box.queryByText(/nas\.example\.test/)).not.toBeInTheDocument();
  expect(box.getByRole('button', { name: 'Disconnect current.example.test:/export/photos' })).toBeVisible();
});

it('withdraws the network reading when a connect request is refused', async () => {
  const call = vi.fn().mockResolvedValueOnce(answer([nas])).mockRejectedValueOnce(refusal())
    .mockRejectedValueOnce(outage()).mockResolvedValueOnce(answer([recoveredLocation]));
  mountCard(call);
  const user = userEvent.setup();
  const box = within(await card());
  await user.selectOptions(await box.findByLabelText('Protocol'), 'nfs');
  await user.type(box.getByLabelText('NAS name or IPv4 address'), 'draft.example.test');
  await user.type(box.getByLabelText('Export path'), '/fixture');
  await user.click(box.getByRole('button', { name: 'Ask to connect read-only' }));
  expect(await box.findByText(/Only an owner can see and connect/)).toBeVisible();
  await user.click(box.getByRole('button', { name: 'Check network locations' }));
  expect(box.queryByText('nas.example.test:/export/photos')).not.toBeInTheDocument();
  expect(box.queryByLabelText('NAS name or IPv4 address')).not.toBeInTheDocument();
  await user.click(box.getByRole('button', { name: 'Check network locations' }));
  expect(await box.findByText('current.example.test:/export/photos')).toBeVisible();
});
