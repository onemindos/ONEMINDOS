// SPDX-License-Identifier: Apache-2.0
import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';
import { DASH_TOKEN, DASH_URL } from './screens';

test('launcher menus fit each corner and become a 44 px bottom sheet in both themes', async ({ page, baseURL }, info) => {
  await page.addInitScript(token => sessionStorage.setItem('onemind.token', token), DASH_TOKEN);
  await page.goto(new URL('?open=launchpad', baseURL ?? DASH_URL).href);
  const launcher = page.getByRole('dialog', { name: 'Launcher' });
  const tile = launcher.getByRole('link', { name: 'Files', exact: true });
  const menu = launcher.getByRole('menu', { name: 'Files', exact: true });
  await expect(tile).toBeVisible();
  const inside = async () => {
    const viewport = page.viewportSize()!;
    const bounds = (await menu.boundingBox())!;
    expect(bounds.x).toBeGreaterThanOrEqual(0);
    expect(bounds.y).toBeGreaterThanOrEqual(0);
    expect(bounds.x + bounds.width).toBeLessThanOrEqual(viewport.width);
    expect(bounds.y + bounds.height).toBeLessThanOrEqual(viewport.height);
    return bounds;
  };
  const { width, height } = page.viewportSize()!;
  for (const [x, y] of [[1, 1], [width - 1, 1], [1, height - 1], [width - 1, height - 1]]) {
    await tile.dispatchEvent('contextmenu', { button: 2, clientX: x, clientY: y, bubbles: true, cancelable: true });
    await expect(menu).toBeVisible();
    await inside();
    await page.keyboard.press('Escape');
    await expect(menu).toBeHidden();
    await expect(tile).toBeFocused();
    await expect(launcher).toBeVisible();
  }
  await tile.dispatchEvent('pointerdown', { pointerType: 'touch', pointerId: 1, isPrimary: true });
  await expect(menu).toBeVisible();
  await tile.dispatchEvent('pointerup', { pointerType: 'touch', pointerId: 1, isPrimary: true });
  await tile.dispatchEvent('click', { button: 0, detail: 1, cancelable: true });
  await expect(launcher).toBeVisible();
  await expect(menu).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(menu).toBeHidden();

  await page.setViewportSize({ width: 360, height: 720 });
  const backgrounds = [];
  for (const theme of ['light', 'dark']) {
    await page.evaluate(value => { document.documentElement.dataset.theme = value; }, theme);
    await tile.press('Shift+F10');
    await expect(menu.getByRole('menuitem', { name: 'Open', exact: true })).toBeFocused();
    const sheet = await inside();
    expect(sheet.y + sheet.height).toBe(720);
    expect((await menu.getByRole('menuitem').boundingBox())!.height).toBeGreaterThanOrEqual(44);
    backgrounds.push(await menu.evaluate(element => getComputedStyle(element).backgroundColor));
    const axe = await new AxeBuilder({ page }).include('.om-context-menu').analyze();
    expect(axe.violations.map(v => v.id)).toEqual([]);
    if (!process.env.CI) await page.screenshot({ path: info.outputPath(`context-menu-${theme}.png`) });
    await page.keyboard.press('Tab');
    await expect(menu).toBeHidden();
    await expect(tile).toBeFocused();
  }
  expect(backgrounds[0]).not.toBe(backgrounds[1]);
});
