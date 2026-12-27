// SPDX-License-Identifier: Apache-2.0
// Every text box, menu and check box looks like one (WO-80). Opens every page of the dashboard and every screen of the
// design system's demo, light, dark and at a phone's width, and reads what each field really looks like. A page needs no
// class for this: ui/src/styles/fields.css gives every plain <input>, <select> and <textarea> the look.
// The pages come from the source (dashPages in screens.ts), so a new page is tested without doing anything.
import { expect, test, type Locator, type Page, type TestInfo } from '@playwright/test';
import { expectLive, liveHub, signIn } from './sample-hub';
import { DASH_SCREENS, DASH_URL, dashPages, FIXED_TIME, missingUiRoutes, open, UI_SCREENS, urlFor, type DashPage, type Screen } from './screens';

const DESK = { width: 1280, height: 860 };
const PHONE = { width: 390, height: 844 };

/** Fields that are drawn otherwise on purpose: what may differ, and why. Never more than ten. */
const ON_PURPOSE: Array<{ field: string; differs: Problem[]; why: string }> = [
  { field: '.spaces-divider', differs: ['height', 'border', 'text', 'column'], why: 'the bar between two panels of a Space: a thin line that is pulled, or moved with the arrow keys' },
  { field: '.om-cz-range input', differs: ['focus'], why: 'a slider with its own track: the ring is around its handle, and a page cannot read the look of a handle' },
  { field: '.oms-palette-input', differs: ['height', 'border'], why: 'the command bar: the whole top of the window is the field, with a line under it' },
  { field: '.notes-title, .notes-writing', differs: ['border'], why: 'the note is the page: its title and text stand on the paper, and a line shows under them while they are chosen' },
  { field: '.notes-field', differs: ['height'], why: 'the small tools of the columns of Notes: 32 px for a mouse, 44 px for a finger (tested below)' },
  { field: '.notes-chip-new', differs: ['height', 'border'], why: 'the last chip in the row of tags in Notes: 28 px for a mouse, 44 px for a finger (tested below)' },
];

/** Buttons that sound like a form and bring no field a person can see, page by page. Any other one fails, and so does one of these once it brings a field. */
const EDITS_HOME = ['Edit Home', 'Edit Home and dock', 'Add widget']; // the widgets themselves can be moved, or one is picked
const NO_FORM: Record<string, string[]> = {
  ...Object.fromEntries(['ui-home', 'ui-home-edit', 'ui-home-errors', 'ui-home-fresh', 'ui-home-loading', 'ui-home-offline', 'ui-home-desktop', 'home', 'home on a hub'].map((p) => [p, EDITS_HOME])),
  // The Home window: its cards are moved, resized, removed or picked with buttons. Only a page of one's own has a name to type.
  'home /home on a hub': ['Edit Home'],
  // They ask for it at once, and it waits in Approvals.
  alerts: ['Ask to fix: Vaultwarden is not answering its health check'],
  'backups on a hub': ['Ask for a check'],
  'settings/standing-approvals on a hub': ['Create standing approval'], // its fields are on the page already
  'ui-system-account': ['Add a passkey', 'New token'],
  'ui-system-users': ['Invite'],
  'ui-system-backups': ['Add', 'Change…'],
  'ui-system-backups-empty': ['Add', 'Change…'],
  'ui-system-updates': ['Change…'],
  'ui-system-notifications': ['Add'],
  // The browser asks for the key, not the page.
  'settings/account': ['Add a passkey'],
  'settings/account on a hub': ['Add a passkey'],
  'settings/sign-in-keys on a hub': ['Add a key'],
  // A question with yes or no; and another page that opens.
  'files /files/trash on a hub': ['Ask to empty this trash'],
  'ui-network': ['Add a device'],
  // The demo only draws them: pressing them does nothing.
  'ui-gallery': ['Set up backups'],
  'ui-network-add': ['Add a device'],
  'ui-nodes': ['Add a node'],
  'ui-settings': ['Invite', 'New token', 'Set up…'],
  'ui-shell-states': ['Add a node'],
};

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

/**
 * Waits until the page has come to rest: nothing loads, and for 300 ms nothing in it was added or changed and no window,
 * dialog or field moved. A page in between two steps of its layout reads wrong. Movements are brought to their end first.
 * It looks at the clock and not at drawn frames: WebKit on the Linux runner sometimes draws none on Home (WK-1,
 * docs/testing/CI-MATRIX.md 1.5), and asking for a place works out the layout all the same.
 */
