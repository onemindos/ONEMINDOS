// SPDX-License-Identifier: Apache-2.0
import {
  useEffect, useId, useLayoutEffect, useRef, useState,
  type HTMLAttributes, type KeyboardEvent, type MouseEvent, type ReactNode,
} from 'react';
import { createPortal } from 'react-dom';
import './contextMenu.css';

export interface ContextAction {
  label: string;
  run: () => void;
  unavailable?: string;
  description?: string;
}

type Trigger = Pick<HTMLAttributes<HTMLElement>, 'onContextMenu' | 'onKeyDown' | 'onPointerDown' |
  'onPointerMove' | 'onPointerUp' | 'onPointerCancel' | 'onClickCapture'> & { 'data-context-surface': '' };
type Hint = Pick<HTMLAttributes<HTMLElement>, 'aria-haspopup' | 'aria-expanded' | 'aria-controls'> &
  { 'data-context-trigger': '' };
type Opening = { x: number; y: number; opener: HTMLElement };

function fromSurface(e: { currentTarget: HTMLElement; target: EventTarget | null }): boolean {
  return e.target instanceof Node && e.currentTarget.contains(e.target);
}

export function nativeContextMenu(target: EventTarget | null, x: number, y: number): boolean {
  if (!(target instanceof Element)) return false;
  if (target.closest('input, textarea, select, [contenteditable]:not([contenteditable="false"])')) return true;
  const href = target.closest('a[href]')?.getAttribute('href');
  if (href) {
    const base = document.querySelector<HTMLBaseElement>('base[href]')?.href ?? window.location.href;
    if (URL.canParse(href, base) && new URL(href, base).origin !== window.location.origin) return true;
  }
  const selection = window.getSelection();
  if (!selection || selection.isCollapsed || !selection.rangeCount) return false;
  const range = selection.getRangeAt(0);
  if (!range.intersectsNode(target)) return false;
  return typeof range.getClientRects !== 'function' || [...range.getClientRects()]
    .some(rect => x >= rect.left && x <= rect.right && y >= rect.top && y <= rect.bottom);
}

const HOLD_MS = 500;
const DRIFT = 10;
const EDGE = 8;

