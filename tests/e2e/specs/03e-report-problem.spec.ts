// SPDX-License-Identifier: Apache-2.0
/**
 * Report a problem, on a real hub: the owner opens the button that sits on every page, types one line (with the
 * owner's own token and a join code planted in it), and the hub keeps the report in the owner-only inbox. The
 * stored report carries the page, the last dashboard actions, a JPEG of the dashboard view drawn by the browser
 * and the hub's recent log lines, and none of the planted secrets. Only the owner may read it.
 */
import { expect, test } from '@playwright/test';
import { hubEnv, type HubEnv } from '../lib/env';
import { skipUnlessExpected } from '../lib/expected';
import { Hub, paced } from '../lib/hub';
import { signIn } from '../lib/session';

const env = hubEnv();
const E = env as HubEnv;
skipUnlessExpected('missing' in env, 'missing' in env ? env.missing : '');
// The line typed below holds the owner token: no screenshot, video or trace of this spec is kept.
test.use({ screenshot: 'off', video: 'off', trace: 'off' });

interface Report {
  id: string; summary: string; route: string; screenshot: string | null;
  actions: Array<{ kind: string; target: string }>;
  hub: { logs: Array<{ message: string }>; errors: Array<{ message: string }> };
}

test('the owner files a problem report from any page; it is kept on the hub, redacted, owner only', async ({ page, request }) => {
  const hub = new Hub(request, E.url, E.ownerToken);
  await signIn(page, E.ownerToken);
  await page.goto('/settings');
  await page.getByRole('button', { name: 'Report a problem' }).click();
  const dialog = page.getByRole('dialog', { name: 'Report a problem' });
  const field = dialog.getByLabel('What went wrong?');
  // Set through the native setter (see lib/session.ts signIn): fill() would write the token into the report.
  await field.evaluate((el, token) => {
    const input = el as HTMLInputElement;
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!.call(input, `e2e settings froze; token ${token}; join 7KQ4-M2XP-9D3F; Authorization: Bearer ${token}`);
    input.dispatchEvent(new Event('input', { bubbles: true }));
  }, E.ownerToken);
  const filed = page.waitForResponse((r) => r.request().method() === 'POST' && new URL(r.url()).pathname === '/v1/system/reports');
  await dialog.getByRole('button', { name: 'Save report' }).click();
  const answer = await filed;
  expect(answer.status()).toBe(201);
  const { id } = (await answer.json()) as { id: string };
  await expect(page.getByText('Report saved on your hub')).toBeVisible();

  const report = await hub.get<Report>(`/v1/system/reports/${id}`);
  const text = JSON.stringify(report);
  expect(text.includes(E.ownerToken), 'the owner token is not in the report').toBe(false);
  expect(text.includes('7KQ4-M2XP-9D3F'), 'the join code is not in the report').toBe(false);
  expect(report.summary).toContain('e2e settings froze');
  expect(report.summary).toContain('[redacted]');
  expect(report.route).toBe('/settings');
  expect(report.actions.some((a) => a.kind === 'navigate' && a.target === '/settings')).toBe(true);
  expect(report.screenshot ?? '', 'the browser drew the dashboard view').toMatch(/^data:image\/jpeg;base64,/);
  expect(Array.isArray(report.hub.logs) && Array.isArray(report.hub.errors)).toBe(true);
  const list = await hub.get<{ reports: Array<{ id: string }> }>('/v1/system/reports');
  expect(list.reports.map((r) => r.id)).toContain(id);

  for (const path of ['/v1/system/reports', `/v1/system/reports/${id}`]) {
    expect((await paced(() => request.get(`${E.url}${path}`))).status(), `${path} without a token`).toBe(401);
    if (E.agentToken) {
      expect((await paced(() => request.get(`${E.url}${path}`, { headers: { Authorization: `Bearer ${E.agentToken}` } }))).status(),
        `${path} as the agent`).toBe(403);
    }
  }
});
