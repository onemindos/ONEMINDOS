// SPDX-License-Identifier: Apache-2.0
import { readFileSync } from 'node:fs';
import { expect, test, type Page } from '@playwright/test';
import { hubEnv } from '../lib/env';
import { skipUnlessExpected } from '../lib/expected';
import { signIn } from '../lib/session';

const hub = hubEnv();
skipUnlessExpected('missing' in hub, 'missing' in hub ? hub.missing : '');

test.use({ colorScheme: 'light', reducedMotion: 'reduce' });

const looks = {
  // The shipped Contour wallpaper raises the light dim above the saved default for contrast.
  light: { copper: 'rgb(148, 70, 28)', teal: 'rgb(30, 104, 112)', defaultDim: '0.75' },
  dark: { copper: 'rgb(235, 163, 122)', teal: 'rgb(95, 196, 203)', defaultDim: '0.2' },
};
const signalRed = 'rgb(204, 31, 43)';
const paint = expect.configure({ soft: true, timeout: 2_000 });

async function openAppearance(page: Page) {
  const response = await page.goto('/settings/appearance');
  expect(response?.headers()['content-security-policy']?.split(';').map((part) => part.trim())).toContain("style-src 'self'");
  await expect(page.getByRole('heading', { name: 'Highlight colour' })).toBeVisible();
}

async function expectLook(page: Page, theme: keyof typeof looks, custom: boolean) {
  const preview = page.getByRole('region', { name: 'Preview', exact: true });
  const art = page.locator('.om-cz-wallpaper-img');
  const accent = looks[theme][custom ? 'copper' : 'teal'];
  await paint(preview.locator('.om-cz-preview-icon'), `${theme} highlight`).toHaveCSS('color', accent);
  await paint(preview, `${theme} corners`).toHaveCSS('border-top-left-radius', custom ? '28px' : '22px');
  await paint(page.locator('.om-cz-wallpaper-veil'), `${theme} dim`).toHaveCSS('opacity', custom ? '0.9' : looks[theme].defaultDim);
  await paint(art, `${theme} blur`).toHaveCSS('filter', custom ? 'blur(16px)' : 'blur(0px)');
  await paint(preview.getByRole('button', { name: 'Approve' }), `${theme} action`).toHaveCSS('background-color', custom ? accent : signalRed);
  await paint.poll(() => art.evaluate((element) => {
    const tint = getComputedStyle(element, '::after');
    return [tint.backgroundColor, tint.opacity];
  }), { message: `${theme} wallpaper tint` }).toEqual([accent, '0.08']);
}

test('appearance settings paint under the gateway policy and leave with the person', async ({ page }) => {
  if ('missing' in hub) throw new Error(hub.missing);
  await signIn(page, hub.ownerToken);
  await openAppearance(page);
  const root = page.locator('html');
  const theme = page.getByRole('group', { name: 'Theme', exact: true });
  const switchRed = page.getByRole('switch', { name: 'Buttons stay signal red' });
  const reset = page.getByRole('button', { name: 'Reset to defaults' });
  await reset.click();
  await page.getByText('Copper', { exact: true }).click();
  await page.getByText('Round', { exact: true }).click();
  await page.getByRole('slider', { name: 'Blur' }).fill('16');
  await page.getByRole('slider', { name: 'Dim' }).fill('0.9');
  await expect.soft(page.getByRole('region', { name: 'Preview', exact: true }).getByRole('button', { name: 'Approve' })).toHaveCSS('background-color', signalRed);
  await switchRed.uncheck();
  await expectLook(page, 'light', true);

  // A device theme change selects the other values without writing to the root again.
  const rootStyle = await root.getAttribute('style');
  await page.emulateMedia({ colorScheme: 'dark' });
  await expectLook(page, 'dark', true);
  expect(await root.getAttribute('style')).toBe(rootStyle);
  await theme.getByText('Light', { exact: true }).click();
  await expectLook(page, 'light', true);
  await page.emulateMedia({ colorScheme: 'light' });
  await theme.getByText('Dark', { exact: true }).click();
  await expectLook(page, 'dark', true);

  await reset.click();
  await expectLook(page, 'light', false);
  await page.emulateMedia({ colorScheme: 'dark' });
  await expectLook(page, 'dark', false);
  await page.getByText('Copper', { exact: true }).click();
  await page.getByText('Round', { exact: true }).click();
  await switchRed.uncheck();
  await theme.getByText('Light', { exact: true }).click();
  await expect(root).toHaveAttribute('data-om-corners', 'round');
  await page.getByRole('button', { name: /^Account(?::|$)/ }).click();
  await page.getByRole('group', { name: 'Account', exact: true }).getByRole('button', { name: 'Sign out', exact: true }).click();
  await expect(page.getByRole('heading', { name: /^Welcome to / })).toBeVisible();
  await expect(root).not.toHaveAttribute('data-om-corners');
  await expect(root).not.toHaveAttribute('data-theme');
  expect(await root.evaluate((element) => Array.from((element as HTMLElement).style).filter((name) => name.startsWith('--om-')))).toEqual([]);

  // The local real-gateway fixture can supply a second synthetic person in the same browser.
  const nextTokenFile = process.env.E2E_APPEARANCE_NEXT_TOKEN_FILE;
  if (nextTokenFile) {
    await signIn(page, readFileSync(nextTokenFile, 'utf8').trim());
    await openAppearance(page);
    await expectLook(page, 'dark', false);
    await page.emulateMedia({ colorScheme: 'light' });
    await expectLook(page, 'light', false);
  }
});
