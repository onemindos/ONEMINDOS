// SPDX-License-Identifier: Apache-2.0
// Pages fit their window (WO-90): every page of the dashboard, in a window pulled from wide to narrow on a wide screen.
// A page may scroll down, never sideways, and no button, link, field, heading or picture may stick out or be cut.
import { expect, test, type Locator, type Page } from '@playwright/test';
import { readdirSync, readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { WALLPAPER_IDS } from '../../src/customize/wallpapers';
import { KNOWN_CUT } from './known-cut';
import { expectLive, liveHub, LONG_PERSON, LONG_WORD, signIn } from './sample-hub';
import { DASH_TOKEN, DASH_URL, FIXED_TIME, settle, watchErrors } from './screens';

const SCREEN = { width: 1920, height: 1080 };
const WIDTHS = [1600, 1100, 780, 480]; // 480 is the smallest window: a quarter of the screen

interface Line {
  /** Where to open it, when the path in screen.ts has a parameter. */
  path?: string;
  /** Not in a window: the desktop itself (Home, Overview) or a wall display. Then the screen gets the width. */
  on?: 'desktop' | 'display';
  /** Opened with the sample hub (sample-hub.ts); this text must be on the page, so the samples really arrived. */
  live?: string;
  /** WO-90 changed its styles: Firefox and WebKit check it too. */
  styled?: true;
  /** A Settings entry that opens another page of this list. */
  opens?: string;
}

/** One line for every page. The names are the folders in dashboard/src/screens and the files in settings-pages. */
const PAGES: Record<string, Line> = {
  activity: { styled: true }, 'add-machine': {}, agents: {}, alerts: {}, app: { path: '/apps/uptime-kuma', styled: true },
  approvals: { live: LONG_WORD, styled: true }, apps: {}, ask: {}, automation: {}, backups: { live: LONG_WORD, styled: true }, browser: { path: '/browser/uptime-kuma' },
  cameras: {}, connectors: {}, 'control-hub': {}, 'daily-ops': {}, dashboards: {}, 'desktop-apps': {}, devices: {}, display: { path: '/display/HDMI-A-1', on: 'display', live: 'Activity', styled: true },
  fabric: {}, feed: {}, 'file-sharing': {}, files: { live: LONG_WORD, styled: true }, graph: {}, health: {}, help: {}, home: { on: 'desktop', styled: true }, installed: { styled: true },
  legacy: { styled: true }, library: {}, 'library-books': { path: '/apps/library', live: 'The sample book', styled: true }, machines: {}, map: { styled: true }, market: { live: LONG_WORD, styled: true }, migrate: {}, modes: {}, network: { live: '2001:db8:85a3', styled: true },
  nodes: {}, onefleet: {}, onemcp: {}, oneradio: {}, overview: { path: '/', on: 'desktop', live: 'This is your OneMind', styled: true }, photos: {}, plugins: { live: LONG_WORD, styled: true },
  search: {}, settings: { live: 'Appearance', styled: true }, spaces: { path: '/spaces' }, spatial: {}, stop: {}, storage: {}, studio: {}, tak: {}, terminal: {}, tips: {}, troubleshoot: {},
  updates: {}, usage: {}, vault: {}, work: {}, world: {},
  'settings/about': {}, 'settings/accessibility': {}, 'settings/account': { live: LONG_PERSON, styled: true }, 'settings/activity-monitor': { styled: true }, 'settings/agents': {}, 'settings/ai': {},
  'settings/appearance': { styled: true }, 'settings/apps': {}, 'settings/automation': { opens: 'automation' }, 'settings/backups': { opens: 'backups' }, 'settings/care': {}, 'settings/default-apps': {},
  'settings/desktop': {}, 'settings/devices': { opens: 'nodes' }, 'settings/file-sharing': { opens: 'file-sharing' }, 'settings/lock-screen': {}, 'settings/network': { opens: 'network' }, 'settings/notifications': {}, 'settings/optional-features': {},
  'settings/permissions': {}, 'settings/plugin-keys': {}, 'settings/recovery': {}, 'settings/region': {}, 'settings/security': { styled: true }, 'settings/sign-in-keys': {}, 'settings/standing-approvals': {},
  'settings/storage': { opens: 'storage' }, 'settings/time': {}, 'settings/updates': { opens: 'updates' }, 'settings/users': { live: LONG_WORD, styled: true }, 'settings/verification': {},
};
const NEVER_LISTED = ['settings', 'settings/account', 'settings/appearance', 'settings/users', 'approvals', 'market', 'files', 'plugins', 'backups', 'network', 'home', 'overview'];

const SCREENS_DIR = fileURLToPath(new URL('../../../dashboard/src/screens/', import.meta.url));
const source = (page: string) => readFileSync(SCREENS_DIR + (page.startsWith('settings/') ? `settings-pages/${page.slice(9)}.ts` : `${page}/screen.ts`), 'utf8');
const pathOf = (page: string) => PAGES[page]!.path ?? (page.startsWith('settings/') ? `/${page}` : /\bpath: '([^']+)'/.exec(source(page))![1]!);

