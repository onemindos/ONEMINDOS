// SPDX-License-Identifier: Apache-2.0
// Every text box, menu and check box looks like one (WO-80). Opens every page of the dashboard and every screen of the
// design system's demo, light, dark and at a phone's width, and reads what each field really looks like. A page needs no
// class for this: ui/src/styles/fields.css gives every plain <input>, <select> and <textarea> the look.
// The pages come from the source (dashPages in screens.ts), so a new page is tested without doing anything.
import { expect, test, type Locator, type Page, type TestInfo } from '@playwright/test';
import { expectLive, liveHub, signIn } from './sample-hub';
import { DASH_SCREENS, DASH_URL, dashPages, FIXED_TIME, missingUiRoutes, open, settle, UI_SCREENS, type DashPage } from './screens';

const DESK = { width: 1280, height: 860 };
const PHONE = { width: 390, height: 844 };

/** Fields that are drawn otherwise on purpose: what may differ, and why. Never more than ten. */
const ON_PURPOSE: Array<{ field: string; differs: Problem[]; why: string }> = [
  { field: '.spaces-divider', differs: ['height', 'border', 'text', 'column'], why: 'the bar between two panels of a Space: a thin line that is pulled, or moved with the arrow keys' },
  { field: '.om-cz-range input', differs: ['focus'], why: 'a slider with its own track: the ring is around its handle, and a page cannot read the look of a handle' },
  { field: '.oms-palette-input', differs: ['height', 'border'], why: 'the command bar: the whole top of the window is the field, with a line under it' },
];

/** Pages that surely have fields: reading none there means the test looked too early, or at the wrong place. */
const SURELY = ['ask', 'feed', 'market', 'search on a hub', 'settings', 'settings/appearance', 'settings/desktop', 'files on a hub', 'network on a hub', 'settings/time on a hub', 'app notes on a hub', 'app clock on a hub', 'app contacts on a hub', 'ui-store', 'ui-system-network', 'ui-shell-onboarding-2', 'dash-signin'];

type Problem = 'height' | 'border' | 'text' | 'focus' | 'name' | 'theme' | 'column' | 'box' | 'words';
interface Found { field: string; problems: Array<{ what: Problem; says: string }> }

