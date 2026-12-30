// SPDX-License-Identifier: Apache-2.0
import { expect, test } from '@playwright/test';
import { getAppIdentity } from '../../src/components/appIdentity';
import { expectLive, liveHub, signIn } from './sample-hub';
import { DASH_URL } from './screens';

for (const [id, path] of [
  ['legacy', 'legacy'],
  ['map', 'map'],
  ['work', 'work'],
  ['library', 'apps/library'],
  ['updates', 'updates'],
] as const) {
  test(`the ${id} dock tile and window display the shared app name`, async ({ page }) => {
    await signIn(page);
    const hub = await liveHub(page, { spaces: true, books: id === 'library' });
    await page.goto(DASH_URL + path);

    const frame = page.locator(`[data-window-id="${id}"]`);
    await expect(frame).toHaveCount(1);
    const windowTitle = frame.locator('.wm-title-text');
    const dockTitle = page.getByRole('navigation', { name: 'Main' })
      .locator('[aria-current="page"] .dsk-dock-label');
    await expect(windowTitle).toBeVisible();
    await expect(dockTitle).toBeVisible();
    await expect(windowTitle).toHaveText(getAppIdentity(id)!.name);
    await expect(dockTitle).toHaveText(await windowTitle.innerText());
    if (id === 'updates') await expect(frame.getByRole('heading', { level: 1 })).toHaveText(getAppIdentity(id)!.name);
    expectLive(hub);
  });
}