test('every page of the dashboard has a line in this test', () => {
  const folders = readdirSync(SCREENS_DIR, { withFileTypes: true }).filter((d) => d.isDirectory() && d.name !== 'settings-pages').map((d) => d.name);
  const settings = readdirSync(`${SCREENS_DIR}settings-pages`).filter((f) => f.endsWith('.ts')).map((f) => `settings/${f.slice(0, -3)}`);
  expect(Object.keys(PAGES).sort()).toEqual([...folders, ...settings].sort());
  for (const [page, line] of Object.entries(PAGES)) {
    const to = page.startsWith('settings/') ? /\bto: '([^']+)'/.exec(source(page))?.[1] : undefined;
    expect(to, `${page}: the page it opens`).toBe(line.opens && pathOf(line.opens));
  }
  for (const known of KNOWN_CUT) {
    expect(NEVER_LISTED, `${known.page} may not be on the list of known-cut.ts`).not.toContain(known.page);
    expect(PAGES, `${known.page} is not a page`).toHaveProperty([known.page]);
    expect(WIDTHS, `${known.page}: width`).toContain(known.width);
  }
});

/** What does not fit in `root`, in words. Runs in the browser. */
function findCut(root: Element): string[] {
  const out = new Set<string>();
  const PX = 1.5; // rounding
  const hides = (v: string) => v === 'hidden' || v === 'clip';
  const scrolls = (v: string) => v === 'auto' || v === 'scroll';
  const box = root.getBoundingClientRect();
  const page = { left: box.left + root.clientLeft, right: box.left + root.clientLeft + root.clientWidth };
  const say = (el: Element) => {
    const words = (el.getAttribute('aria-label') ?? el.textContent ?? '').replace(/\s+/g, ' ').trim().slice(0, 48);
    return `${el.tagName.toLowerCase()} "${words || el.className}"`;
  };
  for (const el of Array.from(root.querySelectorAll<HTMLElement>('button, a[href], input, select, textarea, summary, [role="button"], h1, h2, h3, h4, h5, h6, img, video, canvas, iframe, svg[role="img"]'))) {
    if (!el.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true })) continue;
    if (el.closest('.om-visually-hidden, [aria-hidden="true"], svg svg')) continue;
    const own = el.getBoundingClientRect();
    if (own.width < 2 || own.height < 2) continue;
    // The box of the element, and of the words in it: a long word can stick out of a box that fits.
    const rect = { left: own.left, right: own.right, top: own.top, bottom: own.bottom };
    const words = { left: Infinity, right: -Infinity, width: 0 };
    const texts = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
    while (texts.nextNode()) {
      const node = texts.currentNode;
      if (!node.textContent?.trim() || node.parentElement?.closest('.om-visually-hidden')) continue; // only screen readers get that text
      const range = document.createRange();
      range.selectNodeContents(node);
      const b = range.getBoundingClientRect();
      if (b.width <= 1) continue;
      words.left = Math.min(words.left, b.left); words.right = Math.max(words.right, b.right); words.width = words.right - words.left;
    }
    const style = getComputedStyle(el);
    if (words.width > 1) {
      if (hides(style.overflowX)) {
        if (style.textOverflow !== 'ellipsis' && el.scrollWidth > el.clientWidth + PX) out.add(`${say(el)} is cut by itself`);
      } else if (!scrolls(style.overflowX)) { rect.left = Math.min(rect.left, words.left); rect.right = Math.max(rect.right, words.right); }
    }
    if (/^H[1-6]$/.test(el.tagName) && words.width > 1 && words.left - page.left < 6) out.add(`${say(el)} touches the edge`);
    // Up through everything that surrounds it, to the page.
    let fixed = style.position === 'fixed';
    let inScroller = false;
    for (let up = el.parentElement; up && up !== root; up = up.parentElement) {
      const s = getComputedStyle(up);
      const b = up.getBoundingClientRect();
      const edge = { left: b.left + up.clientLeft, right: b.left + up.clientLeft + up.clientWidth, top: b.top + up.clientTop, bottom: b.top + up.clientTop + up.clientHeight };
      if (s.display === 'inline' || s.display === 'contents') continue;
      fixed ||= s.position === 'fixed';
      if (scrolls(s.overflowX) && up.scrollWidth > up.clientWidth) {
        // A part that scrolls by itself (a table, a strip of cards): its content is reached there. The part itself must fit.
        inScroller = true;
        // Not fine: a table whose rows became cards (components.css, narrow page). Cards can shrink, so they never scroll.
        const row = up.querySelector('table tbody tr');
        if (row && getComputedStyle(row).display === 'block') out.add(`the cards in "${up.getAttribute('aria-label')}" slide sideways`);
        rect.left = edge.left; rect.right = edge.right;
      } else if (hides(s.overflowX) && (rect.right > edge.right + PX || rect.left < edge.left - PX)) {
        if (s.textOverflow !== 'ellipsis') out.add(`${say(el)} is cut by .${String(up.className).split(' ')[0]}`);
        rect.left = Math.max(rect.left, edge.left); rect.right = Math.min(rect.right, edge.right);
      }
      if (scrolls(s.overflowY)) { rect.top = edge.top; rect.bottom = edge.bottom; }
      else if (hides(s.overflowY) && !inScroller && (rect.bottom > edge.bottom + PX + 1 || rect.top < edge.top - PX - 1)) {
        out.add(`${say(el)} is cut in height by .${String(up.className).split(' ')[0]}`);
        rect.top = Math.max(rect.top, edge.top); rect.bottom = Math.min(rect.bottom, edge.bottom);
      }
    }
    if (fixed) out.add(`${say(el)} is fixed to the screen inside a page`);
    else if (rect.right > page.right + PX || rect.left < page.left - PX) out.add(`${say(el)} sticks out of the window`);
  }
  const slides = root.scrollWidth - root.clientWidth;
  if (slides > 1) {
    // Name what is widest, so the person who reads this knows where to look.
    const widest = Array.from(root.querySelectorAll<HTMLElement>('*')).filter((el) => !el.closest('svg svg, .om-visually-hidden'))
      .reduce<[number, Element | null]>((best, el) => { const r = el.getBoundingClientRect().right; return r >= best[0] ? [r, el] : best; }, [-Infinity, null])[1];
    out.add(`the page slides sideways (${slides} px${widest ? `, ${say(widest)}` : ''})`);
  }
  return [...out].sort();
}

