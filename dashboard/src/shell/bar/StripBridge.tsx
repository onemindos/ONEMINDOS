// SPDX-License-Identifier: Apache-2.0
// On the box's own screen Debian's Waybar draws the bar. This is the page's end of the private line between the two
// (core: routers/screen_bar.py). Out: what the bar's items say now, read from the bar's own buttons, so the strip can only
// say what the bar says. In: the name of the item that was pressed there; its panel opens or closes here.
// And out, after a choice in a panel over a program: bring OneMind to the front, which the browser does not do itself.
import { useEffect, useRef } from 'react';
import { useBar } from './barItem';
import { usePanelWindow } from './panelWindow';

const ITEMS = ['onemind', 'space', 'app', 'app-notes', 'health', 'network', 'sound', 'battery', 'controls', 'stop', 'notifications'];
const LINE = '/v1/instance/screen/bar';
/** A press is for now. After a longer wait than this (the page hung) the strip has opened its own way out. */
const FRESH_MS = 400;
const SAY_MS = 150;
const AGAIN_MS = [1000, 2000, 5000];

interface Said { text?: string; count?: string; picture?: string; tone?: string; open?: boolean }

/** One line of plain text, not longer than the line carries. */
export function plain(text: string): string {
  return [...text.replace(/\s+/gu, ' ').replace(/\p{C}/gu, '').trim()].slice(0, 80).join('');
}

export function barWords(root: Element): { look: 'light' | 'dark'; items: Record<string, Said> } {
  const items: Record<string, Said> = {};
  for (const item of root.querySelectorAll<HTMLElement>('[data-bar-item]')) {
    const id = item.dataset.barItem!, button = item.querySelector<HTMLElement>(':scope > [data-bar-trigger]');
    if (!button || !ITEMS.includes(id)) continue;
    const text = plain((button.querySelector('time') ?? button).textContent ?? '');
    const count = button.querySelector('.bar-count')?.textContent;
    const picture = button.querySelector<HTMLElement>('[data-hue], [data-screen]');
    const tone = button.dataset.tone ?? (button.hasAttribute('data-unsaved') ? 'bad' : undefined);
    items[id] = {
      ...(text && { text }), ...(count && { count }), ...(tone && { tone }),
      ...(picture && { picture: picture.dataset.hue ?? picture.dataset.screen }),
      ...(button.getAttribute('aria-expanded') === 'true' && { open: true }),
    };
  }
  return { look: getComputedStyle(document.documentElement).colorScheme === 'light' ? 'light' : 'dark', items };
}

export function StripBridge() {
  const { open, host, show, front } = useBar();
  const { press, away } = usePanelWindow();
  const mark = useRef<HTMLSpanElement>(null);

  useEffect(() => {
    const bar = mark.current?.parentElement;
    if (!bar) return;
    let line: WebSocket | undefined, before = '', tries = 0, ended = false;
    let later: number | undefined, again: number | undefined;
    const say = () => {
      later = undefined;
      if (line?.readyState !== WebSocket.OPEN) return;
      const words = JSON.stringify({ words: barWords(bar) });
      if (words !== before) line.send(before = words);
    };
    const soon = () => { later ??= window.setTimeout(say, SAY_MS); };
    const connect = () => {
      const mine = line = new WebSocket(location.origin.replace(/^http/, 'ws') + LINE);
      mine.onopen = () => { tries = 0; before = ''; say(); };
      mine.onmessage = event => {
        const asked = JSON.parse(String(event.data)) as { here?: true; press: string; number: number; at: number };
        // The hub asks now and then: a page that hangs cannot answer, and then the strip shows nothing old.
        if (asked.here) return mine.send(JSON.stringify({ here: true }));
        if (!ITEMS.includes(asked.press) || Date.now() - asked.at > FRESH_MS) return;
        if (press(asked.press, asked.at) && mine.readyState === WebSocket.OPEN) mine.send(JSON.stringify({ done: asked.number }));
      };
      mine.onclose = () => {
        if (ended) return;
        // The hub ends the line at a lock, a sign-out and the end of the session: no panel stays open over a program.
        away();
        again = window.setTimeout(connect, AGAIN_MS[Math.min(tries++, AGAIN_MS.length - 1)]);
      };
    };
    front.current = () => { if (line?.readyState === WebSocket.OPEN) line.send(JSON.stringify({ front: true })); else window.focus(); };
    const items = new MutationObserver(soon), look = new MutationObserver(soon);
    items.observe(bar, { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: ['aria-expanded', 'data-tone', 'data-unsaved'] });
    look.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });
    const system = window.matchMedia?.('(prefers-color-scheme: light)');
    system?.addEventListener('change', soon);
    connect();
    return () => {
      ended = true;
      window.clearTimeout(later);
      window.clearTimeout(again);
      items.disconnect(); look.disconnect(); system?.removeEventListener('change', soon);
      line?.close();
      front.current = () => window.focus();
    };
  }, [press, away, front]);

  // Another program came to the front: a panel left open in the page behind it would be a surprise later.
  useEffect(() => {
    if (!open || host) return;
    const behind = () => show(null);
    window.addEventListener('blur', behind);
    return () => window.removeEventListener('blur', behind);
  }, [open, host, show]);
  return <span ref={mark} hidden />;
}
