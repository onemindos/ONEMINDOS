// SPDX-License-Identifier: Apache-2.0
// The page's end of the line to the box's own strip: what it says, which presses it takes, and the window a panel gets
// over a Debian program. The hub's end is tested in core/tests/test_screen_bar.py.
import { act, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { BarItem, BarProvider } from './barItem';
import { pageStyles, panelAddress } from './panelWindow';
import { barWords, plain, StripBridge } from './StripBridge';

class Line {
  static all: Line[] = [];
  static OPEN = 1;
  readyState = 0;
  sent: Record<string, unknown>[] = [];
  onopen?: () => void;
  onmessage?: (event: { data: string }) => void;
  onclose?: () => void;
  constructor(public address: string) { Line.all.push(this); }
  send(text: string) { this.sent.push(JSON.parse(text) as Record<string, unknown>); }
  close() { this.readyState = 3; }
  start() { this.readyState = 1; act(() => this.onopen?.()); }
  end() { this.readyState = 3; act(() => this.onclose?.()); }
  say(message: object) { act(() => this.onmessage?.({ data: JSON.stringify(message) })); }
  press(item: string, number = 1, late = 0) { this.say({ press: item, number, at: Date.now() - late }); }
  get done() { return this.sent.filter(one => 'done' in one).map(one => one.done); }
}

let front = true, opened: { address: string; child: Window }[] = [], blocked = false;
beforeEach(() => {
  Line.all = []; opened = []; front = true; blocked = false;
  vi.stubGlobal('WebSocket', Line);
  vi.spyOn(document, 'hasFocus').mockImplementation(() => front);
  vi.spyOn(window, 'focus').mockImplementation(() => undefined);
  vi.spyOn(window, 'open').mockImplementation(address => {
    if (blocked) return null;
    const frame = document.body.appendChild(document.createElement('iframe'));
    const child = frame.contentWindow!;
    Object.assign(child, {
      close: () => { frame.remove(); },
      CSSStyleSheet: class { replaceSync() { /* jsdom has none */ } },
      ResizeObserver: class { observe() { /* jsdom has none */ } },
    });
    opened.push({ address: String(address), child });
    return child;
  });
});
afterEach(() => { vi.useRealTimers(); vi.restoreAllMocks(); vi.unstubAllGlobals(); });

function start() {
  const view = render(<BarProvider><header>
    <StripBridge />
    <BarItem id="health" title="Health" label="Box health" tone="warn">{() => <button>health inside</button>}</BarItem>
    <BarItem id="stop" title="STOP" label="STOP" content={<>STOP</>}>{() => <button>stop inside</button>}</BarItem>
    <BarItem id="space" title="Space" label="Space">{({ run }) => <>
      <button onClick={() => run(() => did('shown'))}>shows something</button><button onClick={() => run(() => did('quiet'), true)}>shows nothing</button>
      <a href="#there">leads there</a></>}</BarItem>
    <BarItem id="secret" title="Secret" label="Secret" content={<>not for the strip</>}>{() => <button>secret inside</button>}</BarItem>
  </header></BarProvider>);
  const line = Line.all[0]!;
  line.start();
  return { ...view, line };
}
const did = vi.fn();
const windows = () => document.querySelectorAll('iframe').length;

it('says what the items of the bar say, and only those of the fixed list', () => {
  const { line } = start();
  expect(line.address).toBe('ws://localhost:3000/v1/instance/screen/bar');
  expect(line.sent).toEqual([{ words: { look: expect.stringMatching(/^(light|dark)$/), items: { health: { tone: 'warn' }, stop: { text: 'STOP' }, space: {} } } }]);
  expect(JSON.stringify(line.sent)).not.toContain('not for the strip');
});

it('says it again when an item changes, and not when nothing did', async () => {
  vi.useFakeTimers();
  const { line } = start();
  line.press('health');
  await act(() => vi.advanceTimersByTimeAsync(200));
  expect(line.sent.at(-1)).toMatchObject({ words: { items: { health: { tone: 'warn', open: true } } } });
  const count = line.sent.length;
  await act(() => vi.advanceTimersByTimeAsync(2_000));
  expect(line.sent).toHaveLength(count);
});

it('makes one short line of plain text of a name', () => {
  expect(plain('  My\n\u202Espace\u0007  one ')).toBe('My space one');
  expect([...plain('🙂'.repeat(200))]).toHaveLength(80);
  document.body.innerHTML = '<div data-bar-item="space"><button data-bar-trigger><b>&lt;b&gt;Home&lt;/b&gt;</b></button></div>';
  expect(barWords(document.body).items.space).toEqual({ text: '<b>Home</b>' }); // text; the strip escapes it
});

it('answers that it is here', () => {
  const { line } = start();
  line.say({ here: true });
  expect(line.sent.at(-1)).toEqual({ here: true });
});

it('opens a panel in the page while OneMind is in front, and closes it with the same press', () => {
  const { line } = start();
  line.press('stop', 7);
  expect(screen.getByRole('button', { name: 'stop inside' })).toBeInTheDocument();
  line.press('health', 8);
  expect(screen.queryByRole('button', { name: 'stop inside' })).toBeNull();
  line.press('health', 9);
  expect(screen.queryByRole('button', { name: 'health inside' })).toBeNull();
  expect(line.done).toEqual([7, 8, 9]);
  expect(window.open).not.toHaveBeenCalled();
});

it.each([
  ['an item that is not of the fixed list', 'secret', 0],
  ['an item that the bar does not have now', 'battery', 0],
  ['a press that came too late', 'stop', 500],
])('does nothing and says nothing for %s', (_, item, late) => {
  const { line } = start();
  line.press(item, 3, late);
  expect(screen.queryByRole('button', { name: /inside/ })).toBeNull();
  expect(line.done).toEqual([]);
});

it('gives the panel a window of its own over a Debian program, one at a time', () => {
  front = false;
  const { line } = start();
  line.press('stop');
  expect(windows()).toBe(1);
  expect(opened[0]!.address).toMatch(/^about:blank#onemind-panel-[LR]-[01]{12}$/);
  expect(opened[0]!.child.document.body.textContent).toBe('stop inside');
  expect(screen.queryByRole('button', { name: 'stop inside' })).toBeNull(); // there, not here too
  line.press('health');
  expect(windows()).toBe(1);
  expect(opened[1]!.child.document.body.textContent).toBe('health inside');
  line.press('health');
  expect(windows()).toBe(0);
  expect(window.focus).not.toHaveBeenCalled(); // the program stays in front
});

it('has the focus inside a panel in its own window, so that the keys work there at once', () => {
  front = false;
  const { line } = start();
  line.press('stop');
  const inside = opened[0]!.child.document;
  expect(inside.activeElement).toHaveClass('bar-panel');
  fireEvent.keyDown(inside.activeElement!, { key: 'End' });
  expect(inside.activeElement).toBe(inside.querySelector('button'));
});

it.each([
  ['Esc', (child: Window) => fireEvent.keyDown(child.document.body, { key: 'Escape' })],
  ['a click outside', (child: Window) => fireEvent.blur(child)],
])('closes that window with %s', (_, act_) => {
  front = false;
  const { line } = start();
  line.press('stop');
  act_(opened[0]!.child);
  expect(windows()).toBe(0);
  expect(screen.queryByRole('button', { name: 'stop inside' })).toBeNull();
});

it('leaves a panel closed when the click that closes it took its focus first, and opens it at the next press', () => {
  vi.useFakeTimers();
  front = false;
  const { line } = start();
  line.press('stop', 1);
  fireEvent.blur(opened[0]!.child);
  line.press('stop', 2);
  expect(windows()).toBe(0);
  expect(line.done).toEqual([1, 2]);
  line.press('stop', 3);
  expect(windows()).toBe(1);
  fireEvent.blur(opened[1]!.child);
  line.press('health', 4);                       // another item is never the same click
  expect(windows()).toBe(1);
  fireEvent.blur(opened[2]!.child);
  vi.advanceTimersByTime(400);
  line.press('health', 5);                       // a click elsewhere, and later a press
  expect(windows()).toBe(1);
});

it('closes that window when the hub ends the line, as at a lock, and does not open it again with the next line', async () => {
  vi.useFakeTimers();
  front = false;
  const { line } = start();
  line.press('stop');
  line.end();
  expect(windows()).toBe(0);
  await act(() => vi.advanceTimersByTimeAsync(1_100));
  expect(Line.all).toHaveLength(2);
  Line.all[1]!.start();
  expect(windows()).toBe(0);
  expect(screen.queryByRole('button', { name: 'stop inside' })).toBeNull();
});

it('goes with the page: no window and no new line stay behind', async () => {
  vi.useFakeTimers();
  front = false;
  const { line, unmount } = start();
  line.press('stop');
  unmount();
  expect(windows()).toBe(0);
  expect(line.readyState).toBe(3);
  line.end();
  await vi.advanceTimersByTimeAsync(20_000);
  expect(Line.all).toHaveLength(1);
});

it.each([
  ['shows something', 1, 'shown'], ['leads there', 1, undefined], ['shows nothing', 0, 'quiet'],
])('after a choice in a panel over a program that %s, asks the strip for the front %i times and leaves no window', (name, times, done) => {
  front = false; did.mockClear();
  const { line } = start();
  line.press('space');
  const child = opened[0]!.child;
  fireEvent.click([...child.document.querySelectorAll('button, a')].find(one => one.textContent === name)!);
  expect(line.sent.filter(one => one.front === true)).toHaveLength(times);
  expect(did.mock.calls).toEqual(done ? [[done]] : []);
  expect(windows()).toBe(0);
  expect(window.focus).not.toHaveBeenCalled(); // over a program the browser ignores it (seen on the box, 2026-12-31)
});

it('leaves an open question alone and brings the page to the front for it', () => {
  front = false;
  const { line } = start();
  const question = document.body.appendChild(document.createElement('div'));
  question.setAttribute('aria-modal', 'true');
  line.press('stop', 4);
  expect(windows()).toBe(0);
  expect(line.sent.filter(one => 'front' in one)).toEqual([{ front: true }]);
  expect(line.done).toEqual([4]);
  question.remove();
});

it('keeps the panel in the page when the browser gives no window', () => {
  front = false; blocked = true;
  const { line } = start();
  line.press('stop', 5);
  expect(screen.getByRole('button', { name: 'stop inside' })).toBeInTheDocument();
  expect(line.done).toEqual([5]);
});

it('writes the place of a panel in twelve bits, and answers size questions of the styles for the page', () => {
  expect(panelAddress('L', 5)).toBe('about:blank#onemind-panel-L-000000000101');
  expect(panelAddress('R', -3)).toBe('about:blank#onemind-panel-R-000000000000');
  expect(panelAddress('R', 99_999)).toBe('about:blank#onemind-panel-R-111111111111');
  vi.stubGlobal('CSSGroupingRule', CSSMediaRule); // jsdom does not name the group
  const style = document.head.appendChild(document.createElement('style'));
  style.textContent = '.a{color:red}@media (max-width: 700px){.b{color:blue}}@media (min-width: 701px){.c{color:green}}';
  const text = pageStyles([style.sheet!], query => query.includes('min-width'));
  expect(text).toContain('.a');
  expect(text).toContain('.c');
  expect(text).not.toContain('.b');
  expect(text).not.toContain('@media');
  style.remove();
});
