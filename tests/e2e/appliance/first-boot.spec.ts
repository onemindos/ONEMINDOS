// SPDX-License-Identifier: Apache-2.0
import { execFileSync } from 'node:child_process';
import { randomBytes } from 'node:crypto';
import { expect, test } from '@playwright/test';

const reader = process.env.E2E_APPLIANCE_CODE_FETCH;
test.skip(process.env.E2E_APPLIANCE_DISPOSABLE !== '1' || !process.env.E2E_APPLIANCE_URL || !reader,
  'requires a fresh disposable appliance and an executable that reads its physical screen code');

// Pairing routes intentionally expose no display code. Read the fixture's screen after requesting it.
test('first boot displays a box code that can claim the appliance', async ({ page, request }) => {
  const check = await request.get('/v1/auth/setup/status');
  expect(check.status()).toBe(200);
  expect(await check.json()).toEqual({ state: 'unclaimed', screen: true });
  await page.goto('/signin');
  await page.getByRole('button', { name: 'Show a setup code on the box' }).click();
  await expect(page.getByRole('status').filter({ hasText: 'Enter the six-digit code on the box.' })).toBeVisible();
  let code: string;
  try {
    code = execFileSync(reader!, [], { encoding: 'utf8', timeout: 30_000, maxBuffer: 256,
      stdio: ['ignore', 'pipe', 'ignore'] }).trim();
  } catch {
    throw new Error('The disposable appliance screen reader could not return a code.');
  }
  expect(/^\d{6}$/.test(code), 'the screen reader returned six digits').toBe(true);
  await page.getByLabel('Box code or install owner token').evaluate((element, value) => {
    (element as HTMLInputElement).value = value;
  }, code);
  await page.locator('#su').fill('appliance-test-owner');
  const password = randomBytes(24).toString('hex');
  const confirmation = page.getByLabel('Confirm password');
  const createOwner = page.getByRole('button', { name: 'Create the owner account' });
  await page.locator('#sp').fill(password);
  await expect(createOwner).toBeDisabled();
  await confirmation.fill('different test password');
  await expect(page.getByText('Passwords do not match.')).toBeVisible();
  await expect(createOwner).toBeDisabled();
  await confirmation.fill(password);
  await expect(page.getByText('Passwords do not match.')).toHaveCount(0);
  await expect(createOwner).toBeEnabled();
  const claim = page.waitForResponse((response) => response.request().method() === 'POST' &&
    new URL(response.url()).pathname === '/v1/auth/setup');
  await createOwner.click();
  expect((await claim).status()).toBe(201);
  await expect(page.getByRole('heading', { name: 'Signed in', exact: true })).toBeVisible();
  const claimed = await request.get('/v1/auth/setup/status');
  expect(claimed.status()).toBe(200);
  expect(await claimed.json()).toEqual({ state: 'pending', screen: true });
});
