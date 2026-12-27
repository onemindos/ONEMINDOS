// SPDX-License-Identifier: Apache-2.0
/**
 * Notes in three columns (WO-144), from writing to bringing back, on a real hub and in a real browser: the page tests
 * have no layout, no picture decoder and no hub that keeps the files. Once per number of columns.
 */
import { expect, test, type Page } from '@playwright/test';
import { hubEnv, type HubEnv } from '../lib/env';
import { skipUnlessExpected } from '../lib/expected';
import { signIn } from '../lib/session';

const env = hubEnv();
const E = env as HubEnv;
skipUnlessExpected('missing' in env, 'missing' in env ? env.missing : '');

// macOS writes a narrow no-break space (U+202F) before AM and PM; the hub used to refuse the file for it.
const SHOT = 'Screenshot 2026-12-26 at 1.02.03\u202fAM.png';
const SHOT_KEPT = /^Screenshot 2026-12-26 at 1\.02\.03 AM\.png/;

/** A picture nothing can press flat: every pixel another colour. */
async function noise(page: Page, side: number): Promise<Buffer> {
  const data = await page.evaluate((size) => {
    const canvas = document.createElement('canvas');
    canvas.width = canvas.height = size;
    const pen = canvas.getContext('2d')!;
    const pixels = pen.createImageData(size, size);
    let n = 1;
    for (let i = 0; i < pixels.data.length; i++) pixels.data[i] = i % 4 === 3 ? 255 : (n = (n * 48271) % 2147483647) & 255;
    pen.putImageData(pixels, 0, 0);
    return canvas.toDataURL('image/png').split(',')[1]!;
  }, side);
  return Buffer.from(data, 'base64');
}

for (const { width, height, columns, dark } of [
  { width: 1440, height: 900, columns: 3, dark: false },
  { width: 800, height: 800, columns: 2, dark: false },
  { width: 390, height: 844, columns: 1, dark: true },
]) test(`at ${width} by ${height} a note is written, gets a picture, is ticked, deleted and brought back`, async ({ page }) => {
  await page.emulateMedia({ colorScheme: dark ? 'dark' : 'light' });
  await page.setViewportSize({ width, height });
  await signIn(page, E.ownerToken);
  await page.goto('/apps/notes');
  const where = page.getByRole('navigation', { name: 'Where to look' });
  const list = page.getByRole('region', { name: 'Notes list' });
  const note = page.getByRole('region', { name: 'Open note' });
  const title = `Shopping at ${width} ${Date.now()}`;
  await expect(list).toBeVisible();
  if (columns > 1) await page.getByRole('button', { name: 'Maximise Notes' }).click();

  /** The columns that belong on the screen are there, side by side, and nothing sticks out. */
  const looksRight = async (open: boolean) => {
    const seen = columns === 1 ? [open ? note : list] : [list, note];
    for (const column of seen) await expect(column).toBeInViewport();
    if (columns === 1) await expect(open ? list : note).toBeHidden();
    await expect(where.getByRole('button', { name: /^Recently deleted/ })).toBeVisible({ visible: columns === 3 });
    if (columns > 1) {
      const [left, right] = [(await list.boundingBox())!, (await note.boundingBox())!];
      expect(left.x + left.width).toBeLessThanOrEqual(right.x + 1);
    }
    for (const column of seen) expect(await column.evaluate((el) => el.scrollWidth - el.clientWidth)).toBeLessThanOrEqual(1);
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  };
  const look = async (name: RegExp) => {
    if (columns < 3) await where.getByRole('button', { expanded: false }).click();
    await where.getByRole('button', { name }).click();
  };
  const back = async () => { if (columns === 1) await note.getByRole('button', { name: 'Back to the list' }).click(); };
  await looksRight(false);

  await list.getByRole('button', { name: 'New note' }).click();
  await note.getByRole('textbox', { name: 'Title' }).fill(title);
  await note.getByRole('textbox', { name: 'Text' }).click();
  await note.getByRole('button', { name: 'Checklist' }).click();
  await page.keyboard.type('milk');
  await page.keyboard.press('Enter');
  await page.keyboard.type('eggs');
  await expect(note.getByRole('textbox', { name: 'Text' })).toHaveValue('- [ ] milk\n- [ ] eggs');
  await looksRight(true);
  await page.keyboard.press('ControlOrMeta+Enter');
  const eggs = note.getByRole('checkbox', { name: 'eggs' });
  await expect(eggs).toBeVisible();

  await note.getByLabel('Files to add').setInputFiles([
    { name: SHOT, mimeType: 'image/png', buffer: await noise(page, 24) },
    { name: 'big.png', mimeType: 'image/png', buffer: await noise(page, 700) },
  ]);
  const shot = note.getByRole('button', { name: SHOT_KEPT });
  await expect(shot).toBeVisible();
  await expect(note.getByRole('button', { name: /^big\.(webp|jpg)/ })).toBeVisible();
  await expect(note.getByText('Made smaller to fit')).toBeVisible();
  for (const picture of await note.locator('img').all()) {
    await expect.poll(() => picture.evaluate((el) => (el as HTMLImageElement).naturalWidth)).toBeGreaterThan(0);
  }

  await eggs.click();
  await expect(eggs).toBeChecked();
  await expect(note.getByText('Saved', { exact: true })).toBeVisible();
  await page.reload();
  await expect(eggs).toBeChecked();
  await expect(shot).toBeVisible();
  await looksRight(true);

  // Text that is not saved stops the window from closing.
  await note.getByRole('textbox', { name: 'Title' }).fill(`${title} changed`);
  await page.getByRole('button', { name: 'Close Notes' }).click();
  const question = page.getByRole('dialog', { name: 'Save your changes?' });
  await question.getByRole('button', { name: 'Keep writing' }).click();
  await expect(note.getByRole('textbox', { name: 'Title' })).toHaveValue(`${title} changed`);
  await note.getByRole('button', { name: 'Undo changes' }).click();
  await expect(note.getByRole('textbox', { name: 'Title' })).toHaveValue(title);

  await note.getByRole('button', { name: 'Delete note' }).click();
  await page.getByRole('dialog', { name: 'Delete note?' }).getByRole('button', { name: 'Delete', exact: true }).click();
  await expect(list).toBeVisible();
  await expect(list.getByRole('link', { name: title })).toHaveCount(0);
  await look(/^Recently deleted/);
  await list.getByRole('button', { name: title }).click();
  await expect(note.getByRole('checkbox', { name: 'eggs' })).toBeDisabled();
  await note.getByRole('button', { name: 'Bring back' }).click();
  await expect(eggs).toBeEnabled();
  await expect(eggs).toBeChecked();
  await expect(shot).toBeVisible();
  await back();
  await expect(list.getByRole('link', { name: title })).toBeVisible();
  await looksRight(false);
});

