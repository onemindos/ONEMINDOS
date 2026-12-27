// SPDX-License-Identifier: Apache-2.0
import { expect, test, type Locator } from '@playwright/test';
import { contrast, rgbToHex } from '../../../ui/src/customize/color';
import { hubEnv, type HubEnv } from '../lib/env';
import { skipUnlessExpected } from '../lib/expected';
import { signIn } from '../lib/session';

const env = hubEnv();
const E = env as HubEnv;
skipUnlessExpected('missing' in env, 'missing' in env ? env.missing : '');

// These are the eight colours the Spaces dock already gave individual screens.
const individualColours = {
  home: '#2f6f76',
  map: '#387a46',
  approvals: '#1e6870',
  files: '#3b7dd8',
  market: '#ad5825',
  backups: '#5b6470',
  fabric: '#0d1424',
  trash: '#626e6a',
};

function opaqueHex(css: string): string {
  const rgb = /^rgb\((\d+), (\d+), (\d+)\)$/.exec(css);
  if (!rgb) throw new Error(`Expected an opaque colour, got ${css}`);
  return rgbToHex({ r: Number(rgb[1]), g: Number(rgb[2]), b: Number(rgb[3]) });
}

async function checkTile(dock: Locator, id: string, expected: string, minimumContrast: number) {
  const tile = dock.locator(`[data-screen="${id}"]`);
  const icon = tile.locator('svg');
  await expect(tile).toBeInViewport();
  await expect(icon).toBeVisible();
  const background = opaqueHex(await tile.evaluate(el => getComputedStyle(el).backgroundColor));
  const foreground = opaqueHex(await icon.evaluate(el => {
    const style = getComputedStyle(el);
    return style.stroke === 'none' ? style.fill : style.stroke;
  }));
  expect.soft(background, `${id} tile background`).toBe(expected);
  expect.soft(foreground, `${id} icon colour`).toBe('#ffffff');
  expect.soft(contrast(foreground, background), `${id} icon contrast`).toBeGreaterThanOrEqual(minimumContrast);
}

for (const theme of ['light', 'dark'] as const) {
  test(`Spaces dock icons are readable and keep their individual colours in ${theme} mode`, async ({ page }) => {
    await page.emulateMedia({ colorScheme: theme });
    await page.setViewportSize({ width: 1440, height: 900 });
    await signIn(page, E.ownerToken);
    await page.goto('/settings/appearance');
    await expect(page.locator('html')).toHaveCSS('color-scheme', theme);
    const dock = page.getByRole('navigation', { name: 'Main', exact: true });

    // Apps and Terminal are always in the owner dock. Settings appears when its window opens.
    for (const id of ['apps', 'terminal', 'settings']) {
      await checkTile(dock, id, '#cc1f2b', 4.5);
    }
    for (const [id, colour] of Object.entries(individualColours)) {
      await checkTile(dock, id, colour, 3);
    }
    await expect(dock.locator('[data-screen="machines"]'), 'Machines is a part of Fabric, which has its tile above').toHaveCount(0);
  });
}