/** Opens a page and returns the place it is in. */
async function openPage(page: Page, name: string, screen = SCREEN): Promise<Locator> {
  const line = PAGES[name]!;
  const spaces = line.on === 'desktop' ? name === 'overview' : /\bspacesOnly: true/.test(source(name));
  await page.setViewportSize(screen);
  await page.clock.setFixedTime(FIXED_TIME);
  // Every card blurs the wallpaper behind it. The WebKit of this test paints that blur without a graphics card: up to
  // 40 s for one move of the mouse on a page with many cards. So WebKit opens the pages with the dashboard's own
  // setting "Transparency: Off" (Settings, Appearance): solid cards of the same size, and every check stays the same.
  const solid = page.context().browser()!.browserType().name() === 'webkit';
  await signIn(page, solid ? { transparency: 'off' } : {});
  if (spaces) await page.addInitScript(() => window.localStorage.setItem('onemind.person.owner:desktop.spaces-preview', 'on'));
  const hub = line.live ? await liveHub(page, { spaces, books: name === 'library-books' }) : undefined;
  const errors = watchErrors(page);
  await page.goto(new URL(pathOf(name), DASH_URL).href);
  const place = line.on === 'desktop' ? page.locator('.dsk-desktop') : line.on === 'display' ? page.locator('.dash-display-panel').first() : page.locator('.dsk-window:not([hidden]) > .dsk-window-body:not([inert])');
  await place.waitFor({ timeout: 15_000 }).catch(() => { throw new Error(`${name} did not open: ${errors.slice(0, 4).join('\n').slice(0, 1500)}`); });
  if (hub) {
    expectLive(hub);
    await expect(place.getByText(line.live!).first()).toBeAttached();
  }
  // The page itself, not what stands there while it loads: the grey bars while its script or data is on the way, or a line that says so.
  await expect(place.locator('.oms-state-loading').or(place.getByRole('status').filter({ hasText: /^(Loading|Opening|Checking) / }))).toHaveCount(0, { timeout: 15_000 });
  if (solid && line.on !== 'display') await expect(page.locator('html')).toHaveAttribute('data-om-glass', 'off');
  await settle(page);
  return place;
}

