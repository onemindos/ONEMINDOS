// SPDX-License-Identifier: Apache-2.0
/**
 * The spatial operations room (issue #817) on the real e2e hub under an emulated Quest Pro (IWER,
 * lib/xr.ts). /spatial opens three read-only windows on an arc: system status, assets and the live
 * event stream (#606, GET /v1/events through @onemind/sdk). The spec raises a new event on the hub (an
 * app request, denied again at the end) and the event window shows it; a layout moved, resized and
 * saved on the device is restored after leaving the room and entering it again, including across an
 * immersive session. Assertions are on page state, never on frame rates: holding the frame budget is
 * the device proof on a real Quest Pro that the pull request asks the founder for.
 */
import { randomUUID } from 'node:crypto';
import { expect, test, type Locator, type Page } from '@playwright/test';
import { hubEnv, type HubEnv } from '../lib/env';
import { Hub, type Action, type NodeRecord } from '../lib/hub';
import { signIn } from '../lib/session';
import { emulateHeadset, exitFromHeadset, headsetSession } from '../lib/xr';

const env = hubEnv();
const E = env as HubEnv;
test.skip('missing' in env, 'missing' in env ? env.missing : '');

/** Writes the page makes: the room is read-only, its layout lives in browser storage. */
function recordWrites(page: Page): string[] {
  const writes: string[] = [];
  page.on('request', r => { if (!['GET', 'HEAD', 'OPTIONS'].includes(r.method())) writes.push(`${r.method()} ${new URL(r.url()).pathname}`); });
  return writes;
}

async function openRoom(page: Page) {
  await emulateHeadset(page, 'metaQuestPro');
  await signIn(page, E.ownerToken);
  await page.goto('/spatial');
  await expect(page.getByRole('heading', { name: 'Operations room' })).toBeVisible();
}

const room = (page: Page, name: string) => page.getByRole('region', { name, exact: true });
async function place(w: Locator) {
  const [angle, lift, width, height] = await Promise.all(['angle', 'lift', 'width', 'height'].map(k => w.getAttribute(`data-${k}`)));
  return { angle: Number(angle), lift: Number(lift), width: Number(width), height: Number(height) };
}

test('opens three windows with the hub status and assets, and the event window shows a new hub event', async ({ page, request }) => {
  const hub = new Hub(request, E.url, E.ownerToken);
  const [instance, nodes] = await Promise.all([hub.get<{ name: string }>('/v1/instance'), hub.nodes()]);
  const writes = recordWrites(page);
  await openRoom(page);

  const status = room(page, 'System status'), assets = room(page, 'Assets'), events = room(page, 'Live events');
  for (const w of [status, assets, events]) await expect(w).toBeVisible();
  expect((await place(status)).angle).toBeLessThan(0);
  expect((await place(assets)).angle).toBe(0);
  expect((await place(events)).angle).toBeGreaterThan(0);
  await expect(status).toContainText(instance.name);
  await expect(assets).toContainText((nodes as NodeRecord[])[0].hostname);

  await expect(events).toContainText('Live: new events appear here');
  await expect(events.locator('li[data-type="action.requested"]')).toHaveCount(0);
  // Raise a new event on the hub: an app request (it waits for an owner; denied again below).
  const created = await request.post(`${E.url}/v1/actions`, {
    headers: { Authorization: `Bearer ${E.ownerToken}` },
    data: { type: 'app.install', params: { app_id: E.app }, idempotency_key: randomUUID(), expires_at: new Date(Date.now() + 3_600_000).toISOString() },
  });
  expect([200, 201]).toContain(created.status());
  const action = (await created.json()) as Action;
  try {
    await expect(events.locator('li[data-type="action.requested"]')).toHaveCount(1, { timeout: 20_000 });
  } finally {
    const denied = await request.post(`${E.url}/v1/actions/${encodeURIComponent(action.id)}/deny`, { headers: { Authorization: `Bearer ${E.ownerToken}` } });
    expect(denied.status(), 'deny the request the spec raised').toBe(200);
  }
  await expect(events.locator('li[data-type="action.state_changed"]').first()).toBeVisible({ timeout: 20_000 });
  for (const name of [/approve/i, /deny/i, /install/i]) await expect(page.getByRole('button', { name })).toHaveCount(0);
  expect(writes, 'the room never writes to the hub').toEqual([]);
});

test('a moved, resized and saved layout restores after leaving the room and after an immersive session', async ({ page }) => {
  await openRoom(page);
  const events = room(page, 'Live events');
  const before = await place(events);
  await page.getByRole('button', { name: 'Turn Live events right' }).click();
  await page.getByRole('button', { name: 'Turn Live events right' }).click();
  await page.getByRole('button', { name: 'Raise Live events' }).click();
  await page.getByRole('button', { name: 'Widen Live events' }).click();
  const moved = { ...before, angle: before.angle + 10, lift: before.lift - 20, width: before.width + 40 };
  expect(await place(events)).toEqual(moved);
  await page.getByRole('button', { name: 'Save layout' }).click();
  await expect(page.getByText('Layout saved on this device.')).toBeVisible();

  // Leave the room and come back: the saved layout is restored.
  await page.goto('/settings/about');
  await page.goto('/spatial');
  await expect(page.getByText('Saved layout restored.')).toBeVisible();
  expect(await place(room(page, 'Live events'))).toEqual(moved);

  // Through an immersive session and out of it again, the layout stays.
  await page.getByRole('button', { name: 'Enter VR' }).click();
  await expect.poll(() => headsetSession(page)).toEqual({ active: true, blendMode: 'opaque' });
  await exitFromHeadset(page);
  await expect.poll(() => headsetSession(page)).toEqual({ active: false, blendMode: null });
  await page.reload();
  await expect(page.getByText('Saved layout restored.')).toBeVisible();
  expect(await place(room(page, 'Live events'))).toEqual(moved);
});
