// SPDX-License-Identifier: Apache-2.0
import { readFileSync } from 'node:fs';
import { expect, test, type Page } from '@playwright/test';
import { hubEnv } from '../lib/env';
import { skipUnlessExpected } from '../lib/expected';
import { signIn, signOut } from '../lib/session';

const hub = hubEnv();
skipUnlessExpected('missing' in hub, 'missing' in hub ? hub.missing : '');

test.use({ colorScheme: 'light', reducedMotion: 'reduce' });

const looks = {
  // The shipped Contour wallpaper raises the light dim above the saved default for contrast.
  light: { copper: 'rgb(148, 70, 28)', teal: 'rgb(30, 104, 112)', defaultDim: '0.75' },
  dark: { copper: 'rgb(235, 163, 122)', teal: 'rgb(95, 196, 203)', defaultDim: '0.2' },
};
const signalRed = 'rgb(204, 31, 43)';
const paint = expect.configure({ soft: true, timeout: 10_000 });

async function openAppearance(page: Page) {
  const response = await page.goto('/settings/appearance');
  expect(response?.headers()['content-security-policy']?.split(';').map((part) => part.trim())).toContain("style-src 'self'");
  await expect(page.getByRole('heading', { name: 'Highlight colour' })).toBeVisible();
}

// Vitest does not load customize.css, so check how the shipped stylesheet maps each role.
const takes = {
  '--om-color-accent': 'accent', '--om-color-accent-hover': 'hover', '--om-color-accent-text': 'text',
  '--om-color-accent-soft': 'soft', '--om-color-focus': 'accent', '--om-color-action': 'accent',
  '--om-color-action-hover': 'hover', '--om-color-action-text': 'text',
};