/** Pulls the window to a width with the mouse, as a person does: the left edge to the side of the screen, then the right edge. */
async function pull(page: Page, place: Locator, width: number): Promise<void> {
  const front = page.locator('.dsk-window:not([hidden])').filter({ has: page.locator('.dsk-window-body:not([inert])') });
  // By its name from here on: a drag that misses the edge can bring what lies behind to the front.
  const frame = page.locator(`.dsk-window[data-window-id="${await front.getAttribute('data-window-id')}"]`);
  /** How far the edge is from `x`, and where to take hold of it. */
  const reach = async (edge: 'w' | 'e', x: number) => {
    const b = (await frame.boundingBox())!;
    const from = edge === 'w' ? b.x + 3 : b.x + b.width - 3;
    return { from, y: b.y + b.height / 2, off: Math.abs(from - x) };
  };
  const drag = async (edge: 'w' | 'e', x: number) => {
    // The window draws the last move of the mouse a moment after the button is let go (WebKit on a busy machine: some
    // 20 ms, seen as one of the three steps missing). So wait for it, and drag once more if the edge did not follow.
    for (let tries = 0; tries < 2; tries++) {
      const { from, y, off } = await reach(edge, x);
      if (off < 5) return;
      await page.mouse.move(from, y);
      await page.mouse.down();
      await page.mouse.move(x, y, { steps: 3 });
      await page.mouse.up();
      if (await expect.poll(async () => (await reach(edge, x)).off, { timeout: 2000, intervals: [20, 50, 100] }).toBeLessThan(5).then(() => true, () => false)) return;
    }
  };
  await drag('w', 3);
  await drag('e', width - 3);
  expect(Math.abs((await frame.boundingBox())!.width - width), `the window is ${width} px wide`).toBeLessThan(8);
  await place.evaluate(() => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r))));
}

