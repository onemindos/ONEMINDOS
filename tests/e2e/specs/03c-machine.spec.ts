// SPDX-License-Identifier: Apache-2.0
import { expect, test } from '@playwright/test';
import { hubEnv, type HubEnv } from '../lib/env';
import { skipUnlessExpected } from '../lib/expected';
import { Hub, paced } from '../lib/hub';
import { signIn } from '../lib/session';

const env = hubEnv();
const E = env as HubEnv;
skipUnlessExpected('missing' in env, 'missing' in env ? env.missing : '');
skipUnlessExpected(process.env.E2E_DISPOSABLE_HUB !== '1', 'E2E_DISPOSABLE_HUB is not 1: requires a disposable fabric hub from the test harness');
test.use({ screenshot: 'off', video: 'off', trace: 'off' });

test('Add a machine issues a one-time worker join ticket tied to this box', async ({ page, request }) => {
  const hub = new Hub(request, E.url, E.ownerToken);
  await signIn(page, E.ownerToken);
  await page.goto('/add-machine');
  await page.getByRole('button', { name: 'Add a device' }).click();
  const dialog = page.getByRole('dialog', { name: 'Add a device' });
  const created = page.waitForResponse((r) => r.request().method() === 'POST' &&
    new URL(r.url()).pathname === '/v1/fabric/join-tickets');
  await dialog.getByRole('button', { name: /A OneMind machine that runs apps/ }).click();
  const result = await created;
  expect(result.status()).toBe(201);
  const { ticket_id, hub_ca_sha256, one_time } = (await result.json()) as {
    ticket_id: string; hub_ca_sha256: string; one_time: { join_code: string };
  };
  try {
    await expect(dialog.getByText(/one use/)).toBeVisible();
    expect((await dialog.locator('[aria-label="Join code"]').textContent()) === one_time.join_code).toBe(true);
    expect((await hub.get<{ ca_sha256: string }>('/v1/tls')).ca_sha256).toBe(hub_ca_sha256);
    const list = await hub.get<Array<{ ticket_id: string; role: string; used_by_node_id: string | null }>>('/v1/fabric/join-tickets');
    expect(list.find((t) => t.ticket_id === ticket_id)).toMatchObject({ role: 'worker', used_by_node_id: null });
    expect(JSON.stringify(list).includes(one_time.join_code)).toBe(false);
    await dialog.getByRole('button', { name: 'Done' }).click();
    await expect(dialog).toBeHidden();
  } finally {
    const revoked = await paced(() => request.delete(`${E.url}/v1/fabric/join-tickets/${ticket_id}`, {
      headers: { Authorization: `Bearer ${E.ownerToken}` },
    }));
    expect(revoked.status()).toBe(204);
  }
});