/** Looks at every visible field of the page. Runs in the browser. */
function readFields({ phone, dark, onPurpose }: { phone: boolean; dark: boolean; onPurpose: Array<{ field: string; differs: string[] }> }): Found[] {
  // 40 px, or what the person chose in Settings, Appearance, Density: Compact.
  const touch = Math.min(40, parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--om-layout-touch-target')));
  const out: Found[] = [];
  const text = (el: Element | null | undefined) => (el?.textContent ?? '').replace(/\s+/g, ' ').trim();
  const seen = (el: Element) => el.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true });
  const edge = (el: Element) => { const s = getComputedStyle(el); return s.borderTopStyle !== 'none' && parseFloat(s.borderTopWidth) >= 1 && parseFloat(s.borderBottomWidth) >= 1; };
  const fields = Array.from(document.querySelectorAll<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>('input, select, textarea'));
  for (const el of fields) {
    if (['hidden', 'button', 'submit', 'reset', 'image'].includes(el.type) || el.closest('[inert], .om-visually-hidden, .excalidraw')) continue;
    const own = el.getBoundingClientRect();
    if (!seen(el) || own.width < 2 || own.height < 2) continue; // a choice drawn as a card or a segment hides its own circle
    const style = getComputedStyle(el);
    const labels = Array.from(el.labels ?? []);
    const name = [el.getAttribute('aria-label')?.trim(), (el.getAttribute('aria-labelledby') ?? '').split(/\s+/).map((id) => text(id ? document.getElementById(id) : null)).join(' ').trim(), labels.map(text).join(' ').trim(), el.title.trim()].find(Boolean);
    const problems: Found['problems'] = [];
    const free = new Set(onPurpose.filter((p) => el.matches(p.field)).flatMap((p) => p.differs));
    const say = (what: Problem, says: string) => { if (!free.has(what)) problems.push({ what, says }); };
    if (!name) say('name', 'has no name for a screen reader');

    // The colours of the theme, as the browser writes them where the field stands (setup shows a colour before it is chosen).
    const probe = el.parentElement!.appendChild(document.createElement('i'));
    const [quietEdge, wrongEdge, ring, accent] = ['control-border', 'bad-fg', 'focus', 'accent'].map((t) => { probe.style.color = `var(--om-color-${t})`; return getComputedStyle(probe).color; });
    probe.remove();

    const box = el.type === 'checkbox' || el.type === 'radio';
    const plain = !box && el.type !== 'range' && el.type !== 'color';
    // A composed field (a search with its sign, an address with its ending) is one box around a field without an edge.
    let frame: Element = el;
    if (plain) for (let up = el.parentElement, n = 0; !edge(frame) && up && n < 3 && up.querySelectorAll('input, select, textarea').length === 1; up = up.parentElement, n++) if (edge(up)) frame = up;
    const rect = frame.getBoundingClientRect();
    if (box) {
      if (Math.abs(own.width - 20) > 0.5 || Math.abs(own.height - 20) > 0.5) say('box', `is ${own.width} x ${own.height}, not 20 x 20`);
      const target = labels.filter(seen).map((l) => l.getBoundingClientRect().height);
      if (target.length && Math.max(...target) < touch) say('height', `can be hit on ${Math.round(Math.max(...target))} px of height, not ${touch}`);
      if (style.accentColor !== accent) say('box', `is drawn in ${style.accentColor}, not in the accent colour`);
    } else if (rect.height < touch) say('height', `is ${Math.round(rect.height)} px high, not ${touch}`);
    if (plain) {
      if (!edge(frame)) say('border', 'has no edge');
      else if (![el.getAttribute('aria-invalid') === 'true' ? wrongEdge : quietEdge, ring, accent].includes(getComputedStyle(frame).borderTopColor)) say('border', `has an edge in ${getComputedStyle(frame).borderTopColor}`);
      if (phone && parseFloat(style.fontSize) < 16) say('text', `has letters of ${style.fontSize}: a phone zooms in`);
      if (!/^("?Inter|var|ui-monospace)|mono/i.test(style.fontFamily) && style.fontFamily !== getComputedStyle(document.body).fontFamily) say('text', `is written in ${style.fontFamily}`);
    }
    if (!style.colorScheme.split(' ').includes(dark ? 'dark' : 'light')) say('theme', `opens its menu in "${style.colorScheme}"`);
    if (el.getAttribute('aria-invalid') === 'true') {
      const said = (el.getAttribute('aria-describedby') ?? el.getAttribute('aria-errormessage') ?? '').split(/\s+/).some((id) => id && text(document.getElementById(id)));
      const near = el.closest('form, fieldset, dialog, section, article, main')?.querySelector('[role="alert"], .om-hint');
      if (!said && !near) say('words', 'is wrong, and no words say so');
    }

    // Its column: the nearest part around it that has a width of its own. A part that scrolls by itself is fine.
    let column = frame.parentElement;
    while (column && ['inline', 'contents'].includes(getComputedStyle(column).display)) column = column.parentElement;
    if (column) {
      const c = column.getBoundingClientRect();
      const scrolls = (() => { for (let up: Element | null = column; up; up = up.parentElement) if (['auto', 'scroll'].includes(getComputedStyle(up).overflowX) && up.scrollWidth > up.clientWidth + 1) return true; return false; })();
      if (rect.right > c.right + 1.5 || rect.left < c.left - 1.5) say('column', `sticks out of its column by ${Math.round(Math.max(rect.right - c.right, c.left - rect.left))} px`);
      else if (!scrolls && (rect.right > innerWidth + 1.5 || rect.left < -1.5)) say('column', 'sticks out of the screen');
    }

    if (!el.disabled) {
      const parts = [el, el.parentElement, el.parentElement?.parentElement, el.parentElement?.parentElement?.parentElement].filter((p): p is HTMLElement => !!p);
      const look = () => parts.map((p) => { const s = getComputedStyle(p); return [s.outlineStyle, s.outlineWidth, s.outlineColor, s.boxShadow, s.borderTopColor].join('|'); });
      (document.activeElement as HTMLElement | null)?.blur();
      const before = look();
      const at = [scrollX, scrollY] as const;
      el.focus({ preventScroll: true });
      const after = look();
      const shown = parts.some((p) => { const s = getComputedStyle(p); return s.outlineStyle === 'solid' && parseFloat(s.outlineWidth) >= 2 && s.outlineColor === ring; })
        || after.some((a, i) => a !== before[i] && getComputedStyle(parts[i]!).boxShadow.includes(ring!));
      if (document.activeElement !== el) say('focus', 'cannot be reached with the keyboard');
      else if (!shown) say('focus', 'does not show that it is chosen');
      el.blur();
      scrollTo(...at);
    }
    const kind = el.tagName === 'INPUT' ? `input ${el.type}` : el.tagName.toLowerCase();
    out.push({ field: `${kind} "${(name ?? (el.id || el.getAttribute('name') || el.getAttribute('placeholder') || el.className || '?')).slice(0, 60)}"`, problems });
  }
  return out;
}

/** Opens what is folded, so its fields can be seen. */
async function unfold(page: Page): Promise<void> {
  await page.evaluate(() => { for (const d of Array.from(document.querySelectorAll('details'))) d.open = true; });
}

/** Buttons that open a form. */
const OPENS_A_FORM = /^(new|add|create|invite|edit|change|import|connect|schedule|set|write|type|choose|filter|search|ask)\b/i;

/** Reads the fields of the open page in every look and in the forms its buttons open, and says what is wrong. */
async function check(page: Page, info: TestInfo, page_: string, looks: Array<'light' | 'dark' | 'phone'>, forms?: string): Promise<void> {
  const found: string[] = [];
  let count = 0;
  for (const look of looks) {
    const phone = look === 'phone';
    await page.emulateMedia({ colorScheme: look === 'dark' ? 'dark' : 'light' });
    await page.setViewportSize(phone ? PHONE : DESK);
    await expect.poll(() => page.evaluate(() => window.innerWidth)).toBe(phone ? PHONE.width : DESK.width);
    await settle(page); // a window follows the new width in steps
    const read = async (where: string) => {
      await unfold(page);
      await expect(page.getByText("Could not read the hub's response"), `${page_}${where}: the page fell over, so its fields were not read`).toHaveCount(0);
      const fields = await page.evaluate(readFields, { phone, dark: look === 'dark', onPurpose: ON_PURPOSE });
      count += fields.length;
      for (const f of fields) for (const p of f.problems) found.push(`${page_}, ${look}${where}: ${f.field} ${p.says}`);
    };
    await read('');
    if (!phone || !forms) continue;
    const names = await page.locator(forms).getByRole('button', { name: OPENS_A_FORM }).evaluateAll((all) => (all as HTMLButtonElement[]).filter((b) => !b.disabled && b.checkVisibility()).map((b) => b.getAttribute('aria-label') ?? b.textContent!.trim()));
    for (const name of [...new Set(names)].slice(0, 12)) {
      const button = page.locator(forms).getByRole('button', { name, exact: true }).first();
      if (!(await button.isVisible()) || !(await button.isEnabled())) continue; // the form before this one hides it
      await button.evaluate((b) => (b as HTMLElement).click());
      await page.evaluate(() => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r))));
      await read(` after "${name}"`);
      await page.keyboard.press('Escape');
    }
  }
  await info.attach('fields', { body: JSON.stringify({ page: page_, count, found }), contentType: 'application/json' });
  expect.soft([...new Set(found)], `${page_}: ${count} fields read`).toEqual([]);
  if (SURELY.includes(page_) && looks.length > 1) expect(count, `${page_}: fields read`).toBeGreaterThan(0);
}

