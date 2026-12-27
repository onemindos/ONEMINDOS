// SPDX-License-Identifier: Apache-2.0
import { expect, type Page } from '@playwright/test';

/** The box name the golden path saves when it finishes first-run setup (see finishFirstRun). */
const FIRST_RUN_BOX = 'home-hub';

/**
 * The token form sits under "Other ways to sign in", which the screen folds shut when the browser
 * can use a passkey (and leaves open when it cannot). Open it only when it is shut.
 */
export async function openTokenForm(page: Page): Promise<void> {
  const field = page.getByLabel('Access token');
  // The heading names the box once first-run setup saved a box name (PR #563); "OneMind" before that.
  await expect(page.getByRole('heading', { level: 1, name: new RegExp(`^Welcome to (OneMind|${FIRST_RUN_BOX})$`) })).toBeVisible();
  if (!(await field.isVisible())) await page.getByText('Other ways to sign in', { exact: true }).click();
  await expect(field).toBeVisible();
}

/** Sign in through the real sign-in screen (v0 static token; passkeys come with CORE-SEC-2). */
export async function signIn(page: Page, token: string, throughWizard = false): Promise<void> {
  await page.goto('/');
  await openTokenForm(page);
  const field = page.getByLabel('Access token');
  await field.click();
  // Not fill()/type()/keyboard.insertText(): Playwright writes their value into the step title, which
  // lands in the HTML report CI uploads. An evaluate step's title carries no arguments. The native
  // setter plus an input event is what React's onChange listens to.
  await field.evaluate((el, value) => {
    const input = el as HTMLInputElement;
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!.call(input, value);
    input.dispatchEvent(new Event('input', { bubbles: true }));
  }, token);
  await page.getByRole('button', { name: 'Sign in' }).click();
  const nav = page.getByRole('navigation', { name: 'Main' });
  // The wizard's page heading (h1 "Set up OneMind") is visually hidden; each step's title is its visible
  // h2, and a fresh box opens on the first step, "Welcome" ("Build the map", founder decision 2026-12-02,
  // ui/src/shell/firstRun.ts ONBOARDING_STEPS).
  const wizard = page.getByRole('heading', { level: 2, name: 'Welcome to OneMind' });
  await expect(nav.or(wizard)).toBeVisible();
  if (throughWizard) {
    await expect(wizard).toBeVisible();
    await completeWizard(page);
  } else if (await wizard.isVisible()) await finishFirstRun(page, token);
  await expect(nav).toBeVisible();
}

/** Sign out through the Account menu or the OneMind menu, depending on the desktop bar. */
export async function signOut(page: Page): Promise<void> {
  await page.getByRole('button', { name: /^(Account(:|$)|OneMind menu$)/ }).first().click();
  await page.getByRole('group', { name: /^(Account|Leave)$/ }).getByRole('button', { name: /^Sign out/ }).click();
  await expect(page.getByRole('heading', { level: 1, name: /^(Welcome to|Sign in to) / })).toBeVisible();
}

async function completeWizard(page: Page): Promise<void> {
  const heading = (name: string) => page.getByRole('heading', { level: 2, name, exact: true });
  const button = (name: string) => page.getByRole('button', { name, exact: true });
  // The steps of "Build the map" (ui/src/shell/firstRun.ts): the owner step is hidden because an owner
  // exists, and Spaces shows only where the box can save a Space.
  await button('Start').click();
  await expect(heading('Name your place')).toBeVisible();
  await page.getByLabel('Place name').fill('Test home');
  await page.getByLabel('Box name').fill(FIRST_RUN_BOX);
  await button('Draw my map').click();
  // "Drawing your map" plays for 1.6 s (none with reduced motion), then the address step opens by itself.
  await expect(heading('Where is your place?')).toBeVisible();
  await button('Skip').click();
  const spaces = heading('Make your first Space');
  const look = heading('Make it yours');
  await expect(spaces.or(look)).toBeVisible();
  if (await spaces.isVisible()) await button('Skip').click();
  await expect(look).toBeVisible();
  await button('Continue').click();
  await expect(heading('Pick your first apps')).toBeVisible();
  await button('Continue').click();
  await expect(heading('AI can ask. Only you approve.')).toBeVisible();
  await button('Skip').click();
  await expect(heading('A few new things')).toBeVisible();
  await button('Skip').click();
  await expect(heading('Protect your data')).toBeVisible();
  await page.getByRole('radio', { name: /Decide later/ }).check();
  const skipKit = button('Skip for now');
  if (await skipKit.isVisible()) await skipKit.click();
  await button('Finish setup').click();
  await expect(heading('Your place is ready')).toBeVisible();
  await page.getByRole('button', { name: /Open my map|Go to Home/ }).click();
}

