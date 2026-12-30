// SPDX-License-Identifier: Apache-2.0
/**
 * Golden path, owner side (contract §3, §5, §10.3): sign in, see the node, open the Market,
 * request an install, approve it, see it succeed, remove it again. All through the dashboard;
 * REST is only used to cross-check what the screen says.
 */
import { expect, test, type Page } from '@playwright/test';
import { APPROVE_TIMEOUT_MS, hubEnv, type HubEnv } from '../lib/env';
import { skipUnlessExpected } from '../lib/expected';
import { Hub } from '../lib/hub';
import { recordAction } from '../lib/runlog';
import { approveOnScreen, navTo, openTokenForm, signIn } from '../lib/session';

test.describe.configure({ mode: 'serial' });

const env = hubEnv();
const E = env as HubEnv;
skipUnlessExpected('missing' in env, 'missing' in env ? env.missing : '');

test.beforeAll(async ({ request }) => {
  // A previous, interrupted run may have left the app installed: start from "not installed".
  const hub = new Hub(request, E.url, E.ownerToken);
  if ((await hub.app(E.app)).installed) await hub.requestAndApprove('app.remove', E.app, APPROVE_TIMEOUT_MS);
});

/** The Market's list of apps. An open Market window comes back where it was left; on an app's own page its "Market" link leads to the list. */
async function marketList(page: Page): Promise<void> {
  await navTo(page, 'Market');
  const market = page.getByRole('region', { name: 'Market', exact: true });
  const toList = market.getByRole('link', { name: 'Market', exact: true });
  await expect(toList.or(market.getByRole('article').first()).first()).toBeVisible();
  if (await toList.isVisible()) await toList.click();
}

test('a wrong token is refused on the sign-in screen', async ({ page }) => {
  await page.goto('/');
  await openTokenForm(page);
  await page.getByLabel('Access token').fill('not-a-real-token-0000000000000000');
  await page.getByRole('button', { name: 'Sign in', exact: true }).click();
  await expect(page.getByRole('alert')).toHaveText('That token was not accepted by the hub.');
});

test('the first-run dashboard wizard saves the box name and backup preference', async ({ page, request }) => {
  skipUnlessExpected(process.env.E2E_DISPOSABLE_HUB !== '1', 'E2E_DISPOSABLE_HUB is not 1: requires a fresh disposable hub from the test harness');
  const hub = new Hub(request, E.url, E.ownerToken);
  await signIn(page, E.ownerToken, true);
  expect(await hub.get('/v1/onboarding/state')).toMatchObject({ complete: true });
  expect(await hub.get('/v1/onboarding/settings')).toMatchObject({ box_name: 'home-hub', backup_choice: 'later' });
  await page.reload();
  await expect(page.getByRole('navigation', { name: 'Main' })).toBeVisible();
});

test('the owner signs in and sees the hub node online', async ({ page, request }) => {
  const hub = new Hub(request, E.url, E.ownerToken);
  // onemindd heartbeats every few seconds; allow the first one to arrive after install.
  await expect
    .poll(async () => (await hub.nodes()).filter((n) => n.role === 'hub' && n.status === 'online').length, {
      timeout: 120_000,
    })
    .toBeGreaterThan(0);
  const node = (await hub.nodes()).find((n) => n.role === 'hub' && n.status === 'online')!;

  await signIn(page, E.ownerToken);
  await navTo(page, 'Fabric');
  const fabric = page.getByRole('region', { name: 'Fabric', exact: true });
  await fabric.getByRole('navigation', { name: 'Fabric' }).getByRole('link', { name: 'Computers', exact: true }).click();
  const card = fabric.getByRole('article', { name: node.hostname, exact: true });
  await expect(card).toBeVisible();
  await expect(card).toContainText('Hub');
  await expect(card).toContainText('Online');
});