async function rest(page: Page, what: string): Promise<void> {
  const pages = page.url().startsWith(DASH_URL); // the demo has screens that show "loading" for good, to draw it
  do {
    if (pages) await expect(loading(page), `${what}: still loading`).toHaveCount(0);
    const still = await page.evaluate(async () => {
      if (!document.getElementById('at-rest')) {
        const style = document.head.appendChild(document.createElement('style'));
        style.id = 'at-rest';
        style.textContent = '*, *::before, *::after { animation: none !important; transition: none !important; scroll-behavior: auto !important; }';
      }
      await document.fonts.ready;
      const look = () => {
        for (const a of document.getAnimations()) if (a.effect?.getComputedTiming().endTime !== Infinity) a.finish();
        return Array.from(document.querySelectorAll('.dsk-window, [role="dialog"], [role="alertdialog"], input, select, textarea'), (el) => { const b = el.getBoundingClientRect(); return `${b.x},${b.y},${b.width},${b.height},${getComputedStyle(el).opacity}`; }).join('|');
      };
      return new Promise<boolean>((done) => {
        let last = look(), same = 0, looks = 0;
        const changes = new MutationObserver(() => { same = 0; });
        changes.observe(document, { subtree: true, childList: true, characterData: true, attributes: true });
        const every = window.setInterval(() => {
          const now = look();
          if (now === last) same++; else { last = now; same = 0; }
          if (same < 6 && ++looks < 300) return; // six looks, 50 ms apart
          window.clearInterval(every);
          changes.disconnect();
          done(same >= 6);
        }, 50);
      });
    });
    expect(still, `${what}: the page never comes to rest`).toBe(true);
  } while (pages && await loading(page).count());
}

type Look = 'light' | 'dark' | 'phone';
/** What was read so far, and what is wrong with it. `address` is where the page stood in the end, for a person who reads the report: nothing checks it. */
interface Reading { page: string; count: number; found: string[]; forms: string[]; without: string[]; address?: string }

/** Reads every field that shows, once the page stands still. */
async function read(page: Page, look: Look, into: Reading, where = ''): Promise<void> {
  await unfold(page);
  await rest(page, `${into.page}, ${look}${where}`);
  await expect(page.getByText("Could not read the hub's response"), `${into.page}${where}: the page fell over, so its fields were not read`).toHaveCount(0);
  const fields = await page.evaluate(readFields, { phone: look === 'phone', dark: look === 'dark', onPurpose: ON_PURPOSE });
  into.count += fields.length;
  for (const f of fields) for (const p of f.problems) into.found.push(`${into.page}, ${look}${where}: ${f.field} ${p.says}`);
}

/** How many fields a person can see that were not there the last time this looked. Runs in the browser. */
function newFields(): number {
  let fresh = 0;
  for (const el of Array.from(document.querySelectorAll('input:not([type="hidden"]), select, textarea'))) {
    const b = el.getBoundingClientRect();
    if (el.hasAttribute('data-was-there') || b.width < 2 || b.height < 2 || el.closest('[inert], .om-visually-hidden') || !el.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true })) continue;
    el.setAttribute('data-was-there', '');
    fresh++;
  }
  return fresh;
}

/** Whether it comes true, within the time every check here has. */
const comes = (it: () => Promise<boolean>): Promise<boolean> => expect.poll(it).toBe(true).then(() => true, () => false);

/** Buttons that open a form. */
const OPENS_A_FORM = /^(new|add|create|invite|edit|change|import|connect|schedule|set|write|type|choose|filter|search|ask)\b/i;

/**
 * Presses every button of the page that opens a form, one after the other on a page opened anew, waits until a field shows
 * that was not there before, and reads the form. A dialog alone is not enough: its fields can come later. A button that sends
 * a form already on the page opens none. Every other button without a new field is named in `without`, also one that is not
 * found again, and that fails the test unless NO_FORM knows it.
 */
