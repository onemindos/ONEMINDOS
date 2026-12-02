// SPDX-License-Identifier: Apache-2.0
/**
 * Golden-path steps that depend on streams not merged yet. Each one checks whether its route is in
 * /openapi.json (contract §12 "Compatibility": a §12 route exists only once its module ships) or its
 * name is in GET /v1/instance `features` (§12.1), and is skipped with the reason until then. When a
 * stream lands, its step runs here without anyone editing the suite; the owning stream then deepens it.
 */
import { execFileSync } from 'node:child_process';
import { randomBytes } from 'node:crypto';
import { expect, test, type APIRequestContext } from '@playwright/test';
import { verifyChain } from '../lib/audit';
import { APPROVE_TIMEOUT_MS, hubEnv, type HubEnv } from '../lib/env';
import { skipUnlessExpected } from '../lib/expected';
import { Hub } from '../lib/hub';

test.describe.configure({ mode: 'serial' });

const env = hubEnv();
const E = env as HubEnv;
skipUnlessExpected('missing' in env, 'missing' in env ? env.missing : '');

let paths = new Set<string>();
let features: string[] = [];

test.beforeAll(async ({ request }) => {
  const hub = new Hub(request, E.url, E.ownerToken);
  paths = await hub.openapiPaths();
  features = (await hub.get<{ features?: string[] }>('/v1/instance')).features ?? [];
});

function hubFor(request: APIRequestContext, token = E.ownerToken) {
  return new Hub(request, E.url, token);
}

test('open the installed app through the box app proxy', async ({ request }) => {
  test.skip(!features.includes('app-proxy'), 'not merged yet: mesh and app proxy (CORE-NET-P1, networking stream)');
  const hub = hubFor(request);
  await hub.requestAndApprove('app.install', E.app, APPROVE_TIMEOUT_MS);
  try {
    const row = (await hub.apps()).find((a) => a.id === E.app) as unknown as { url?: string; open_url?: string };
    const url = row.url ?? row.open_url;
    expect(url, 'an installed app has the URL the proxy serves it at').toBeTruthy();
    // Signed out, the hub edge must not hand out the app (§12.6 forward-auth: sign-in or 403).
    const anon = await request.get(url!, { maxRedirects: 0, ignoreHTTPSErrors: true });
    expect([302, 303, 307, 401, 403]).toContain(anon.status());
  } finally {
    await hub.requestAndApprove('app.remove', E.app, APPROVE_TIMEOUT_MS);
  }
});

test('GET /v1/me names the owner and the agent correctly (§12.6)', async ({ request }) => {
  expect(paths.has('/v1/me'), '/v1/me is mounted on every gateway').toBe(true);
  const me = await hubFor(request).get<{ principal: { kind: string; role: string }; capabilities: string[] }>('/v1/me');
  expect(me.principal).toMatchObject({ kind: 'person', role: 'owner' });
  expect(me.capabilities).toContain('can_approve');
  if (E.agentToken) {
    const a = await hubFor(request, E.agentToken).get<{ principal: { kind: string }; capabilities: string[] }>('/v1/me');
    expect(a.principal.kind).toBe('agent');
    expect(a.capabilities).not.toContain('can_approve');
  }
});

