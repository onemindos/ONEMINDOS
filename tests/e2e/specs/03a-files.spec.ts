// SPDX-License-Identifier: Apache-2.0
import { randomUUID } from 'node:crypto';
import { expect, test, type Page } from '@playwright/test';
import { hubEnv, type HubEnv } from '../lib/env';
import { skipUnlessExpected } from '../lib/expected';
import { signIn } from '../lib/session';

const env = hubEnv();
const E = env as HubEnv;
skipUnlessExpected('missing' in env, 'missing' in env ? env.missing : '');
skipUnlessExpected(process.env.E2E_DISPOSABLE_HUB !== '1', 'E2E_DISPOSABLE_HUB is not 1: requires disposable Files storage in the installer VM');
// The one-time link is a bearer secret, visible in the dialog. Keep it out of every reporter artifact.
test.use({ screenshot: 'off', video: 'off', trace: 'off' });

async function decide(page: Page, id: string): Promise<void> {
  await page.getByRole('button', { name: `Review request ${id}`, exact: true }).click();
  const review = page.getByRole('alertdialog', { name: 'Review this request' });
  await review.getByRole('button', { name: 'Approve this plan' }).click();
  await expect(review).toBeHidden();
}

test('Files uploads bytes and shares them only after owner approval', async ({ page }) => {
  const name = `e2e-${randomUUID()}.txt`;
  const content = Buffer.from('OneMind disposable Files fixture\n');
  await signIn(page, E.ownerToken);
  await page.goto('/files');
  // By keyboard: the folder's own menu offers the upload.
  const upload = page.getByRole('menuitem', { name: 'Upload files', exact: true });
  await page.getByRole('region', { name: 'Folder contents' }).press('Shift+F10');
  await expect(upload).toBeEnabled();
  await page.keyboard.press('Escape');
  await expect(upload).toBeHidden();
  // By mouse: so does the Files menu on the page (the bar at the top has the app's own menu of that name).
  await page.getByRole('region', { name: 'Browse files' }).getByRole('button', { name: 'Files menu', exact: true }).click();
  const choosing = page.waitForEvent('filechooser');
  await upload.click();
  await (await choosing).setFiles({ name, mimeType: 'text/plain', buffer: content });
  const preview = page.getByRole('button', { name: `Open ${name}`, exact: true });
  await preview.click({ button: 'right' });
  const fileMenu = page.getByRole('menu', { name, exact: true });
  await expect(fileMenu.getByRole('menuitem', { name: 'Open', exact: true })).toBeFocused();
  await page.keyboard.press('Escape');
  await expect(fileMenu).toBeHidden();
  await expect(preview).toBeFocused();
  await preview.press('Shift+F10');
  await fileMenu.getByRole('menuitem', { name: 'Open', exact: true }).click();
  await expect(page.getByText(content.toString().trim(), { exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Close preview', exact: true }).click();
  await expect(preview).toBeFocused();
  await preview.click();
  await page.getByRole('group', { name: 'Selection actions' }).getByRole('button', { name: `Share link for ${name}`, exact: true }).click();
  const share = page.getByRole('dialog', { name: `Share link for ${name}` });
  await share.getByLabel('Expires after').selectOption({ label: '1 hour' });
  const created = page.waitForResponse((r) => new URL(r.url()).pathname === '/v1/files/shares' && r.request().method() === 'POST');
  await share.getByRole('button', { name: 'Request link' }).click();
  const response = await created;
  expect(response.status()).toBe(202);
  const { id } = (await response.json()) as { id: string };
  await expect(share.getByRole('status')).toContainText('waiting for owner approval');
  const path = new URL(await share.getByLabel('Share link').inputValue(), E.url).pathname;
  const anonymous = (tail = '') => fetch(new URL(path + tail, E.url));
  expect((await anonymous()).status).toBe(404);
  await share.getByRole('button', { name: 'Done' }).click();

  await page.getByRole('button', { name: 'Sharing', exact: true }).click();
  await decide(page, id);
  const opened = await anonymous();
  expect(opened.status).toBe(200);
  const downloaded = await anonymous('/items/0');
  expect(downloaded.status).toBe(200);
  expect(Buffer.from(await downloaded.arrayBuffer())).toEqual(content);

  await page.getByRole('button', { name: `End share link ${name}` }).click();
  const ending = page.getByRole('alertdialog', { name: `End the link ${name}?` });
  const ended = page.waitForResponse((r) => r.request().method() === 'DELETE' &&
    /\/v1\/files\/shares\/[^/]+$/.test(new URL(r.url()).pathname));
  await ending.getByRole('button', { name: 'Request to end link' }).click();
  const revocation = await ended;
  expect(revocation.status()).toBe(202);
  await decide(page, ((await revocation.json()) as { id: string }).id);
  expect((await anonymous()).status).toBe(410);
});
