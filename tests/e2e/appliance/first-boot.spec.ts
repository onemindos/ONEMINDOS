// SPDX-License-Identifier: Apache-2.0
import { execFileSync } from 'node:child_process';
import { randomBytes } from 'node:crypto';
import { expect, test } from '@playwright/test';
import { typeSecret } from '../lib/session';

const reader = process.env.E2E_APPLIANCE_CODE_FETCH;
test.skip(process.env.E2E_APPLIANCE_DISPOSABLE !== '1' || !process.env.E2E_APPLIANCE_URL || !reader,
  'requires a fresh disposable appliance and an executable that reads its physical screen code');

// Pairing routes intentionally expose no display code. Read the fixture's screen after requesting it.
test('first boot displays a box code that can claim the appliance', async ({ page, request }) => {
  const check = await request.get('/v1/auth/setup/status');
  expect(check.status()).toBe(200);
  expect(await check.json()).toEqual({ state: 'unclaimed', screen: true });
  await page.goto('/signin');
  // /signin leads to the dashboard, and a box nobody owns yet opens on its setup by itself.
  await page.getByRole('button', { name: 'Show a code on the box', exact: true }).click();
  const shown = page.getByLabel(/Code on the box/);
  await expect(shown).toBeVisible();
  let code: string;
  try {
    code = execFileSync(reader!, [], { encoding: 'utf8', timeout: 30_000, maxBuffer: 256,
      stdio: ['ignore', 'pipe', 'ignore'] }).trim();
  } catch {
    throw new Error('The disposable appliance screen reader could not return a code.');
  }
  expect(/^\d{6}$/.test(code), 'the screen reader returned six digits').toBe(true);
  await typeSecret(shown, code);
  await page.getByRole('button', { name: 'Continue', exact: true }).click();
  await page.getByLabel('Your name', { exact: true }).fill('Appliance Test Owner');
  await typeSecret(page.getByLabel(/^Password/), randomBytes(24).toString('hex'));
  const claim = page.waitForResponse((response) => response.request().method() === 'POST' &&
    new URL(response.url()).pathname === '/v1/auth/setup');
  await page.getByRole('button', { name: 'Create the owner', exact: true }).click();
  expect((await claim).status()).toBe(201);
  await expect(page.getByRole('heading', { name: 'Finish setting up your account', exact: true })).toBeVisible();
  const claimed = await request.get('/v1/auth/setup/status');
  expect(claimed.status()).toBe(200);
  expect(await claimed.json()).toEqual({ state: 'pending', screen: true });
});
