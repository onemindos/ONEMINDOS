// SPDX-License-Identifier: Apache-2.0
// One rule for everything in the menu bar: a button, and its own panel right under it. One panel is open at a time;
// while one is open, the pointer or the left and right arrow keys open the next one, and Esc closes and gives the focus back.
import {
  createContext, useCallback, useContext, useEffect, useId, useLayoutEffect, useMemo, useRef, useState,
  type KeyboardEvent as ReactKey, type MouseEvent as ReactMouse, type PointerEvent as ReactPointer, type ReactNode, type RefObject,
} from 'react';
import { Icon, type IconName } from '@onemind/ui';
import { createPortal } from 'react-dom';
import './bar.css';

type How = 'press' | 'move';
interface Bar {
  open: string | null;
  how: How;
  show: (id: string | null, how?: How) => void;
  /** The body of the window of its own in which the open panel stands (over a Debian program), else it stands in the page. */
  host: HTMLElement | null;
  setHost: (host: HTMLElement | null) => void;
  /** Brings OneMind before the program in front. Over a program the browser does not do it by itself, so the strip does (StripBridge). */
  front: RefObject<() => void>;
}
const BarContext = createContext<Bar | null>(null);

/** A click this soon after the pointer opened a panel is the same movement, so it does not close it again. */
const SAME_MOVE_MS = 600;
const ITEM = '[data-bar-item]';
const itemOf = (node: EventTarget | null) => (node instanceof Element ? node.closest<HTMLElement>(ITEM) : null);
const itemNamed = (id: string) => document.querySelector<HTMLElement>(`[data-bar-item="${id}"]`);
const triggerOf = (item: HTMLElement | null) => item?.querySelector<HTMLElement>('[data-bar-trigger]') ?? null;
const inModal = (node: EventTarget | null) => node instanceof Element && !!node.closest('[aria-modal="true"]');
const modalOpen = () => !!document.querySelector('[aria-modal="true"]');
/** Left and right belong to the control itself here. */
const ownsSideKeys = (node: EventTarget | null) => node instanceof Element && !!node.closest('input, textarea, select, [contenteditable="true"]');
const shown = (node: Element) => getComputedStyle(node).display !== 'none';

function useBarState(): Bar {
  const [host, setHost] = useState<HTMLElement | null>(null);
  const front = useRef(() => window.focus());
  const [{ open, how }, setState] = useState<{ open: string | null; how: How }>({ open: null, how: 'press' });
  /** What had the focus when a panel was opened from outside the bar: it gets the focus back. */
  const from = useRef<HTMLElement | null>(null);
  /** The panel that is open now, also for a listener of the moment before. */
  const now = useRef<string | null>(null);
  const show = useCallback((id: string | null, next: How = 'press') => {
    const focused = document.activeElement;
    if (id) { if (!itemOf(focused)) from.current = focused instanceof HTMLElement && focused !== document.body ? focused : null; }
    else from.current = null;
    now.current = id;
    setState({ open: id, how: next });
  }, []);

  useEffect(() => {
    if (!open) return;
    const onKey = (event: KeyboardEvent) => {
      if (modalOpen() || event.altKey || event.ctrlKey || event.metaKey) return;
      if (event.key === 'Escape') {
        event.preventDefault();
        const back = from.current?.isConnected ? from.current : triggerOf(itemNamed(open));
        show(null);
        back?.focus();
        // On a phone an item can stand in the control centre only: the focus goes there.
        if (back && document.activeElement !== back) triggerOf(itemNamed('controls'))?.focus();
        return;
      }
      const way = { ArrowLeft: -1, ArrowRight: 1 }[event.key];
      if (!way || ownsSideKeys(event.target)) return;
      const all = [...document.querySelectorAll<HTMLElement>(ITEM)].filter(item => { const trigger = triggerOf(item); return trigger && shown(trigger); });
      const at = all.findIndex(item => item.dataset.barItem === open);
      if (at < 0 || all.length < 2) return;
      event.preventDefault();
      show(all[(at + way + all.length) % all.length]!.dataset.barItem!, 'move');
    };
    const outside = (event: Event) => {
      if (inModal(event.target) || itemOf(event.target)?.dataset.barItem === now.current) return;
      // A press on another item is that item's own click.
      if (event.type === 'pointerdown' && triggerOf(itemOf(event.target))?.contains(event.target as Node)) return;
      show(null);
    };
    window.addEventListener('keydown', onKey, true);
    document.addEventListener('pointerdown', outside);
    document.addEventListener('focusin', outside);
    return () => {
      window.removeEventListener('keydown', onKey, true);
      document.removeEventListener('pointerdown', outside);
      document.removeEventListener('focusin', outside);
    };
  }, [open, show]);
  return useMemo(() => ({ open, how, show, host, setHost, front }), [open, how, show, host]);
}

/** Holds which panel is open for the whole bar, and for a page that wants to open one of them. */
export function BarProvider({ children }: { children: ReactNode }) {
  return <BarContext.Provider value={useBarState()}>{children}</BarContext.Provider>;
}

export function useBar(): Bar {
  const own = useBarState();
  return useContext(BarContext) ?? own;
}

