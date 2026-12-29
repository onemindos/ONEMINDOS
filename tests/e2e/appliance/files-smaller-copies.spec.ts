// SPDX-License-Identifier: Apache-2.0
import { randomUUID } from 'node:crypto';
import { expect, test } from '@playwright/test';
import { hubEnv, type HubEnv } from '../lib/env';
import { skipUnlessExpected } from '../lib/expected';
import { signIn } from '../lib/session';

const env = hubEnv();
const E = env as HubEnv;
const disposable = process.env.E2E_APPLIANCE_DISPOSABLE === '1';
test.skip(!disposable, 'Requires disposable Files storage and the appliance media socket');
if (disposable) skipUnlessExpected('missing' in env, 'missing' in env ? env.missing : '');
test.use({ baseURL: process.env.E2E_HUB_URL, screenshot: 'off', video: 'off', trace: 'off' });

test('Files makes smaller JPEG copies of three selected synthetic images', async ({ page }) => {
  await signIn(page, E.ownerToken);
  const headers = { Authorization: `Bearer ${E.ownerToken}` };
  const roots = await page.request.get('/v1/files/roots', { headers });
  expect(roots.ok()).toBeTruthy();
  const home = (await roots.json() as { kind: string; root: string }[]).find(space => space.kind === 'home');
  expect(home).toBeDefined();
  const root = home!.root;
  const folder = `/resize-proof-${randomUUID()}`;
  const made = await page.request.post('/v1/files/ops', { headers, data: { op: 'mkdir', root, path: folder } });
  expect(made.ok()).toBeTruthy();
  await page.goto(`/files?${new URLSearchParams({ root, path: folder })}`);

  const samples = await page.evaluate(() => {
    const canvas = document.createElement('canvas');
    canvas.width = 1600;
    canvas.height = 800;
    const context = canvas.getContext('2d')!;
    return ['#1265a8', '#b0611b', '#0a9251', '#54499e'].map((color, i) => {
      context.fillStyle = color;
      context.fillRect(0, 0, 1600, 800);
      const type = i % 2 ? 'jpeg' : 'png';
      return { name: `synthetic-${i}.${type}`, mimeType: `image/${type}`, data: canvas.toDataURL(`image/${type}`).split(',')[1] };
    });
  });
  await page.getByRole('region', { name: 'Folder contents' }).press('Shift+F10');
  const chooser = page.waitForEvent('filechooser');
  await page.getByRole('menuitem', { name: 'Upload files', exact: true }).click();
  await (await chooser).setFiles(samples.map(sample => ({ ...sample, buffer: Buffer.from(sample.data, 'base64') })));
  for (const sample of samples) await expect(page.getByRole('button', { name: `Open ${sample.name}`, exact: true })).toBeVisible();
  for (const sample of samples.slice(0, 3)) {
    await page.getByRole('button', { name: `Open ${sample.name}`, exact: true }).click({ modifiers: ['ControlOrMeta'] });
  }
  await expect(page.getByText('3 selected', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Make smaller copies', exact: true }).click();
  const dialog = page.getByRole('dialog', { name: 'Make smaller copies' });
  await dialog.getByRole('button', { name: 'Review copies' }).click();
  await dialog.getByRole('button', { name: 'Make copies', exact: true }).click();
  await expect(dialog.getByRole('status')).toHaveText('3 of 3 saved.');
  await expect(dialog.getByText(folder, { exact: false }).first()).toBeVisible();
  await dialog.getByRole('button', { name: 'Done', exact: true }).click();

  for (const [i, sample] of samples.entries()) {
    const path = `${folder}/${sample.name}`;
    const original = await page.request.get('/v1/files/download', { headers, params: { root, path } });
    expect(await original.body()).toEqual(Buffer.from(sample.data, 'base64'));
    const copy = await page.request.get('/v1/files/download', { headers, params: { root, path: `${path}.small.jpg` } });
    expect(copy.status()).toBe(i < 3 ? 200 : 404);
    if (i === 3) continue;
    const dimensions = await page.evaluate(async (source) => {
      const picture = await createImageBitmap(new Blob([Uint8Array.from(atob(source), c => c.charCodeAt(0))], { type: 'image/jpeg' }));
      return [picture.width, picture.height];
    }, (await copy.body()).toString('base64'));
    expect(dimensions).toEqual([1280, 640]);
  }
});