for (const [name, line] of Object.entries(PAGES)) {
  if (line.opens) continue;
  test(`${name} fits its window @fit`, async ({ page }, info) => {
    test.skip(info.project.name !== 'chromium' && !line.styled, 'Firefox and WebKit check the pages whose styles changed');
    const place = await openPage(page, name);
    const found: string[] = [];
    for (const width of WIDTHS) {
      if (line.on) await page.setViewportSize({ width, height: SCREEN.height });
      else await pull(page, place, width);
      found.push(...(await place.evaluate(findCut)).map((what) => `${width}: ${what}`));
    }
    const known = KNOWN_CUT.filter((k) => k.page === name).map((k) => `${k.width}: ${k.what}`);
    const news = found.filter((f) => !known.some((k) => f.startsWith(k)));
    const gone = known.filter((k) => !found.some((f) => f.startsWith(k)));
    expect.soft(news, `${name}: cut at a window width`).toEqual([]);
    expect.soft(gone, `${name}: these fit now, delete them from known-cut.ts`).toEqual([]);
  });
}

test('a folder shown as a list keeps every name in its column @fit', async ({ page }) => {
  const place = await openPage(page, 'files');
  await place.getByRole('button', { name: 'Show list' }).click();
  const names = place.locator('.files-list-table tbody td:first-child button');
  await expect(names.filter({ hasText: LONG_WORD })).toHaveCount(1);
  for (const width of WIDTHS) {
    await pull(page, place, width);
    // Its box, and what is drawn of its words: a long name is shortened, and its ending stays.
    expect(await names.evaluateAll((all) => all.filter((name) => {
      const right = (el: Element) => el.getBoundingClientRect().right;
      return right(name) > right(name.closest('td')!) || right(name.querySelector('.files-entry-ending')!) > right(name) + 1;
    }).map((name) => name.getAttribute('aria-label'))), `${width}: names over the next column`).toEqual([]);
  }
});

// Each of these has a script of its own. The build puts small ones into the first script (Activity is there now), and that one cannot come late.
for (const [name, words] of [['backups', 'Backups'], ['home', /^Good /], ['display', 'Activity']] as const) {
  test(`${name} is measured when it is there, also when its script comes late`, async ({ page }) => {
    let late = 0;
    let before = -1;
    const heading = page.getByRole('heading', { level: 1, name: words });
    // Every script but the first one. They hold the pages.
    await page.route(/\/assets\/(?!index-)[^/]+\.js$/, async (route) => {
      const first = late++ === 0;
      await new Promise((r) => setTimeout(r, 1500));
      if (first) before = await heading.count();
      await route.continue();
    });
    const place = await openPage(page, name);
    // Counted at once, without waiting: this is what findCut would measure.
    expect(late, 'scripts that came late').toBeGreaterThan(0);
    expect(before, 'the heading while the first of them was held back').toBe(0);
    expect(await place.locator('.oms-state-loading').count(), 'still loading').toBe(0);
    expect(await place.getByRole('heading', { level: 1, name: words }).count(), 'the heading of the page').toBeGreaterThan(0);
  });
}

test('the check notices a page that is too wide, and a button that is cut', async ({ page }) => {
  const place = await openPage(page, 'settings/about');
  await pull(page, place, 480);
  expect(await place.evaluate(findCut)).toEqual([]);
  await place.evaluate((root) => root.insertAdjacentHTML('beforeend', '<div id="wide" style="width:900px"><button>Too far right</button></div>'));
  expect(await place.evaluate(findCut)).toEqual([expect.stringMatching(/^the page slides sideways/)]);
  await place.evaluate((root) => { root.querySelector<HTMLElement>('#wide button')!.style.marginLeft = '700px'; });
  expect(await place.evaluate(findCut)).toContain('button "Too far right" sticks out of the window');
  await place.evaluate((root) => { root.querySelector<HTMLElement>('#wide')!.style.cssText = 'width:200px;overflow:hidden'; });
  expect(await place.evaluate(findCut)).toEqual([expect.stringMatching(/^button "Too far right" is cut by/)]);
  await place.evaluate((root) => { root.querySelector<HTMLElement>('#wide')!.style.overflow = 'auto'; });
  expect(await place.evaluate(findCut), 'a part that scrolls by itself is fine').toEqual([]);
});