/** Attach the trigger to the surface and the ARIA hints to its usual keyboard target. */
export function ContextMenu({ label, actions, kiosk = false, children }: {
  label: string;
  actions: ContextAction[];
  kiosk?: boolean;
  children: (trigger: Trigger, hint: Hint) => ReactNode;
}) {
  const id = useId();
  const [menu, setMenu] = useState<Opening>();
  const panel = useRef<HTMLDivElement>(null);
  const backdrop = useRef<HTMLDivElement>(null);
  const backdropButton = useRef<number | null>(null);
  const press = useRef<{ id: number; x: number; y: number; timer: number } | undefined>(undefined);
  const held = useRef<HTMLElement | undefined>(undefined);
  const moved = useRef(false);
  const search = useRef({ text: '', time: 0 });
  const cancel = () => {
    window.clearTimeout(press.current?.timer);
    press.current = undefined;
  };
  const hold = (surface: HTMLElement) => {
    held.current = surface;
    surface.dataset.contextHeld = '';
  };
  const release = () => {
    held.current?.removeAttribute('data-context-held');
    held.current = undefined;
  };
  useEffect(() => () => window.clearTimeout(press.current?.timer), []);

  const items = () => Array.from(panel.current?.querySelectorAll<HTMLButtonElement>('[role="menuitem"]') ?? []);
  const close = () => {
    release();
    menu?.opener.focus({ preventScroll: true });
    setMenu(undefined);
  };
  useLayoutEffect(() => {
    if (!menu || !panel.current) return;
    const el = panel.current;
    const layer = backdrop.current;
    backdropButton.current = null;
    layer?.showPopover?.();
    const position = () => {
      el.style.setProperty('--context-left', `${Math.max(EDGE, Math.min(menu.x, document.documentElement.clientWidth - el.offsetWidth - EDGE))}px`);
      el.style.setProperty('--context-top', `${Math.max(EDGE, Math.min(menu.y, window.innerHeight - el.offsetHeight - EDGE))}px`);
    };
    position();
    search.current = { text: '', time: 0 };
    el.querySelector<HTMLButtonElement>('button')?.focus({ preventScroll: true });
    const observer = typeof ResizeObserver === 'undefined' ? undefined : new ResizeObserver(position);
    observer?.observe(el);
    window.addEventListener('resize', position);
    return () => {
      window.removeEventListener('resize', position);
      observer?.disconnect();
      layer?.hidePopover?.();
    };
  }, [menu]);

  const at = (event: { currentTarget: HTMLElement; target: EventTarget | null }, x?: number, y?: number): Opening => {
    const { currentTarget, target } = event;
    const focusable = target instanceof Element && target.closest<HTMLElement>('a,button,[tabindex]');
    const anchor = focusable && currentTarget.contains(focusable) && !focusable.matches(':disabled') ? focusable
      : currentTarget.querySelector<HTMLElement>('[data-context-trigger]:not(:disabled)') ??
        currentTarget.querySelector<HTMLElement>('button:not(:disabled)') ?? currentTarget;
    const rect = anchor.getBoundingClientRect();
    return { opener: anchor, x: x ?? rect.left, y: y ?? rect.bottom };
  };

  const handleContext = (e: MouseEvent<HTMLElement>) => {
    if (!fromSurface(e)) return;
    if (e.defaultPrevented || (!kiosk && e.shiftKey) || nativeContextMenu(e.target, e.clientX, e.clientY)) return;
    e.preventDefault();
    e.stopPropagation();
    if (menu || held.current || moved.current) return;
    if (press.current) hold(e.currentTarget);
    cancel();
    setMenu(e.clientX || e.clientY ? at(e, e.clientX, e.clientY) : at(e));
  };

  const trigger: Trigger = {
    'data-context-surface': '',
    onContextMenu: handleContext,
    onKeyDown: e => {
      if (!fromSurface(e)) return;
      if (e.defaultPrevented || e.repeat || (e.key !== 'ContextMenu' && !(e.shiftKey && e.key === 'F10'))) return;
      if (nativeContextMenu(e.target, 0, 0)) return;
      e.preventDefault();
      e.stopPropagation();
      setMenu(at(e));
    },
    onPointerDown: e => {
      if (!fromSurface(e)) return;
      release();
      moved.current = false;
      if (e.pointerType !== 'touch' || !e.isPrimary || nativeContextMenu(e.target, e.clientX, e.clientY)) return;
      e.stopPropagation();
      cancel();
      const surface = e.currentTarget;
      const opening = at(e, e.clientX, e.clientY);
      press.current = { id: e.pointerId, x: e.clientX, y: e.clientY, timer: window.setTimeout(() => {
        press.current = undefined;
        hold(surface);
        setMenu(opening);
      }, HOLD_MS) };
    },
    onPointerMove: e => {
      if (!fromSurface(e)) return;
      const p = press.current;
      if (p && p.id === e.pointerId && Math.hypot(e.clientX - p.x, e.clientY - p.y) > DRIFT) {
        moved.current = true;
        cancel();
      }
    },
    onPointerUp: e => { if (fromSurface(e)) cancel(); },
    onPointerCancel: e => {
      if (!fromSurface(e)) return;
      if (press.current) moved.current = true;
      cancel();
    },
    onClickCapture: e => {
      if (!fromSurface(e)) return;
      if (!held.current || e.detail === 0) return;
      release();
      e.preventDefault();
      e.stopPropagation();
    },
  };

  const onKey = (e: KeyboardEvent<HTMLDivElement>) => {
    const entries = items();
    const active = entries.indexOf(document.activeElement as HTMLButtonElement);
    let next: number;
    switch (e.key) {
      case 'Escape':
      case 'Tab':
        e.preventDefault();
        e.stopPropagation();
        close();
        return;
      case 'ArrowDown': next = (active + 1) % entries.length; break;
      case 'ArrowUp': next = (active - 1 + entries.length) % entries.length; break;
      case 'Home': next = 0; break;
      case 'End': next = entries.length - 1; break;
      default: {
        if (e.key.length !== 1 || e.key === ' ' || e.ctrlKey || e.altKey || e.metaKey) return;
        const key = e.key.toLocaleLowerCase();
        const { text, time } = search.current;
        const now = Date.now();
        const prefix = now - time > 500 || text === key ? key : text + key;
        search.current = { text: prefix, time: now };
        const ordered = [...entries.slice(active + 1), ...entries.slice(0, active + 1)];
        const match = ordered.find(el => el.dataset.label?.toLocaleLowerCase().startsWith(prefix));
        next = match ? entries.indexOf(match) : active;
      }
    }
    e.preventDefault();
    e.stopPropagation();
    entries[next]?.focus();
  };

  return <>
    {children(trigger, {
      'data-context-trigger': '', 'aria-haspopup': 'menu', 'aria-expanded': !!menu, 'aria-controls': menu ? id : undefined,
    })}
    {menu && createPortal(
      <div ref={backdrop} className="om-context-backdrop" popover={typeof HTMLElement.prototype.showPopover === 'function' ? 'manual' : undefined}
        onPointerDown={e => {
          backdropButton.current = e.target === e.currentTarget ? e.button : null;
          e.stopPropagation();
        }}
        onPointerCancel={() => { backdropButton.current = null; }}
        onContextMenu={e => {
          if (kiosk || !e.shiftKey) e.preventDefault();
          e.stopPropagation();
          const beganOutside = backdropButton.current !== null;
          backdropButton.current = null;
          if (beganOutside && e.target === e.currentTarget) close();
        }}
        onMouseDown={e => { if (e.target === e.currentTarget) e.preventDefault(); }}
        onClick={e => {
          e.stopPropagation();
          const beganOutside = backdropButton.current === 0;
          backdropButton.current = null;
          if (e.target === e.currentTarget) {
            release();
            if (beganOutside) close();
          }
        }}>
        <div id={id} ref={panel} className="om-context-menu" role="menu" aria-label={label} onKeyDown={onKey}>
          {actions.map(({ label, unavailable, description, run }, i) => {
            const reason = unavailable ?? description;
            return <button key={label} type="button" role="menuitem" tabIndex={-1} data-label={label}
              aria-disabled={unavailable ? true : undefined} aria-label={label}
              aria-describedby={reason ? `${id}-${i}` : undefined}
              onClick={() => { if (!unavailable) { close(); run(); } }}>
              {label}{reason && <small id={`${id}-${i}`}>{reason}</small>}
            </button>;
          })}
        </div>
      </div>,
      menu.opener.closest('[aria-modal="true"]') ?? document.body,
    )}
  </>;
}