async function readForms(page: Page, forms: string, reopen: () => Promise<void>, into: Reading): Promise<void> {
  const buttons = page.locator(forms).getByRole('button', { name: OPENS_A_FORM });
  // A button is known by its place among them and by its words. Two rows can both have an "Edit".
  const words = () => buttons.evaluateAll((all) => (all as HTMLButtonElement[]).map((b) => {
    if (b.tagName === 'INPUT' || (b.type === 'submit' && b.form) || b.disabled || !b.checkVisibility()) return null;
    const by = (b.getAttribute('aria-labelledby') ?? '').split(/\s+/).map((id) => (id && document.getElementById(id)?.textContent) || '').join(' ');
    return [b.getAttribute('aria-label'), by, b.textContent, b.title].map((t) => (t ?? '').replace(/\s+/g, ' ').trim()).find(Boolean) ?? b.outerHTML.slice(0, 80);
  }));
  let fresh = true;
  for (const [n, name] of (await words()).entries()) {
    if (name === null) continue;
    const what = `${into.page}: button "${name}"`;
    if (!fresh) {
      await reopen();
      await rest(page, what);
      if (!await comes(async () => (await words())[n] === name)) { into.without.push(`${name} (not there when the page is opened again)`); continue; }
    }
    fresh = false;
    await page.evaluate(newFields);
    await buttons.nth(n).evaluate((b) => (b as HTMLElement).click());
    const form = await comes(async () => (await page.evaluate(newFields)) > 0);
    (form ? into.forms : into.without).push(name);
    await read(page, 'phone', into, ` after "${name}"`);
  }
}

/** Reads the fields of the open page in every look and in the forms its buttons open, and says what is wrong. */
async function check(page: Page, info: TestInfo, page_: string, looks: Look[], forms?: { in: string; reopen: () => Promise<void> }): Promise<void> {
  const into: Reading = { page: page_, count: 0, found: [], forms: [], without: [] };
  for (const look of looks) {
    const phone = look === 'phone';
    await page.emulateMedia({ colorScheme: look === 'dark' ? 'dark' : 'light' });
    await page.setViewportSize(phone ? PHONE : DESK);
    await expect.poll(() => page.evaluate(() => window.innerWidth)).toBe(phone ? PHONE.width : DESK.width);
    // A window follows in steps: first it is a wide screen's window on a phone's screen, then the phone's sheet, which nobody can move.
    if (phone) await expect(page.locator('.wm-move')).toHaveCount(0);
    await read(page, look, into);
    const at = new URL(page.url());
    into.address = at.pathname + at.hash;
    if (phone && forms) await readForms(page, forms.in, forms.reopen, into);
  }
  await info.attach('fields', { body: JSON.stringify(into), contentType: 'application/json' });
  expect.soft([...new Set(into.found)], `${page_}: ${into.count} fields read`).toEqual([]);
  const known = NO_FORM[page_] ?? [];
  expect.soft(into.without.filter((b) => !known.includes(b)), `${page_}: buttons after which no field came`).toEqual([]);
  expect.soft(into.forms.filter((b) => known.includes(b)), `${page_}: buttons that bring a field now, so they leave NO_FORM`).toEqual([]);
  if (SURELY.includes(page_) && looks.length > 1) expect(into.count, `${page_}: fields read`).toBeGreaterThan(0);
}

/** Opens a screen of the demo as if for the first time. It waits for no drawn frame, as `open` does (WK-1); `rest` follows. */
async function openDemo(page: Page, s: Screen, theme: 'light' | 'dark'): Promise<void> {
  await page.clock.setFixedTime(FIXED_TIME);
  const url = urlFor(s, theme);
  const same = page.url().split('#')[0] === url.split('#')[0];
  await page.goto(url);
  if (same) await page.reload(); // another part after the # alone would leave the screen as it is
  await expect(page.locator('#om-main')).toBeVisible();
}

/** What stands there while a page loads: the grey bars while its script or data is on the way, or a line that says so. */
const loading = (page: Page): Locator => page.locator('.oms-state-loading').or(page.getByRole('status').filter({ hasText: /^(Loading|Opening|Checking)\b/ }));

/** Where the page stands. */
const place = (p: DashPage): string => p.path === '/' ? '.dsk-desktop' : p.path.startsWith('/display/') ? '.dash-display-panel' : '.dsk-window:not([hidden]) > .dsk-window-body:not([inert])';