test('an earlier version comes back, and several notes are changed at once, with the refused one named', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await signIn(page, E.ownerToken);
  const headers = { Authorization: `Bearer ${E.ownerToken}` };
  const records = '/v1/builtin-apps/notes/records';
  const stamp = Date.now();
  const [first, second] = [`Version ${stamp} a`, `Version ${stamp} b`];
  const fields = { kind: 'note', place_id: null, node_id: null, tags: [], shared_roles: [], shared_agents: [] };
  const made: { id: string; version: number }[] = [];
  for (const title of [first, second]) {
    const answer = await page.request.post(records, { headers: { ...headers, 'Idempotency-Key': crypto.randomUUID() }, data: { ...fields, title, body: 'First words' } });
    expect(answer.status()).toBe(201);
    made.push(await answer.json());
  }
  await page.goto(`/apps/notes/records/${made[0]!.id}`);
  await page.getByRole('button', { name: 'Maximise Notes' }).click();
  const list = page.getByRole('region', { name: 'Notes list' });
  const note = page.getByRole('region', { name: 'Open note' });
  await note.getByRole('button', { name: 'Write' }).click();
  await note.getByRole('textbox', { name: 'Text' }).fill('Second words');
  await note.getByRole('button', { name: 'Save note' }).click();
  await expect(note.getByText('Saved', { exact: true })).toBeVisible();
  await note.getByRole('button', { name: 'Read' }).click();
  await note.getByRole('button', { name: 'Earlier versions' }).click();
  const earlier = note.getByRole('complementary', { name: 'Earlier versions' });
  await earlier.locator('summary').first().click();
  await expect(earlier.getByText('First words')).toBeVisible();
  await earlier.getByRole('button', { name: 'Bring this version back' }).click();
  await expect(note.locator('form').getByText('First words')).toBeVisible();

  await list.getByRole('button', { name: 'Choose several notes' }).click();
  for (const title of [first, second]) await list.getByRole('checkbox', { name: `Choose ${title}` }).check();
  // Somebody saves the second one meanwhile, so the hub refuses to change the version that was chosen.
  const newer = await page.request.put(`${records}/${made[1]!.id}`, { headers, data: { ...fields, title: second, body: 'Newer', version: made[1]!.version } });
  expect(newer.status()).toBe(200);
  await list.getByRole('textbox', { name: 'Tag for the chosen notes' }).fill(`t${stamp}`);
  await list.getByRole('button', { name: 'Add tag' }).click();
  await expect(list.getByText(/^1 of 2 notes have the tag .* 1 refused: /)).toBeVisible();
  await expect(note.getByText(`t${stamp}`)).toBeVisible();
  await page.getByRole('navigation', { name: 'Where to look' }).getByRole('button', { name: new RegExp(`^t${stamp}`) }).click();
  await expect(list.getByRole('link', { name: first })).toBeVisible();
  await expect(list.getByRole('link', { name: second })).toHaveCount(0);
});