test('the Market lists the app with its trust facts, and blocks an unscanned one', async ({ page, request }) => {
  const hub = new Hub(request, E.url, E.ownerToken);
  const app = await hub.app(E.app);
  expect(app.scan?.result, `${E.app} needs a passing scan record (the harness provides it)`).toBe('pass');

  await signIn(page, E.ownerToken);
  await navTo(page, 'Market');
  const card = page.getByRole('article', { name: app.name, exact: true });
  await expect(card).toContainText('Licence');
  await expect(card).toContainText('passed');
  await expect(card.getByRole('button', { name: `Install ${app.name}` })).toBeEnabled();

  const blocked = (await hub.apps()).find((a) => a.id === E.unscannedApp);
  // The harness removes this app's scan record, so it is there and unscanned; if not, the harness is broken: fail (E2E_HUB_EXPECTED=1).
  skipUnlessExpected(!blocked || !!blocked.scan, `${E.unscannedApp} is not in the catalog unscanned on this hub`);
  // The Discover page shows only a few apps per rail, so the unscanned app may not be on it: open its own page.
  // There the app must be visibly marked not scanned and offer no way to install (the Request install button is
  // disabled, with the reason beside it), and no other enabled request button may exist on the page.
  await page.goto(`/market/${blocked!.id}`);
  const install = page.getByRole('button', { name: `Request install ${blocked!.name}` });
  await expect(install).toBeDisabled();
  await expect(page.getByRole('main')).toContainText('Not scanned yet');
  await expect(page.getByRole('button', { name: /^Request (install|deploy)/i, disabled: false })).toHaveCount(0);
});

test('the owner requests the install, approves it and sees it succeed', async ({ page, request }) => {
  const hub = new Hub(request, E.url, E.ownerToken);
  const app = await hub.app(E.app);

  await signIn(page, E.ownerToken);
  await page.goto(`/market/${E.app}`);
  await page.getByRole('button', { name: `Install ${app.name}` }).click();
  const review = page.getByRole('dialog', { name: 'Review app request' });
  await expect(review).toContainText('Nothing runs now.');
  await expect(page).toHaveURL(new RegExp(`/market/${E.app}$`));
  await review.getByRole('button', { name: 'Send request', exact: true }).click();
  await expect(page).toHaveURL(/\/approvals\?highlight=/);
  const actionId = new URL(page.url()).searchParams.get('highlight')!;
  recordAction({ id: actionId, type: 'app.install', by: 'owner' });

  const card = page.getByRole('article', { name: `Install ${E.app}`, exact: true }).filter({ hasText: 'awaiting approval' });
  await expect(card).toContainText('Person');
  await expect(card).toContainText(`"app_id": "${E.app}"`);
  expect(await approveOnScreen(page, `Install ${E.app}`, APPROVE_TIMEOUT_MS)).toBe(`Install ${E.app}: succeeded.`);

  const done = await hub.get<{ state: string }>(`/v1/actions/${actionId}`);
  expect(done.state).toBe('succeeded');
  expect((await hub.app(E.app)).installed).toBe(true);

  // The Market window comes back on the app's own page, where the request was made: it says there that the app is on the box.
  await navTo(page, 'Market');
  const market = page.getByRole('region', { name: 'Market', exact: true });
  await expect(market.getByRole('heading', { level: 1, name: app.name, exact: true })).toBeVisible();
  await expect(market.getByRole('button', { name: 'Open', exact: true })).toBeEnabled();
  await expect(market.getByRole('button', { name: `Install ${app.name}` })).toHaveCount(0);
  await marketList(page);
  const mcard = page.getByRole('article', { name: app.name, exact: true });
  await expect(mcard).toContainText('Installed');
  await expect(mcard.getByRole('button', { name: `Remove ${app.name}` })).toBeEnabled();
});

test('the owner removes the app again', async ({ page, request }) => {
  const hub = new Hub(request, E.url, E.ownerToken);
  const app = await hub.app(E.app);
  expect(app.installed).toBe(true);

  await signIn(page, E.ownerToken);
  await marketList(page);
  await page.getByRole('article', { name: app.name, exact: true }).getByRole('button', { name: `Remove ${app.name}` }).click();
  const review = page.getByRole('dialog', { name: 'Review app request' });
  await expect(review).toContainText('Nothing runs now.');
  await review.getByRole('button', { name: 'Send request', exact: true }).click();
  await expect(page).toHaveURL(/\/approvals\?highlight=/);
  recordAction({ id: new URL(page.url()).searchParams.get('highlight')!, type: 'app.remove', by: 'owner' });
  expect(await approveOnScreen(page, `Remove ${E.app}`, APPROVE_TIMEOUT_MS)).toBe(`Remove ${E.app}: succeeded.`);
  expect((await hub.app(E.app)).installed).toBe(false);

  await marketList(page);
  await expect(page.getByRole('article', { name: app.name, exact: true }).getByRole('button', { name: `Install ${app.name}` })).toBeEnabled();
});
