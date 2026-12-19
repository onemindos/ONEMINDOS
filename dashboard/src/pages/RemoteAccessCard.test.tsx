// SPDX-License-Identifier: Apache-2.0
// Settings > Remote access agrees with its owner API (founder 2026-12-14): the page sends only the API's fields and
// methods, reads only what the API answers, and says each refusal of remoteAccess.agreement.json in the same words.
// core/tests/test_remote_access_agreement.py checks the same file against the real API.
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { afterEach, describe, expect, it, vi } from 'vitest';
import agreement from './remoteAccess.agreement.json';
import { METHODS, RemoteAccessCard } from './RemoteAccessCard';

const SPEC = JSON.parse(Object.values(import.meta.glob('../../../sdk/openapi/onemind-v1.json', { query: '?raw', import: 'default', eager: true }) as Record<string, string>)[0] ?? '{}');
const BODY = SPEC.components.schemas.ReachBody;

const state = vi.hoisted(() => ({ role: 'owner' }));
vi.mock('../session', () => ({ useSignedIn: () => ({ token: 'fixture', mock: false }), useSession: () => ({ signOut: vi.fn() }) }));
vi.mock('../shell/Shell', () => ({ useShell: () => ({ role: state.role }) }));
afterEach(() => vi.unstubAllGlobals());

const OFF = { mode: 'off', away: {}, params: {}, updated_at: null, status: { state: 'off', detail: 'Remote access is off.', last_handshake: null, last_check_passed: null } };

// The API's own error body (core errors.py error_response): flat error, message and reason.
const refusal = (r: { status: number; error: string; reason: string | null }) =>
  Response.json({ error: r.error, message: 'refused', ...(r.reason ? { reason: r.reason } : {}) }, { status: r.status });

type Sent = { path: string; method: string; body?: Record<string, unknown> };
function serve(view: Record<string, unknown>, answer?: (s: Sent) => Response) {
  const sent: Sent[] = [];
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    const s: Sent = { path: new URL(String(url)).pathname, method: init?.method ?? 'GET', ...(init?.body ? { body: JSON.parse(String(init.body)) } : {}) };
    sent.push(s);
    expect(['/v1/mesh/reach', '/v1/mesh/reach/test']).toContain(s.path); // the owner API, and nothing else
    if (s.method === 'POST' && answer) return answer(s);
    return Response.json(view);
  }));
  render(<MemoryRouter><RemoteAccessCard /></MemoryRouter>);
  return sent;
}

async function choose(method: string, pairing?: string) {
  const user = userEvent.setup();
  await user.click(await screen.findByRole('radio', { name: new RegExp(METHODS.find((m) => m.id === method)?.label ?? method) }));
  if (pairing) await user.type(screen.getByLabelText(/Pairing text/), pairing);
  await user.click(screen.getByRole('button', { name: 'Turn on' }));
}

