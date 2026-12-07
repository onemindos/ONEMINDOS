// SPDX-License-Identifier: Apache-2.0
import { randomUUID } from 'node:crypto';
import { expect, test } from '@playwright/test';
import { hubEnv, type HubEnv } from '../lib/env';
import { skipUnlessExpected } from '../lib/expected';
import { paced } from '../lib/hub';
import { signIn } from '../lib/session';

const env = hubEnv();
const E = env as HubEnv;
skipUnlessExpected('missing' in env, 'missing' in env ? env.missing : '');
skipUnlessExpected(process.env.E2E_DISPOSABLE_HUB !== '1', 'E2E_DISPOSABLE_HUB is not 1: requires a disposable agent and owner from the test harness');
test.use({ screenshot: 'off', video: 'off', trace: 'off' });

const nodeAccess = (token: string) => paced(() => fetch(new URL('/v1/nodes', E.url), {
  headers: { Authorization: `Bearer ${token}` },
}));

test('owner creates a reader agent token and revoking it immediately removes access', async ({ page, request }) => {
  const name = `e2e-${randomUUID()}`;
  await signIn(page, E.ownerToken);
  await page.goto('/settings/agents');
  await page.getByRole('button', { name: 'Create a token' }).click();
  const dialog = page.getByRole('dialog', { name: 'Create a token' });
  await dialog.getByLabel('Token name').fill(name);
  await dialog.getByLabel('For an AI agent').check();
  await dialog.getByLabel('Agent name').fill(name);
  const created = page.waitForResponse((r) => r.request().method() === 'POST' && new URL(r.url()).pathname === '/v1/tokens');
  await dialog.getByRole('button', { name: 'Create a token' }).click();
  const response = await created;
  expect(response.status()).toBe(201);
  const { id, one_time, scopes } = (await response.json()) as {
    id: string; one_time: { token: string }; scopes: string[];
  };
  try {
    await expect(dialog.getByText(/It is shown once/)).toBeVisible();
    expect((await dialog.locator('code').textContent()) === one_time.token).toBe(true);
    await dialog.getByRole('button', { name: 'Done' }).click();
    expect(scopes).toContain('nodes:read');
    expect(scopes).not.toContain('*');
    expect((await nodeAccess(one_time.token)).status).toBe(200);
    await page.getByRole('button', { name: `Revoke ${name}`, exact: true }).click();
    await expect(page.getByRole('row').filter({ hasText: name })).toHaveCount(0);
    expect((await nodeAccess(one_time.token)).status).toBe(401);
  } finally {
    const cleanup = await paced(() => request.delete(`${E.url}/v1/tokens/${id}`, {
      headers: { Authorization: `Bearer ${E.ownerToken}` },
    }));
    expect([204, 404]).toContain(cleanup.status());
  }
});

test('owner stops and resumes live agent requests without losing owner access', async ({ page, request }) => {
  skipUnlessExpected(!E.agentToken, 'E2E_AGENT_TOKEN_FILE is not set: requires the disposable agent credential from the test harness');
  const agent = E.agentToken!;
  await signIn(page, E.ownerToken);
  await page.goto('/settings/agents');
  const card = page.getByRole('article', { name: 'Agent kill switch' });
  await expect(card).toContainText('Agents running');
  expect((await nodeAccess(agent)).status).toBe(200);
  try {
    await card.getByRole('button', { name: 'Stop all AI agents' }).click();
    await page.getByRole('alertdialog', { name: 'Stop all AI agents?' }).getByRole('button', { name: 'Stop agents', exact: true }).click();
    await expect(card).toContainText('All agents stopped');
    const blocked = await nodeAccess(agent);
    expect(blocked.status).toBe(403);
    expect(await blocked.json()).toMatchObject({ reason: 'agents_stopped' });
    expect((await nodeAccess(E.ownerToken)).status).toBe(200);
    await card.getByRole('button', { name: 'Resume AI agents' }).click();
    await page.getByRole('alertdialog', { name: 'Resume AI agents?' }).getByRole('button', { name: 'Resume agents', exact: true }).click();
    await expect(card).toContainText('Agents running');
    expect((await nodeAccess(agent)).status).toBe(200);
  } finally {
    const restored = await paced(() => request.put(`${E.url}/v1/agents/kill-switch`, {
      headers: { Authorization: `Bearer ${E.ownerToken}` }, data: { on: false, reason: 'Disposable E2E cleanup' },
    }));
    expect(restored.status()).toBe(200);
  }
});
