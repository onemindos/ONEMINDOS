// SPDX-License-Identifier: Apache-2.0
import { expect, test } from '@playwright/test';
import { APPROVE_TIMEOUT_MS, hubEnv, type HubEnv } from '../lib/env';
import { expectedSkipReason, skipUnlessExpected } from '../lib/expected';
import { Hub } from '../lib/hub';
import { signIn } from '../lib/session';

const env = hubEnv();
const E = env as HubEnv;
const destination = process.env.E2E_BACKUP_DESTINATION_ID;
skipUnlessExpected('missing' in env, 'missing' in env ? env.missing : '');
skipUnlessExpected(process.env.E2E_DISPOSABLE_HUB !== '1', 'E2E_DISPOSABLE_HUB is not 1');
const TITLE = 'owner approves a whole-box backup and the report references its Restic snapshot';
// The standard installer VM has no real Restic destination: this is a named, expected skip (lib/expected-skips.json),
// and the harness fails the run if it skips under any other name or fails when it does run.
test.skip(!destination, expectedSkipReason('03d-backup.spec.ts', TITLE));

test(TITLE, async ({ page, request }) => {
  const hub = new Hub(request, E.url, E.ownerToken);
  const targets = await hub.get<Array<{ id: string; primary: boolean }>>('/v1/backups/destinations');
  expect(targets).toContainEqual(expect.objectContaining({ id: destination, primary: true }));
  await signIn(page, E.ownerToken);
  await page.goto('/backups');
  await page.getByRole('button', { name: 'Request backup', exact: true }).click();
  const dialog = page.getByRole('alertdialog', { name: 'Request a whole-box backup' });
  await dialog.getByRole('button', { name: 'Send request', exact: true }).click();
  await page.getByRole('link', { name: 'Open request in Approvals' }).click();
  await expect(page).toHaveURL(/\/approvals\?highlight=/);
  const id = new URL(page.url()).searchParams.get('highlight')!;
  expect(await hub.get(`/v1/actions/${id}`)).toMatchObject({ type: 'backup.run', state: 'awaiting_approval' });
  const card = page.getByRole('article', { name: 'Back up now', exact: true }).filter({ hasText: 'awaiting approval' });
  await card.getByRole('button', { name: 'Approve Back up now', exact: true }).click();
  await expect.poll(async () => (await hub.get<{ state: string }>(`/v1/actions/${id}`)).state,
    { timeout: APPROVE_TIMEOUT_MS }).toBe('succeeded');

  type Run = { id: string; action_id: string; state: string; units: Array<{ state: string; snapshot_id?: string }> };
  const run = (await hub.get<Run[]>('/v1/backups/runs')).find((row) => row.action_id === id);
  expect(run).toMatchObject({ state: 'succeeded' });
  expect(run!.units).toContainEqual(expect.objectContaining({ state: 'succeeded', snapshot_id: expect.stringMatching(/^[0-9a-f]{8,64}$/) }));
  await page.goto('/backups');
  await expect(page.getByText(run!.id, { exact: true })).toBeVisible();
});