async function openDash(page: Page, p: DashPage): Promise<void> {
  await page.goto(new URL(p.path, DASH_URL).href);
  await expect(page.locator(`${place(p)} > *`).first()).toBeAttached();
  await rest(page, p.name);
  if (p.name === 'overview') await expect(page.locator(place(p)).getByRole('heading', { name: 'This is your OneMind' }), 'the Overview itself, not Home').toBeVisible();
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

test('a page is read when it is there, also when its script comes late', async ({ page, browserName }) => {
  let late = 0;
  // Every script but the first one. They hold the pages.
  await page.route(/\/assets\/(?!index-)[^/]+\.js$/, async (route) => { late++; await new Promise((r) => setTimeout(r, 1500)); await route.continue(); });
  await page.setViewportSize(DESK);
  await page.clock.setFixedTime(FIXED_TIME);
  await signIn(page, browserName === 'webkit' ? { transparency: 'off' } : {}); // as for every page below
  const market = dashPages().find((p) => p.name === 'market')!;
  await openDash(page, market);
  // Counted at once, without waiting: this is what the check would read.
  expect(late, 'scripts that came late').toBeGreaterThan(0);
  expect(await page.locator('.oms-state-loading').count(), 'still loading').toBe(0);
  expect(await page.locator(place(market)).locator('input, select, textarea').count(), 'fields of the page').toBeGreaterThan(0);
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

/** Opens a light screen of the demo with these buttons on it. Each puts there what it opens, one part after the other, after so many ms. */
const opens = (page: Page, buttons: Array<{ name: string; parts: Array<{ after: number; html: string; in?: string }> }>) => async () => {
  await page.setViewportSize(PHONE);
  await open(page, UI_SCREENS.find((s) => s.name === 'ui-backup-kit')!, 'light');
  await page.evaluate((all) => {
    document.getElementById('t')?.remove();
    const at = document.body.insertAdjacentElement('afterbegin', document.createElement('div'))!;
    at.id = 't';
    for (const { name, parts } of all) {
      const b = at.appendChild(document.createElement('button'));
      b.textContent = name;
      b.onclick = () => { if (parts.length) b.remove(); for (const p of parts) window.setTimeout(() => (p.in ? document.querySelector(p.in)! : at).insertAdjacentHTML('beforeend', p.html), p.after); };
    }
  }, buttons);
};
const RAW = '<label>Name <input style="all:revert"></label>';

test('every form is waited for and read: in the page, late, and in a dialog that is there before its field', async ({ page }) => {
  const into: Reading = { page: 'a page', count: 0, found: [], forms: [], without: [] };
  // The first one opens inside the page, not in a dialog, and takes its button away. The others still have their turn.
  const reopen = opens(page, [
    { name: 'Add at once', parts: [{ after: 0, html: '<label>Name <input></label>' }] },
    { name: 'Add late', parts: [{ after: 500, html: RAW }] },
    { name: 'Add late', parts: [{ after: 1500, html: `<div role="dialog">${RAW}</div>` }] },
    { name: 'Add slowly', parts: [{ after: 0, html: '<div role="dialog"><h2>Add</h2></div>' }, { after: 1500, html: RAW, in: '#t [role="dialog"]' }] },
  ]);
  await reopen();
  await readForms(page, '#t', reopen, into);
  expect(into).toMatchObject({ forms: ['Add at once', 'Add late', 'Add late', 'Add slowly'], without: [] });
  const low = into.found.filter((f) => /after "Add [^"]*": input .* px high, not/.test(f)).map((f) => /after "([^"]*)"/.exec(f)![1]);
  expect(low, 'the raw field of each late form').toEqual(['Add late', 'Add late', 'Add slowly']);
});

test('a button after which no field comes is named: it does nothing, or its dialog stays empty', async ({ page }) => {
  const into: Reading = { page: 'a page', count: 0, found: [], forms: [], without: [] };
  const reopen = opens(page, [{ name: 'Add nothing', parts: [] }, { name: 'Add a dialog', parts: [{ after: 0, html: '<div role="dialog"><h2>Add</h2></div>' }] }]);
  await reopen();
  await readForms(page, '#t', reopen, into);
  expect(into).toMatchObject({ forms: [], without: ['Add nothing', 'Add a dialog'] });
});

test('a field that is too wide for a moment is no fault, and one that stays too wide is', async ({ page }) => {
  const wide = async (stays: boolean) => {
    await opens(page, [])();
    await page.evaluate((s) => {
      document.getElementById('t')!.innerHTML = '<div style="width:300px"><label>Name <input style="width:374px;max-width:none"></label></div>';
      if (!s) window.setTimeout(() => { document.querySelector<HTMLElement>('#t input')!.style.cssText = ''; }, 200);
    }, stays);
    const one: Reading = { page: 'a page', count: 0, found: [], forms: [], without: [] };
    await read(page, 'phone', one);
    return one.found.filter((f) => f.includes('sticks out of its column by'));
  };
  expect(await wide(false)).toEqual([]);
  expect(await wide(true)).toHaveLength(1);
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

test.describe('on a touch screen', () => {
  test.skip(({ browserName }) => browserName !== 'chromium', 'only Chromium can play a phone here: Firefox has no isMobile');
  test.use({ viewport: PHONE, hasTouch: true, isMobile: true });
  // ON_PURPOSE lets the height of these fields go, because a mouse gets smaller ones. A finger does not.
  test('the small fields of Notes are high enough for a finger', async ({ page }) => {
    await page.clock.setFixedTime(FIXED_TIME);
    await signIn(page);
    const live = await liveHub(page, { lists: true, more: { '/v1/builtin-apps': [hubApp('notes')], '/v1/builtin-apps/notes/records': [] } });
    await openDash(page, dashPages().find((p) => p.app === 'notes')!);
    expectLive(live);
    expect(await page.evaluate(() => matchMedia('(pointer: coarse)').matches), 'the window is used with a finger').toBe(true);
    const high = async (field: Locator, name: string) => expect.soft((await field.boundingBox())!.height, `${name}: height in px`).toBeGreaterThanOrEqual(40);
    await high(page.getByRole('searchbox', { name: 'Search notes' }), 'Search notes');
    await high(page.getByRole('combobox', { name: 'Order of the list' }), 'Order of the list');
    await page.getByRole('button', { name: 'New note', exact: true }).click();
    await high(page.getByRole('combobox', { name: 'Place' }), 'Place');
    await high(page.getByRole('combobox', { name: 'Add a tag' }), 'Add a tag');
  });
});

test.describe('fields', { tag: '@fields' }, () => {
  for (const s of UI_SCREENS) {
    test(`${s.name} (demo of the design system)`, async ({ page }, info) => {
      for (const theme of ['light', 'dark'] as const) {
        await page.emulateMedia({ colorScheme: theme });
        await openDemo(page, s, theme);
        await check(page, info, s.name, theme === 'light' ? ['light', 'phone'] : ['dark'], { in: '#om-main', reopen: () => openDemo(page, s, theme) });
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
  // The Overview belongs to the Spaces desktop: without it, it sends a person on to Home, and no field of it was ever read.
  for (const p of dashPages().map((one) => (one.name === 'overview' ? { ...one, spaces: true } : one))) for (const hub of p.app || p.path.startsWith('/display/') ? [true] : [false, true]) {
    const name = hub ? `${p.name} on a hub` : p.name;
    test(`${name} (dashboard)`, async ({ page, browserName }, info) => {
      await page.setViewportSize(DESK);
      await page.clock.setFixedTime(FIXED_TIME);
      // WebKit here paints the blur behind the cards without a graphics card: solid cards, as in pages-fit.spec.ts.
      await signIn(page, browserName === 'webkit' ? { transparency: 'off' } : {});
      if (p.spaces) await page.addInitScript(() => window.localStorage.setItem('onemind.person.owner:desktop.spaces-preview', 'on'));
      const live = hub && await liveHub(page, { spaces: p.spaces, lists: true, more: { '/v1/system/time': { available: true, zone: 'America/New_York' }, '/v1/builtin-apps': p.app ? [hubApp(p.app)] : [], [`/v1/builtin-apps/${p.app}/records`]: [] } });
      const opened = hub ? { ...p, path: p.path.replace('uptime-kuma', 'paperwork') } : p; // the app the sample hub has
      await openDash(page, opened);
      if (live) expectLive(live);
      await check(page, info, name, ['light', 'dark', 'phone'], { in: place(p), reopen: () => openDash(page, opened) });
    });
  }
});