const FOCUSABLE = 'button:not([disabled]), a[href], input:not([disabled]), select:not([disabled])';
const focusables = (panel: HTMLElement | null) => [...(panel?.querySelectorAll<HTMLElement>(FOCUSABLE) ?? [])];

/** Everything a button in the bar and its panel need. `BarItem` draws the usual one; the Space's name draws its own. */
export function useBarItem(id: string, given?: RefObject<HTMLButtonElement | null>) {
  const bar = useBar();
  const own = useRef<HTMLButtonElement>(null);
  const trigger = given ?? own;
  const panel = useRef<HTMLDivElement>(null);
  const panelId = useId();
  const moved = useRef(0);
  const open = bar.open === id;
  const { show, how, host, front } = bar;
  const before = useRef(host);

  useLayoutEffect(() => {
    const back = !!before.current && !host; // out of its own window for a question on the page, which has the focus now
    before.current = host;
    if (!open || back) return;
    // Moving along the bar keeps the focus on the bar, as on any computer; a press goes into the panel.
    if (how === 'move') { trigger.current?.focus(); return; }
    // In its own window the panel itself has the focus: a link would bring the browser's label with its address, over the last row.
    if (host) { (panel.current?.querySelector<HTMLElement>('[data-first]') ?? panel.current)?.focus({ preventScroll: true }); return; }
    const all = focusables(panel.current);
    (panel.current?.querySelector<HTMLElement>('[data-first]') ?? all.find(item => item.getAttribute('aria-pressed') === 'true' && item.closest('[data-start-on-chosen]')) ?? all[0] ?? panel.current)?.focus({ preventScroll: true });
  }, [open, how, trigger, host]);

  const close = useCallback(() => { show(null); trigger.current?.focus(); }, [show, trigger]);
  /** Closes, gives the focus back, then acts: a dialog opened here returns there too. What it opens stands in OneMind, so
   *  OneMind comes to the front; `stays`: there is nothing to see there, and the program in front stays. */
  const run = useCallback((action: () => void, stays = false) => { if (host && !stays) front.current(); close(); action(); }, [host, front, close]);

  return {
    open, close, run, show,
    root: { 'data-bar-item': id },
    trigger: {
      ref: trigger, 'data-bar-trigger': '', 'aria-expanded': open, 'aria-controls': panelId,
      onClick: () => {
        if (open && Date.now() - moved.current < SAME_MOVE_MS) { moved.current = 0; return; }
        show(open ? null : id);
      },
      onPointerEnter: (event: ReactPointer) => {
        if (!bar.open || open || event.pointerType === 'touch' || modalOpen()) return;
        moved.current = Date.now();
        show(id, 'move');
      },
      onKeyDown: (event: ReactKey) => {
        if (event.key !== 'ArrowDown') return;
        event.preventDefault();
        if (!open || how === 'move') show(id);
      },
    },
    panel: {
      id: panelId, ref: panel, tabIndex: -1, hidden: !open,
      onClick: (event: ReactMouse) => {
        // A link in a panel leads somewhere: the panel has done its work.
        if (panel.current?.contains(event.target as Node) && (event.target as Element).closest('a[href]')) close();
      },
      onKeyDown: (event: ReactKey) => {
        // A dialog opened from a panel is its child in React, not on the page: its keys are its own.
        if (!panel.current?.contains(event.target as Node)) return;
        if ((event.target as Element).matches('input, textarea, select')) return;
        const all = focusables(panel.current);
        const at = all.indexOf(panel.current!.ownerDocument.activeElement as HTMLElement);
        const to = { ArrowDown: at + 1, ArrowUp: at < 0 ? all.length - 1 : at - 1, Home: 0, End: all.length - 1 }[event.key];
        if (to === undefined || !all.length) return;
        event.preventDefault();
        all[(to + all.length) % all.length]!.focus();
      },
    },
  };
}

/** Where an item's panel stands: under its button, or in the window of its own that the strip asked for. */
export function PanelPlace({ open, children }: { open: boolean; children: ReactNode }) {
  const { host } = useBar();
  return open && host ? createPortal(children, host) : children;
}

export type BarTone = 'ok' | 'warn' | 'bad' | 'unknown';

export function BarItem({ id, label, title, icon, content, side = 'right', width = 'menu', tone, phone, className = '', children }: {
  id: string;
  /** The name for a screen reader, with what it shows now. */
  label: string;
  /** The short name: on hover, and on the panel. */
  title: string;
  icon?: IconName;
  content?: ReactNode;
  side?: 'left' | 'right';
  width?: 'menu' | 'panel';
  tone?: BarTone;
  /** 'hide': on a phone the button is left out; the panel still opens from the control centre. */
  phone?: 'hide';
  className?: string;
  children: (tools: { close: () => void; run: (action: () => void, stays?: boolean) => void }) => ReactNode;
}) {
  const item = useBarItem(id);
  return <div className="bar-item" data-side={side} data-phone={phone} {...item.root}>
    <button type="button" className={`dsk-preview-control bar-button ${className}`} aria-label={label} title={title} data-tone={tone} {...item.trigger}>
      {icon && <Icon name={icon} size={17} />}{content}
    </button>
    <PanelPlace open={item.open}><div className="bar-panel" data-width={width} role="group" aria-label={title} {...item.panel}>
      {item.open && children(item)}
    </div></PanelPlace>
  </div>;
}