describe('the page and the API agree', () => {
  it('offers exactly the agreed methods, each one the API takes, with no default', async () => {
    state.role = 'owner';
    expect(METHODS.map((m) => m.id)).toEqual(agreement.methods);
    for (const m of agreement.methods) expect(BODY.properties.mode.enum).toContain(m);
    for (const f of agreement.body_fields) expect(Object.keys(BODY.properties)).toContain(f);
    serve(OFF);
    for (const r of await screen.findAllByRole('radio')) expect(r).not.toBeChecked();
    expect(screen.getAllByRole('radio')).toHaveLength(agreement.methods.length);
    expect(screen.getByRole('button', { name: 'Turn on' })).toBeDisabled();
  });

  it('sends only the agreed body fields, and files a request that waits for the passkey', async () => {
    state.role = 'owner';
    const sent = serve(OFF, () => Response.json({ id: 'act1', type: 'mesh.reach.set', state: 'awaiting_approval' }, { status: 202 }));
    await choose('relay', agreement.pairing);
    await waitFor(() => expect(sent.filter((s) => s.method === 'POST')).toHaveLength(1));
    const body = sent.find((s) => s.method === 'POST')!.body!;
    expect(body).toEqual({ mode: 'relay', relay_pairing: agreement.pairing });
    for (const k of Object.keys(body)) expect(agreement.body_fields).toContain(k);
    expect(await screen.findByText(/approve it in Approvals with your passkey/)).toBeVisible();
    expect(screen.getByRole('link', { name: 'Open in Approvals' })).toBeVisible();
  });

  it.each(agreement.refusals.filter((r) => r.who === 'owner' && agreement.methods.includes(r.send.mode)))('says the $name refusal in the agreed words', async (r) => {
    state.role = 'owner';
    const sent = serve(OFF, () => refusal(r));
    await choose(r.send.mode, (r.send as { relay_pairing?: string }).relay_pairing);
    expect(await screen.findByRole('alert')).toHaveTextContent(r.page);
    expect(sent.find((s) => s.method === 'POST')!.body).toEqual(r.send);
  });

  it('says the wrong-method refusal in the agreed words, and never offers that method', async () => {
    state.role = 'owner';
    const r = agreement.refusals.find((x) => x.name === 'wrong_method')!;
    expect(agreement.methods).not.toContain(r.send.mode);
    expect(BODY.properties.mode.enum).not.toContain(r.send.mode);
    serve(OFF, () => refusal(r));
    await choose('port_forward');
    expect(await screen.findByRole('alert')).toHaveTextContent(r.page);
  });

  it('shows a non-owner the state and the agreed words, with no controls; a 403 from the API says the same', async () => {
    const r = agreement.refusals.find((x) => x.name === 'not_owner')!;
    state.role = 'adult';
    serve(OFF);
    expect(await screen.findByText(r.page)).toBeVisible();
    expect(screen.queryByRole('radio')).toBeNull();
    expect(screen.queryByRole('button')).toBeNull();
    // The role on the screen can be stale: the API's own refusal reads the same.
    state.role = 'owner';
    document.body.innerHTML = '';
    serve(OFF, () => refusal(r));
    await choose('port_forward');
    expect(await screen.findByRole('alert')).toHaveTextContent(r.page);
  });

  it('reads the agreed view fields: state, the last handshake and the last outside check', async () => {
    state.role = 'owner';
    for (const f of agreement.view_fields) expect(f.split('.')[0]).toMatch(/^(mode|params|status)$/);
    serve({ ...OFF, mode: 'relay', params: { mode: 'relay' }, updated_at: '2026-12-14T05:00:00Z',
      status: { state: 'on', detail: 'The link to your relay is up.', last_handshake: '2026-12-14T05:00:00Z', last_check_passed: '2026-12-14T05:01:00Z' } });
    expect(await screen.findByText('On')).toBeVisible();
    expect(screen.getByText(/The link to your relay is up/)).toBeVisible();
    expect(screen.getByText(/Last handshake with your relay/)).toBeVisible();
    expect(screen.getByText(/Last outside check that passed/)).toBeVisible();
    for (const s of agreement.states) expect(['off', 'connecting', 'on']).toContain(s);
  });

  it('turns off at once and says what was closed, or what is still open', async () => {
    state.role = 'owner';
    const on = { ...OFF, mode: 'port_forward', status: { ...OFF.status, state: 'on', detail: 'Your router forwards the mesh ports.' } };
    const sent = serve(on, () => Response.json({ ...OFF, closed: {
      router: { state: 'still_there', detail: 'Your router still lists TCP 8444.' }, firewall: { state: 'ok' }, relay_link: { state: 'ok' } } }));
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Turn off' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Your router still lists TCP 8444.');
    expect(sent.find((s) => s.method === 'POST')!.body).toEqual({ mode: 'off' });
  });

  it('runs the live test through the API and shows each check', async () => {
    state.role = 'owner';
    const on = { ...OFF, mode: 'relay', status: { ...OFF.status, state: 'connecting', detail: 'The box is dialing your relay.' } };
    const sent = serve(on, () => Response.json({ mode: 'relay', result: 'blocked', detail: 'At least one piece is missing; see each check.',
      checks: [{ id: 'name', state: 'ok', detail: 'relay.example.net points to a public address.' }, { id: 'box_answers', state: 'fail', detail: 'Nothing answered.' }],
      proof: 'The final proof is a phone on mobile data.' }));
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Run the live test' }));
    expect(await screen.findByText('Nothing answered.')).toBeVisible();
    expect(sent.find((s) => s.method === 'POST')!.path).toBe('/v1/mesh/reach/test');
  });
});