const quiet = (page: Page): Locator => page.getByRole('status').filter({ hasText: /^(Loading|Opening|Checking)\b/ });

/** Where the page stands. */
const place = (p: DashPage): string => p.path === '/' ? '.dsk-desktop' : p.path.startsWith('/display/') ? '.dash-display-panel' : '.dsk-window:not([hidden]) > .dsk-window-body:not([inert])';

async function openDash(page: Page, p: DashPage): Promise<void> {
  await page.goto(new URL(p.path, DASH_URL).href);
  await expect(page.locator(`${place(p)} > *`).first()).toBeAttached();
  await expect(quiet(page)).toHaveCount(0);
  await page.waitForLoadState('networkidle');
  await settle(page);
}

/** What the hub says about an app the dashboard draws itself. */
const hubApp = (id: string) => ({
  id, name: id, description: id, icon: 'apps', color: 'teal', route: `/apps/${id}`, panels: [], cli_group: id, mcp_tools: [], nats_subjects: [], roles: ['owner', 'adult'], kinds: ['one kind', 'another kind'],
  state: ['calls', 'nearby', 'find', 'weather', 'calculator', 'clock'].includes(id) ? 'existing' : 'records',
});

test('no screen is missing: every route of the demo and every page of the dashboard is opened here', () => {
  expect(missingUiRoutes(), 'routes of ui/demo without a line in UI_SCREENS (e2e/screens.ts)').toEqual([]);
  const names = dashPages().map((p) => p.name); // throws when a page cannot be opened
  expect(new Set(names).size).toBe(names.length);
  expect(names.length).toBeGreaterThan(90);
  expect(ON_PURPOSE.length).toBeLessThanOrEqual(10);
});