test('Home in the Console view: as many columns as before at every screen width, and its wallpaper covers the screen @fit', async ({ page }) => {
  await page.setViewportSize({ width: 400, height: 900 });
  await page.addInitScript((token) => {
    window.sessionStorage.setItem('onemind.token', token);
    window.localStorage.setItem('onemind.person.owner:shell.layout', 'console');
    window.localStorage.setItem('onemind.person.owner:onemind.appearance.v1', JSON.stringify({ appearance: { wallpaper: 'none' } }));
  }, DASH_TOKEN);
  await page.goto(DASH_URL);
  const grid = page.locator('.om-main .omh-appgrid').first();
  await grid.waitFor();
  await settle(page);
  const columns: Record<number, number> = {};
  for (const width of [400, 401, 412, 430]) {
    await page.setViewportSize({ width, height: 900 });
    await expect.poll(() => page.evaluate(() => window.innerWidth)).toBe(width);
    columns[width] = await grid.evaluate((el) => getComputedStyle(el).gridTemplateColumns.split(' ').length);
  }
  expect(columns).toEqual({ 400: 3, 401: 4, 412: 4, 430: 4 });
  const cards = page.locator('.om-main .omh-grid').first();
  const across: Record<number, number> = {};
  for (const width of [1100, 1101, 1280, 1380]) {
    await page.setViewportSize({ width, height: 900 });
    await expect.poll(() => page.evaluate(() => window.innerWidth)).toBe(width);
    across[width] = await cards.evaluate((el) => getComputedStyle(el).gridTemplateColumns.split(' ').length);
  }
  expect(across).toEqual({ 1100: 2, 1101: 4, 1280: 4, 1380: 4 });
  await page.setViewportSize({ width: 1600, height: 900 });
  expect(await page.locator('.omh-wall').evaluate((el) => { const b = el.getBoundingClientRect(); return [b.left, b.top, b.width >= document.documentElement.clientWidth, b.height >= window.innerHeight]; })).toEqual([0, 0, true, true]);
});

/** The lowest contrast of each heading of the desktop with what is painted behind its words. */
async function headingContrast(page: Page): Promise<Record<string, number>> {
  const heads = await page.locator('.dsk-desktop').evaluate((root) => {
    const rgb = (color: string) => {
      const c = document.createElement('canvas').getContext('2d')!;
      c.fillStyle = color; c.fillRect(0, 0, 1, 1);
      return Array.from(c.getImageData(0, 0, 1, 1).data.slice(0, 3));
    };
    const shown = root.getBoundingClientRect();
    return Array.from(root.querySelectorAll<HTMLElement>('h1, h2, h3')).flatMap((el) => {
      const range = document.createRange();
      range.selectNodeContents(el);
      const b = range.getBoundingClientRect();
      const inView = b.width > 2 && b.height > 2 && b.top >= shown.top && b.bottom <= Math.min(shown.bottom, window.innerHeight) && !el.closest('.om-visually-hidden, dialog');
      return inView ? [{ words: el.textContent!.trim(), color: rgb(getComputedStyle(el).color), x: Math.floor(b.x), y: Math.floor(b.y), w: Math.ceil(b.width), h: Math.ceil(b.height) }] : [];
    });
  });
  const hide = await page.addStyleTag({ content: '* { color: transparent !important; text-shadow: none !important; }' });
  const shot = (await page.screenshot()).toString('base64');
  await hide.evaluate((el) => (el as HTMLElement).remove());
  return page.evaluate(async ({ heads, shot }) => {
    const img = await createImageBitmap(new Blob([Uint8Array.from(atob(shot), (c) => c.charCodeAt(0))], { type: 'image/png' }));
    const c = document.createElement('canvas');
    c.width = img.width; c.height = img.height;
    const ctx = c.getContext('2d')!;
    ctx.drawImage(img, 0, 0);
    const lum = (p: ArrayLike<number>, i = 0) => [0.2126, 0.7152, 0.0722].reduce((sum, k, n) => {
      const v = p[i + n]! / 255;
      return sum + k * (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4);
    }, 0);
    const out: Record<string, number> = {};
    for (const h of heads) {
      const text = lum(h.color);
      const { data } = ctx.getImageData(h.x, h.y, h.w, h.h);
      let worst = 21;
      for (let i = 0; i < data.length; i += 4) {
        const back = lum(data, i);
        worst = Math.min(worst, (Math.max(text, back) + 0.05) / (Math.min(text, back) + 0.05));
      }
      out[h.words] = Math.round(worst * 100) / 100;
    }
    return out;
  }, { heads, shot });
}