async function expectLook(page: Page, theme: keyof typeof looks, custom: boolean) {
  const preview = page.getByRole('region', { name: 'Preview', exact: true });
  const art = page.locator('.om-cz-wallpaper-img');
  const accent = looks[theme][custom ? 'copper' : 'teal'];
  await paint(preview.locator('.om-cz-preview-icon'), `${theme} highlight`).toHaveCSS('color', accent);
  await paint(preview, `${theme} corners`).toHaveCSS('border-top-left-radius', custom ? '28px' : '22px');
  await paint(page.locator('.om-cz-wallpaper-veil'), `${theme} dim`).toHaveCSS('opacity', custom ? '0.9' : looks[theme].defaultDim);
  await paint(art, `${theme} blur`).toHaveCSS('filter', custom ? 'blur(16px)' : 'blur(0px)');
  await paint(preview.getByRole('button', { name: 'Approve' }), `${theme} action`).toHaveCSS('background-color', custom ? accent : signalRed);
  if (custom) await paint.poll(() => page.locator('html').evaluate((root, [roles, activeTheme]) => {
    const computed = getComputedStyle(root);
    return Object.entries(roles).filter(([token, role]) => {
      const wanted = (root as HTMLElement).style.getPropertyValue(`--om-look-${role}-${activeTheme}`).trim();
      return !wanted || computed.getPropertyValue(token).trim() !== wanted;
    }).map(([token]) => token);
  }, [takes, theme] as const), { message: `${theme} tokens that do not take the person's colours` }).toEqual([]);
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
  await theme.getByText('Dark', { exact: true }).click();
  await expectLook(page, 'dark', false);
  await reset.click();
  await page.emulateMedia({ colorScheme: 'dark' });
  await expectLook(page, 'dark', false);
  await page.getByText('Copper', { exact: true }).click();
  await page.getByText('Round', { exact: true }).click();
  await switchRed.uncheck();
  await theme.getByText('Light', { exact: true }).click();
  await expect(root).toHaveAttribute('data-om-corners', 'round');
  await signOut(page);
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

async function lockDesktop(page: Page) {
  await page.getByRole('button', { name: /^(Account(:|$)|OneMind menu$)/ }).first().click();
  await page.getByRole('group', { name: /^(Account|Leave)$/ }).getByRole('button', { name: /^(Lock now|Lock screen)$/ }).click();
}

async function enterLockToken(page: Page, token: string) {
  const field = page.getByLabel('Access token');
  if (!(await field.isVisible())) {
    const help = page.getByRole('button', { name: 'Need help?', exact: true });
    if (await help.isVisible()) {
      await help.click();
      await page.getByRole('button', { name: 'Sign in with an access token', exact: true }).click();
    } else {
      await page.getByText('Other ways to sign in', { exact: true }).click();
    }
  }
  // Keep the fixture token out of the Playwright step title, as in the shared sign-in helper.
  await field.evaluate((element, value) => {
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!.call(element, value);
    element.dispatchEvent(new Event('input', { bubbles: true }));
  }, token);
  await page.getByRole('button', { name: 'Sign in', exact: true }).click();
}

test('a named lock and the first unlocked frame keep the dark theme on a light device', async ({ page }) => {
  if ('missing' in hub) throw new Error(hub.missing);
  const ownerToken = hub.ownerToken;
  let savedAppearance: unknown = { theme: 'system' };
  let notifyRead: (() => void) | undefined;
  let holdRead: Promise<void> | undefined;
  // Static test tokens may have no display name. Supply one on the actual gateway response.
  await page.route('**/v1/me', async (route) => {
    const response = await route.fetch();
    if (!response.ok()) return route.fulfill({ response });
    await route.fulfill({ response, json: { ...await response.json(), display_name: 'Casey' } });
  });
  // Exercise the existing API-backed preferences adapter while keeping the real document and policy.
  await page.route('**/v1/instance', async (route) => {
    const response = await route.fetch();
    if (!response.ok()) return route.fulfill({ response });
    const instance = await response.json();
    await route.fulfill({ response, json: { ...instance, features: [...(instance.features ?? []), 'me.preferences'] } });
  });
  await page.route('**/v1/me/preferences', async (route) => {
    const owner = route.request().headers().authorization === `Bearer ${ownerToken}`;
    if (owner && route.request().method() === 'PUT') savedAppearance = route.request().postDataJSON().appearance;
    if (route.request().method() === 'GET' && holdRead) {
      notifyRead?.();
      await holdRead;
    }
    await route.fulfill({ json: { appearance: owner ? savedAppearance : { theme: 'system' }, updated_at: '2026-01-01T00:00:00Z' } });
  });
  await signIn(page, ownerToken);
  await openAppearance(page);
  const root = page.locator('html');
  await expect(page.getByText('Saved to your account', { exact: true })).toBeVisible();
  const save = page.waitForResponse((response) => response.url().endsWith('/v1/me/preferences') && response.request().method() === 'PUT' && response.ok());
  await page.getByRole('group', { name: 'Theme', exact: true }).getByText('Dark', { exact: true }).click();
  await save;
  await expect(root).toHaveCSS('color-scheme', 'dark');
  expect(await page.evaluate(() => matchMedia('(prefers-color-scheme: light)').matches)).toBe(true);

  await lockDesktop(page);
  await expect(page.getByRole('heading', { name: 'Welcome back, Casey' })).toBeVisible();
  await expect(root).toHaveAttribute('data-theme', 'dark');
  await expect(root).toHaveCSS('color-scheme', 'dark');

  // Record even a removal followed by a restoration in the same frame, and hold the next preference
  // answer until the unlocked dashboard is visible. The theme must survive without a late reapply.
  const changes = await page.evaluateHandle(() => {
    const oldValues: Array<string | null> = [];
    const observer = new MutationObserver((records) => oldValues.push(...records.map(({ oldValue }) => oldValue)));
    observer.observe(document.documentElement, { attributeFilter: ['data-theme'], attributeOldValue: true });
    return { observer, oldValues };
  });
  async function signInWithPreferencesHeld(button: string, token: string, verify: () => Promise<void>) {
    const read = new Promise<void>((resolve) => { notifyRead = resolve; });
    let release!: () => void;
    holdRead = new Promise<void>((resolve) => { release = resolve; });
    try {
      await page.getByRole('button', { name: button, exact: true }).click();
      await enterLockToken(page, token);
      await expect(page.getByRole('navigation', { name: 'Main' })).toBeVisible();
      await read;
      await verify();
    } finally {
      release();
      holdRead = undefined;
      notifyRead = undefined;
    }
  }
  try {
    await signInWithPreferencesHeld('Unlock', ownerToken, async () => {
      await expect(root).toHaveAttribute('data-theme', 'dark');
      await expect(root).toHaveCSS('color-scheme', 'dark');
      expect(await changes.evaluate(({ oldValues }) => oldValues.every((value) => value === 'dark'))).toBe(true);
    });
  } finally {
    await changes.evaluate(({ observer }) => observer.disconnect());
    await changes.dispose();
  }

  const nextTokenFile = process.env.E2E_APPEARANCE_NEXT_TOKEN_FILE;
  if (nextTokenFile) {
    await lockDesktop(page);
    await signInWithPreferencesHeld('Switch person', readFileSync(nextTokenFile, 'utf8').trim(), async () => {
      await expect(root).not.toHaveAttribute('data-theme');
      await expect(root).toHaveCSS('color-scheme', 'light');
    });
  }
});

test('a reload shows the chosen look at once, before the hub has answered', async ({ page }) => {
  if ('missing' in hub) throw new Error(hub.missing);
  await signIn(page, hub.ownerToken);
  await openAppearance(page);
  await page.getByRole('group', { name: 'Theme', exact: true }).getByText('Dark', { exact: true }).click();
  await expect(page.getByText('Saved on this browser', { exact: true })).toBeVisible();

  // The answer is held back: a look that waits for it would show the shipped light desktop until then.
  let answer = () => {};
  await page.route('**/v1/instance', async (route) => {
    await new Promise<void>((resolve) => { answer = resolve; });
    await route.continue();
  });
  await page.reload();
  await expect(page.getByRole('navigation', { name: 'Main' })).toBeVisible();
  await expect(page.locator('html')).toHaveCSS('color-scheme', 'dark', { timeout: 5_000 });
  answer();
  await page.unrouteAll({ behavior: 'ignoreErrors' });
});

test('an expired session clears the forced theme before showing sign-in', async ({ page }) => {
  if ('missing' in hub) throw new Error(hub.missing);
  await signIn(page, hub.ownerToken);
  await openAppearance(page);
  const root = page.locator('html');
  await page.getByRole('group', { name: 'Theme', exact: true }).getByText('Dark', { exact: true }).click();
  await expect(root).toHaveCSS('color-scheme', 'dark');

  // The next normal dashboard poll gets the gateway's expired-session error shape.
  await page.route('**/v1/nodes', (route) => route.fulfill({
    status: 401,
    json: { error: 'unauthenticated', message: 'Synthetic session expired' },
  }));
  await expect(page.getByRole('heading', { level: 1, name: /^(Welcome to|Sign in to) / })).toBeVisible();
  await expect(root).not.toHaveAttribute('data-theme');
  await expect(root).toHaveCSS('color-scheme', 'light');
});
