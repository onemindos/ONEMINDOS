// SPDX-License-Identifier: Apache-2.0
import { expect, test } from '@playwright/test';
import { DASH_TOKEN, DASH_URL, FIXED_TIME } from './screens';

test('Spaces desktop keeps four top bar groups on one line at 1000 px with an app menu open', async ({ page, baseURL }, info) => {
  await page.setViewportSize({ width: 1000, height: 720 });
  await page.clock.setFixedTime(FIXED_TIME);
  await page.addInitScript(token => sessionStorage.setItem('onemind.token', token), DASH_TOKEN);
  await page.goto(new URL('settings/desktop', baseURL ?? DASH_URL).href);
  const preview = page.getByRole('checkbox', { name: 'Spaces desktop' });
  await expect(preview).not.toBeChecked();
  await expect(page.locator('.dsk-preview-bar')).toHaveCount(0);
  await preview.check();

  await page.goto(new URL('market', baseURL ?? DASH_URL).href);
  const bar = page.locator('.dsk-preview-bar');
  await expect(bar.locator(':scope > [role="group"]')).toHaveCount(4);
  await expect(bar.getByRole('group', { name: 'You', exact: true })).toBeVisible();
  await expect(bar.getByRole('group', { name: 'Your place', exact: true })).toBeVisible();
  await expect(bar.getByRole('group', { name: 'Tools', exact: true })).toBeVisible();
  await expect(bar.getByRole('group', { name: 'Alerts', exact: true })).toBeVisible();

  const trigger = bar.getByRole('button', { name: 'Market window menu' });
  await trigger.click();
  const menu = bar.getByRole('group', { name: 'Market window commands' });
  await expect(menu.getByRole('button', { name: 'Close window' })).toBeVisible();
  expect(await bar.evaluate(element => {
    const bounds = element.getBoundingClientRect();
    const groups = Array.from(element.querySelectorAll(':scope > [role="group"]'));
    return groups.every((group, index) => {
      const rectangle = group.getBoundingClientRect();
      return rectangle.top >= bounds.top && rectangle.bottom <= bounds.bottom &&
        rectangle.right <= bounds.right &&
        (index === 0 || rectangle.left >= groups[index - 1]!.getBoundingClientRect().right);
    }) && Math.max(...groups.map(group => group.getBoundingClientRect().bottom)) -
      Math.min(...groups.map(group => group.getBoundingClientRect().top)) < 42;
  })).toBe(true);
  await info.attach('preview-top-bar-1000.png', { body: await page.screenshot(), contentType: 'image/png' });

  await page.keyboard.press('Escape');
  await expect(menu).toBeHidden();
  await expect(trigger).toBeFocused();
  await expect(page.getByRole('region', { name: 'Market' })).toBeVisible();
  // The decluttered bar (founder, 2026-12-06) moved Spaces and the current space into the Control centre's "Go to".
  await bar.getByRole('button', { name: 'Control centre' }).click();
  await page.getByRole('region', { name: 'Quick settings' }).getByRole('button', { name: 'Spaces: Home' }).click();
  const spaces = page.getByRole('dialog', { name: 'Spaces' });
  await expect(spaces).toBeVisible();
  await spaces.getByRole('button', { name: 'Workspace 2', exact: true }).click();
  await expect(spaces).toBeHidden();
  const panel = page.getByRole('region', { name: 'Quick settings' });
  if (!(await panel.isVisible())) await bar.getByRole('button', { name: 'Control centre' }).click();
  await expect(panel.getByRole('button', { name: 'Spaces: Workspace 2' })).toBeVisible();
});