for (const wallpaper of WALLPAPER_IDS) {
  test(`a heading can be read on the wallpaper ${wallpaper}, light and dark @fit`, async ({ page }, info) => {
    test.skip(info.project.name !== 'chromium' && wallpaper !== 'dawn', 'Firefox and WebKit check the wallpaper of a fresh box');
    await page.setViewportSize(SCREEN);
    await page.clock.setFixedTime(FIXED_TIME);
    await liveHub(page, { spaces: true, wallpaper });
    await signIn(page, { wallpaper });
    const low: string[] = [];
    const measure = async (where: string, head: string) => {
      for (const [mode, scheme, theme] of [['light', 'light', null], ['dark because the system is', 'dark', null], ['dark by choice', 'light', 'dark']] as const) {
        await page.emulateMedia({ colorScheme: scheme });
        await page.evaluate((t) => (t ? document.documentElement.setAttribute('data-theme', t) : document.documentElement.removeAttribute('data-theme')), theme);
        const found = await headingContrast(page);
        expect(Object.keys(found).some((h) => h.startsWith(head)), `${where}: its heading was measured`).toBe(true);
        for (const [words, ratio] of Object.entries(found)) if (ratio < 4.5) low.push(`${where}, ${mode}: "${words}" ${ratio}:1`);
      }
    };
    await page.goto(DASH_URL);
    await page.getByRole('heading', { name: 'This is your OneMind' }).waitFor();
    await settle(page);
    await measure('Overview', 'This is your OneMind');
    // Home stands on the desktop's own wallpaper.
    await page.unrouteAll({ behavior: 'ignoreErrors' });
    await liveHub(page);
    await page.goto(DASH_URL);
    await page.locator('.dsk-desktop h1').waitFor();
    await expect(page.locator('.om-cz-wallpaper')).toHaveAttribute('data-wallpaper', wallpaper);
    await settle(page);
    await measure('Home', 'Good ');
    expect(low).toEqual([]);
  });
}

