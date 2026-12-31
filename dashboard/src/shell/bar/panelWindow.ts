// SPDX-License-Identifier: Apache-2.0
// On the box's own screen Debian's strip is the bar, over every program. With a program in front, a press there opens the
// panel of OneMind's own bar in a window of its own, right under the item: the program in front stays where it is. It is the page's own panel
// (a React portal), so there is no second one. labwc puts the window in its place and reads that from the address,
// the one thing a window of the page can say before it is on the screen (os: etc/xdg/onemind-labwc/rc.xml).
import { useCallback, useEffect, useMemo, useRef } from 'react';
import { flushSync } from 'react-dom';
import { useBar } from './barItem';

/** The address of a panel's window: the side of the screen it is measured from, and how far, in twelve bits. */
export function panelAddress(side: 'L' | 'R', distance: number): string {
  return `about:blank#onemind-panel-${side}-${Math.min(4095, Math.max(0, Math.round(distance))).toString(2).padStart(12, '0')}`;
}

/** From the click on the strip to the word about it here. A panel that lost the focus within this lost it to that click. */
const SAME_CLICK_MS = 300;

/** The page's styles as one text. A panel's window is as narrow as a phone, so what a rule asks about the size of the
 *  window is answered here for the page: the panel looks as it does there. */
export function pageStyles(sheets: Iterable<CSSStyleSheet>, matches: (query: string) => boolean): string {
  const text = (rules: CSSRuleList): string => [...rules].map(rule => {
    if (rule instanceof CSSMediaRule && /width|height/.test(rule.conditionText)) return matches(rule.conditionText) ? text(rule.cssRules) : '';
    if (!(rule instanceof CSSGroupingRule)) return rule.cssText;
    return `${rule.cssText.slice(0, rule.cssText.indexOf('{'))}{${text(rule.cssRules)}}`;
  }).join('\n');
  return [...sheets].map(sheet => text(sheet.cssRules)).join('\n');
}

/** Opens and closes the panel of an item in a window of its own. */
export function usePanelWindow() {
  const { open, show, setHost, front } = useBar();
  const now = useRef(open);
  now.current = open;
  const own = useRef<Window | null>(null);
  const left = useRef({ id: '', at: 0 });      // the panel that lost the focus last, and when

  /** The window goes. What it showed stays open only when it goes on in the page. */
  const away = useCallback((stays = false) => {
    const old = own.current;
    if (!old) return;
    own.current = null;                        // first: closing calls the window's own listeners
    setHost(null);
    if (!stays) show(null);
    old.close();
  }, [setHost, show]);

  const press = useCallback((id: string, at = Date.now()): boolean => {
    // The click that closes a panel took its focus first, so it is closed already: not open it again.
    if (!own.current && left.current.id === id && at - left.current.at < SAME_CLICK_MS) { left.current.id = ''; return true; }
    if (own.current) {
      const same = now.current === id;
      away();
      if (same) return true;
    }
    if (document.querySelector('[aria-modal="true"]')) { front.current(); return true; }   // a question waits for its answer
    if (document.hasFocus()) {                 // OneMind is in front: the panel stands in the page
      show(now.current === id ? null : id);
      return !!document.querySelector(`[data-bar-item="${CSS.escape(id)}"]`);
    }
    flushSync(() => show(id));                 // in the page first, for its size and its place
    const panel = document.querySelector<HTMLElement>(`[data-bar-item="${CSS.escape(id)}"] .bar-panel:not([hidden])`);
    if (!panel) { show(null); return false; }
    panel.getAnimations?.().forEach(one => one.finish());   // its real size, not the first moment of its way in
    const box = panel.getBoundingClientRect(), rest = window.innerWidth - box.right;
    const side = rest < box.left ? 'R' : 'L';
    const child = window.open(panelAddress(side, side === 'R' ? rest : box.left), '', `popup,width=${Math.round(box.width)},height=${Math.ceil(box.height)}`);
    if (!child) return true;                   // it stands in the page
    own.current = child;
    const doc = child.document, root = document.documentElement;
    doc.title = 'OneMind panel';
    const dress = () => { for (const name of root.getAttributeNames()) doc.documentElement.setAttribute(name, root.getAttribute(name)!); };
    dress();
    const look = new MutationObserver(dress);  // light or dark, chosen in the panel itself
    look.observe(root, { attributes: true });
    child.addEventListener('pagehide', () => look.disconnect());
    const styles = new (child as Window & typeof globalThis).CSSStyleSheet({ baseURL: document.baseURI });
    styles.replaceSync(pageStyles(document.styleSheets, query => window.matchMedia(query).matches));
    doc.adoptedStyleSheets = [styles];
    doc.body.className = 'dsk bar-window';
    const gone = () => { if (own.current === child) away(); };
    child.addEventListener('pagehide', gone);
    child.addEventListener('blur', () => { if (own.current === child) left.current = { id: now.current ?? '', at: Date.now() }; gone(); });      // a click outside, or another program
    child.addEventListener('keydown', event => { if (event.key === 'Escape') { event.preventDefault(); gone(); } });
    // A link leads to a screen of OneMind: the page comes to the front.
    child.addEventListener('click', event => { if ((event.target as Element).closest?.('a[href]')) front.current(); }, true);
    flushSync(() => setHost(doc.body));
    // The panel can grow (names to choose from, an answer of the hub): its window goes with it, as far as the screen allows.
    const most = window.innerHeight - box.top - 24, wide = Math.round(box.width);
    new (child as Window & typeof globalThis).ResizeObserver(([entry]) => {
      const high = Math.min(most, Math.ceil(entry!.borderBoxSize[0]!.blockSize));
      if (high !== child.innerHeight) child.resizeTo(wide, high);
    }).observe(doc.body.firstElementChild!);
    return true;
  }, [away, front, setHost, show]);

  // Its work is done (a link, a choice): no empty window stays while OneMind comes to the front.
  useEffect(() => { if (!open) away(); }, [open, away]);
  useEffect(() => {
    // A question that a panel asks ("Resume?", "Show that it is you") stands in the page, so the page comes to the front.
    const asks = new MutationObserver(() => {
      if (own.current && document.querySelector('[aria-modal="true"]')) { front.current(); away(true); }
    });
    asks.observe(document.body, { childList: true, subtree: true });
    const leave = () => own.current?.close();
    window.addEventListener('pagehide', leave);
    return () => { asks.disconnect(); window.removeEventListener('pagehide', leave); away(); };
  }, [away, front]);
  return useMemo(() => ({ press, away }), [press, away]);
}