/**
 * A fresh box opens the first-run wizard after the owner's first sign-in (PR #551: the gateway decides,
 * GET /v1/onboarding/state). Its owner step needs a real passkey ceremony, which a headless CI browser on
 * a plain-http hub cannot do, so save the same first-run settings the wizard saves (PUT
 * /v1/onboarding/settings, the headless twin of the wizard) and reload: the shell must then open.
 */
async function finishFirstRun(page: Page, token: string): Promise<void> {
  const headers = { Authorization: `Bearer ${token}` };
  const saved = await page.request.put('/v1/onboarding/settings', {
    headers,
    data: { box_name: FIRST_RUN_BOX, time_zone: 'UTC', backup_choice: 'later', backup_destination_id: null },
  });
  expect(saved.status(), 'PUT /v1/onboarding/settings').toBe(200);
  const state = await page.request.get('/v1/onboarding/state', { headers });
  expect(state.status(), 'GET /v1/onboarding/state').toBe(200);
  expect((await state.json()).complete, 'first-run setup complete after saving its settings').toBe(true);
  await page.reload();
}

/**
 * Press Approve on the Approvals card titled `title` (e.g. "Install ntfy") and wait for the hub's
 * answer. The gateway runs the change before it answers, so this can take minutes.
 */
export async function approveOnScreen(page: Page, title: string, timeout: number): Promise<string> {
  await page.getByRole('button', { name: `Approve ${title}` }).click();
  const status = page.getByRole('status').filter({ hasText: `${title}:` });
  await expect(status).toBeVisible({ timeout });
  return (await status.textContent())?.trim() ?? '';
}

/**
 * Go to a screen through the main navigation (other links on a page may share the word). On the
 * desktop (D-016) the dock holds the everyday screens and the launcher dialog ("Launcher", opened from
 * the logo tile "launcher: all screens and apps", #1341) holds every screen; in the Console view the
 * sidebar holds them all.
 */
export async function navTo(page: Page, screen: 'Home' | 'Nodes' | 'Market' | 'Approvals'): Promise<void> {
  const nav = page.getByRole('navigation', { name: 'Main' });
  const direct = nav.getByRole('link', { name: screen, exact: true });
  if ((await direct.count()) > 0) return direct.first().click();
  const launcher = nav.getByRole('button', { name: /screens and apps/ });
  if ((await launcher.count()) === 0) {
    // The Spaces desktop (default on a real hub, #1479) has no launcher: its dock pins the everyday places and
    // Fabric replaces the Nodes list. Every other screen is one search away, through the palette's "Go to" group.
    // The decluttered top bar (#1778, founder 2026-12-06) keeps Search in the Control centre's "Go to" list.
    const search = page.getByRole('button', { name: 'Search', exact: true });
    if ((await search.count()) > 0) await search.first().click();
    else {
      await page.getByRole('banner').getByRole('button', { name: 'Control centre' }).click();
      await page.getByRole('region', { name: 'Quick settings' }).getByRole('button', { name: 'Search', exact: true }).click();
    }
    const palette = page.getByRole('dialog', { name: 'Command palette' });
    await palette.getByRole('combobox').fill(screen);
    // Match on the options' text, not their accessible names. The palette wraps the matched part of a
    // title in <mark>, which gives no name to its content, so a matching "Go to" option has an empty
    // name (the failed run's page snapshot shows `option [selected]` with only `mark: Nodes` inside).
    // The group's label sits on a presentation element, so the group has no name either: find it by its
    // heading text. The Market entry is titled "Apps and Market".
    const title = screen === 'Market' ? 'Apps and Market' : screen;
    await palette.getByRole('group').filter({ hasText: /^Go to/ }).getByRole('option').filter({ hasText: new RegExp(`^${title}`) }).first().click();
    return;
  }
  await launcher.click();
  // A launcher tile's name is the screen name plus its badge when work waits there ("Approvals 1 waiting").
  const tile = new RegExp(`^${screen}(?: \\d+ waiting)?$`);
  await page.getByRole('dialog', { name: 'Launcher' }).getByRole('link', { name: tile }).click();
}