test('the check notices a raw field, a wrong one, and one that sticks out', async ({ page }) => {
  await open(page, UI_SCREENS[0]!, 'light');
  await page.setViewportSize(PHONE);
  const wrongs = async (html: string) => {
    await page.evaluate((h) => { document.querySelector('#t')?.remove(); document.body.insertAdjacentHTML('afterbegin', `<div id="t" style="width:300px">${h}</div>`); }, html);
    const all = await page.evaluate(readFields, { phone: true, dark: false, onPurpose: [] });
    return all[0]!.problems.map((p) => p.what);
  };
  expect(await wrongs('<label>Name <input></label>')).toEqual([]);
  expect(await wrongs('<label><input type="checkbox"> Yes</label>')).toEqual([]);
  expect(await wrongs('<input>')).toEqual(['name']);
  // What a browser draws by itself, without the shared style.
  const raw = 'style="all:revert"';
  expect(await wrongs(`<label>Name <input ${raw}></label>`)).toEqual(expect.arrayContaining(['height', 'border', 'text']));
  expect(await wrongs(`<label>Kind <select ${raw}><option>One</option></select></label>`)).toEqual(expect.arrayContaining(['height', 'text']));
  expect(await wrongs(`<label>Yes <input type="checkbox" ${raw}></label>`)).toEqual(expect.arrayContaining(['box']));
  expect(await wrongs('<label>Name <input style="outline:none;box-shadow:none"></label>')).toEqual(['focus']);
  expect(await wrongs('<label>Name <input style="width:340px;max-width:none"></label>')).toEqual(['column']);
  expect(await wrongs('<label>Name <input aria-invalid="true"></label>')).toEqual(['words']);
  expect(await wrongs('<label>Name <input style="color-scheme:dark"></label>')).toEqual(['theme']);
});