test.describe('the Market in a small window', () => {
  const screen = { width: 1280, height: 860 };
  const parts = (place: Locator) => ({
    menu: place.getByRole('button', { name: 'Market menu' }),
    list: place.getByRole('navigation', { name: 'Market' }).getByRole('link'),
  });
  /** It is inside the part of the window that shows, and nothing covers it. */
  const inView = (el: Locator) => el.evaluate((h) => {
    const b = h.getBoundingClientRect();
    const w = h.closest('.dsk-window-body')!.getBoundingClientRect();
    const top = document.elementFromPoint(b.left + Math.min(b.width / 2, 40), b.top + b.height / 2);
    return b.height > 0 && b.top >= w.top && b.bottom <= Math.min(w.bottom, window.innerHeight) && (h === top || h.contains(top));
  });

  for (const [what, path, heading] of [['Discover', '/market', 'Market'], ['an app', '/market/photos', `${LONG_WORD} Photos`]] as const) {
    test(`${what}: its heading is in view when the window opens at 1280 x 860, and the whole list is one button away @fit`, async ({ page }) => {
      const place = await openPage(page, 'market', screen);
      const { menu, list } = parts(place);
      const h1 = place.getByRole('heading', { level: 1, name: heading, exact: true });
      if (path !== '/market') {
        await page.goto(new URL(path, DASH_URL).href);
        await expect(h1).toBeVisible();
        await expect(place.locator('.oms-state-loading')).toHaveCount(0);
        await settle(page);
      }
      expect(await place.evaluate((el) => { const s = getComputedStyle(el); return el.clientWidth - parseFloat(s.paddingLeft) - parseFloat(s.paddingRight); }), 'the window opens narrow').toBeLessThanOrEqual(760);
      expect(await inView(h1), 'the heading is in view').toBe(true);
      await expect(menu).toHaveAttribute('aria-expanded', 'false');
      await expect(list).toHaveCount(0);

      // With the keyboard: to the button, open it, and Tab goes through every entry in turn.
      for (let i = 0; i < 40 && !(await menu.evaluate((el) => el === document.activeElement)); i++) await page.keyboard.press('Tab');
      await expect(menu).toBeFocused();
      await page.keyboard.press('Enter');
      await expect(menu).toHaveAttribute('aria-expanded', 'true');
      await expect(list).toHaveCount(12);
      for (const entry of await list.all()) {
        await page.keyboard.press('Tab');
        await expect(entry).toBeFocused();
        expect(await inView(entry), `${await entry.textContent()} is in view when it has the focus`).toBe(true);
      }
      // With the mouse: every entry can be clicked (trial: scrolls to it and checks that nothing covers it).
      await menu.click();
      await expect(list).toHaveCount(0);
      await menu.click();
      for (const entry of await list.all()) await entry.click({ trial: true });

      // Choosing one opens it, folds the list again and shows the heading of the new page. Discover and Plugin are one
      // page to the router, so there the list has to fold by itself, and the focus stays on the button.
      if (path === '/market') {
        await list.filter({ hasText: 'Plugin' }).press('Enter');
        await expect(page).toHaveURL(/\/market\?plugins=1$/);
        await expect(list).toHaveCount(0);
        await expect(menu).toBeFocused();
        expect(await inView(h1), 'the heading after a choice with the keyboard').toBe(true);
        await menu.click();
      }
      await list.filter({ hasText: 'Requests' }).click();
      const chosen = place.getByRole('heading', { level: 1, name: 'Requests', exact: true });
      await expect(chosen).toBeVisible();
      await expect(list).toHaveCount(0);
      expect(await inView(chosen), 'the heading of the page that was chosen').toBe(true);
    });
  }

  test('from 761 px the list stands beside the page, without a button @fit', async ({ page }) => {
    const place = await openPage(page, 'market', { width: 1920, height: 860 });
    await pull(page, place, 1100);
    const { menu, list } = parts(place);
    const h1 = place.getByRole('heading', { level: 1 }).first();
    const room = (width: number) => place.evaluate((el, w) => { el.style.cssText = `box-sizing: content-box; flex: none; width: ${w}px`; }, width);
    for (const width of [1000, 761]) {
      await room(width);
      await expect(menu).toHaveCount(0);
      await expect(list).toHaveCount(12);
      const entry = (await list.first().boundingBox())!;
      expect(entry.x + entry.width, `${width}: beside the page`).toBeLessThan((await h1.boundingBox())!.x);
    }
    await room(760);
    await expect(menu).toHaveCount(1);
    await expect(list).toHaveCount(0);
  });
});