test('the first owner confirms the recovery kit and is offered a passkey (§12.6, D-034)', async ({ request }) => {
  test.skip(
    !paths.has('/v1/auth/setup') || !paths.has('/v1/auth/passkeys/register/options'),
    'not merged yet: owner passkeys and passkey-signed approvals (CORE-SEC-2, F-2); household accounts (CORE-SEC-10)',
  );
  const hub = hubFor(request);
  // A static token never changes sign-in credentials (§12.6); it may only create the first owner.
  const refused = await hub.postAs(E.ownerToken, '/v1/auth/passkeys/register/options', {});
  expect(refused.status).toBe(403);
  // A fresh password per run, kept only in memory: nothing here reaches a file, a log or an artifact.
  const password = randomBytes(24).toString('base64url');
  const setup = await hub.postAs(E.ownerToken, '/v1/auth/setup', { username: 'e2e-owner', password, client: 'cli' });
  expect(setup.status, 'first-owner setup requires a fresh hub').toBe(201);
  const session = (setup.body as { access_token: string }).access_token;
  expect(session).toBeTruthy();

  const owner = hubFor(request, session);
  const me = await owner.get<{ principal: { kind: string; role: string }; session: unknown; setup_pending: boolean }>('/v1/me');
  expect(me.principal).toMatchObject({ kind: 'person', role: 'owner' });
  expect(me.session).toBeTruthy();
  expect(me.setup_pending).toBe(true);
  const r = await hub.postAs(session, '/v1/auth/passkeys/register/options', {});
  expect(r.status).toBe(200);
  expect(JSON.stringify(r.body)).toContain('challenge');

  // Keep the throwaway kit in memory for the save confirmation.
  const kit = await hub.postAs(session, '/v1/auth/setup/kit');
  expect(kit.status).toBe(200);
  const { recovery_code } = kit.body as { recovery_code: string };
  const finish = await hub.postAs(session, '/v1/auth/setup/finish', { saved: true, method: 'download', recovery_code });
  expect(finish.status).toBe(204);
  expect((await hub.postAs(session, '/v1/auth/logout', {})).status).toBe(204);
  expect((await hub.postAs(session, '/v1/auth/passkeys/register/options', {})).status).toBe(401);
  const status = await request.get(`${E.url}/v1/auth/setup/status`);
  expect(status.status()).toBe(200);
  expect(await status.json()).toMatchObject({ state: 'ready' });

  if (E.auditFetch) {
    const audit = execFileSync(E.auditFetch, { encoding: 'utf8', maxBuffer: 64 * 1024 * 1024 });
    const chain = verifyChain(audit);
    expect(chain.problem, `audit chain broke at line ${chain.firstBadLine}`).toBeUndefined();
    expect(chain.ok).toBe(true);
  }
});

test('the box CA is published for pairing (§12.7, F-1)', async ({ request }) => {
  expect(paths.has('/v1/tls'), '/v1/tls is mounted on every gateway').toBe(true);
  const tls = await hubFor(request).get<{ ca_sha256: string; names: string[] }>('/v1/tls');
  expect(tls.ca_sha256).toMatch(/^[0-9a-f]{64}$/);
  expect(tls.names).toContain('onemind.local');
});

test('the events stream answers with server-sent events (§12.8)', async () => {
  expect(paths.has('/v1/events'), '/v1/events is mounted on every gateway').toBe(true);
  const ctl = new AbortController();
  const timer = setTimeout(() => ctl.abort(), 20_000);
  try {
    const r = await fetch(`${E.url}/v1/events`, {
      headers: { Authorization: `Bearer ${E.ownerToken}`, Accept: 'text/event-stream' },
      signal: ctl.signal,
    });
    expect(r.status).toBe(200);
    expect(r.headers.get('content-type')).toContain('text/event-stream');
  } finally {
    clearTimeout(timer);
    ctl.abort();
  }
});

test('alerts are listed (§12.14)', async ({ request }) => {
  expect(paths.has('/v1/alerts'), '/v1/alerts is mounted on every gateway').toBe(true);
  expect(Array.isArray(await hubFor(request).get<unknown[]>('/v1/alerts'))).toBe(true);
});

test('backup status is reported (§12.12)', async ({ request }) => {
  // The route exists on every gateway (backups on or off); with no agent it answers health
  // "not_configured" and setup blocked on the emergency kit, never an error.
  expect(paths.has('/v1/backups/status')).toBe(true);
  const s = await hubFor(request).get<{ health: string; copies: number; setup: { blocking: string[] } }>('/v1/backups/status');
  expect(typeof s.health).toBe('string');
  expect(typeof s.copies).toBe('number');
  expect(Array.isArray(s.setup.blocking)).toBe(true);
});