test('a person can tell the states of a field apart, light and dark', async ({ page }) => {
  for (const theme of ['light', 'dark'] as const) {
    await page.emulateMedia({ colorScheme: theme });
    await open(page, UI_SCREENS[0]!, theme);
    const looks = await page.evaluate(() => {
      document.body.insertAdjacentHTML('afterbegin', `<div id="t">
        <input id="filled" value="Kitchen"><input id="hint" placeholder="Kitchen"><input id="off" value="Kitchen" disabled>
        <input id="read" value="Kitchen" readonly><input id="wrong" value="Kitchen" aria-invalid="true"></div>`);
      const of = (id: string, pseudo?: string) => { const s = getComputedStyle(document.getElementById(id)!, pseudo); return { ink: s.color, ground: s.backgroundColor, edge: `${s.borderTopStyle} ${s.borderTopColor}`, sign: s.backgroundImage !== 'none', pointer: s.cursor }; };
      const out = { filled: of('filled'), hint: of('hint', '::placeholder'), off: of('off'), read: of('read'), wrong: of('wrong') };
      document.getElementById('t')!.remove();
      return out;
    });
    expect(looks.hint.ink, 'an empty hint is not as strong as an answer').not.toBe(looks.filled.ink);
    expect(looks.off).toMatchObject({ pointer: 'not-allowed' });
    expect(looks.off.ink).not.toBe(looks.filled.ink);
    expect(looks.off.ground).not.toBe(looks.filled.ground);
    expect(looks.read.ink).toBe(looks.filled.ink);
    expect(looks.read.edge).toMatch(/^dashed/);
    expect(looks.wrong.edge).not.toBe(looks.filled.edge);
    expect(looks.wrong.sign, 'a sign, not the colour alone').toBe(true);
    expect(looks.filled.sign).toBe(false);
  }
});

test('high contrast of the system keeps the edge of a field', async ({ page, browserName }) => {
  // Playwright cannot switch high contrast on in WebKit (Safari has no such mode): there the edge is read as it always is.
  if (browserName !== 'webkit') await page.emulateMedia({ forcedColors: 'active' });
  await open(page, UI_SCREENS[0]!, 'light');
  const edges = await page.evaluate(() => {
    document.body.insertAdjacentHTML('afterbegin', '<div id="t"><input><select><option>One</option></select><textarea></textarea><input type="date"><input type="file"></div>');
    return Array.from(document.querySelectorAll('#t > *')).map((el) => { const s = getComputedStyle(el); return s.borderTopStyle === 'solid' && parseFloat(s.borderTopWidth) >= 1 && s.borderTopColor !== s.backgroundColor; });
  });
  expect(edges).toEqual([true, true, true, true, true]);
});

test.describe('fields', { tag: '@fields' }, () => {
  for (const s of UI_SCREENS) {
    test(`${s.name} (demo of the design system)`, async ({ page }, info) => {
      for (const theme of ['light', 'dark'] as const) {
        await page.emulateMedia({ colorScheme: theme });
        await open(page, s, theme);
        await check(page, info, s.name, theme === 'light' ? ['light', 'phone'] : ['dark'], '#om-main');
      }
    });
  }

  for (const s of DASH_SCREENS.filter((d) => !d.signedIn)) {
    test(`${s.name}`, async ({ page }, info) => {
      await open(page, s, 'light');
      await check(page, info, s.name, ['light', 'dark', 'phone']);
    });
  }

  // Each page twice: as the demo, and with a hub that answers, because some forms show only in one of them. Two tests, so each
  // has a browser of its own: WebKit keeps the demo's script in memory and would show the demo again.
  for (const p of dashPages()) for (const hub of p.app || p.path.startsWith('/display/') ? [true] : [false, true]) {
    const name = hub ? `${p.name} on a hub` : p.name;
    test(`${name} (dashboard)`, async ({ page, browserName }, info) => {
      await page.setViewportSize(DESK);
      await page.clock.setFixedTime(FIXED_TIME);
      // WebKit here paints the blur behind the cards without a graphics card: solid cards, as in pages-fit.spec.ts.
      await signIn(page, browserName === 'webkit' ? { transparency: 'off' } : {});
      if (p.spaces) await page.addInitScript(() => window.localStorage.setItem('onemind.person.owner:desktop.spaces-preview', 'on'));
      const live = hub && await liveHub(page, { spaces: p.spaces, lists: true, more: { '/v1/system/time': { available: true, zone: 'America/New_York' }, '/v1/builtin-apps': p.app ? [hubApp(p.app)] : [], [`/v1/builtin-apps/${p.app}/records`]: [] } });
      await openDash(page, hub ? { ...p, path: p.path.replace('uptime-kuma', 'paperwork') } : p); // the app the sample hub has
      if (live) expectLive(live);
      await check(page, info, name, ['light', 'dark', 'phone'], place(p));
    });
  }
});
