// SPDX-License-Identifier: Apache-2.0
// Modal dialog: focus moves in on open, Tab stays inside, Escape closes, focus returns to
// the element that opened it. `role="alertdialog"` for confirmations of risky actions.
import { useEffect, useId, useRef, type ReactNode, type RefObject } from 'react';
import { createPortal } from 'react-dom';
import { cx } from '../lib/cx';
import { animate } from '../motion';
import { Icon } from './Icon';

export interface DialogProps {
  open: boolean;
  onClose: () => void;
  title: string;
  description?: ReactNode;
  children?: ReactNode;
  /** Buttons in the footer; put the safe choice first in the DOM. */
  actions?: ReactNode;
  /** alertdialog: a decision with consequences (approve, remove, restore). */
  role?: 'dialog' | 'alertdialog';
  size?: 'sm' | 'md' | 'lg';
  /** Focus this control first when the dialog opens. */
  initialFocus?: RefObject<HTMLElement | null>;
  /** Focus this control on close if the opener was removed. */
  fallbackFocus?: RefObject<HTMLElement | null>;
}

const FOCUSABLE = 'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';
const openDialogs: HTMLDivElement[] = [];
let pageOverflow = '';

export function Dialog({ open, onClose, title, description, children, actions, role = 'dialog', size = 'md', initialFocus, fallbackFocus }: DialogProps) {
  const titleId = useId();
  const descId = useId();
  const panel = useRef<HTMLDivElement>(null);
  const onCloseRef = useRef(onClose);
  onCloseRef.current = onClose;

  useEffect(() => {
    if (!open) return;
    const opener = document.activeElement as HTMLElement | null;
    const fallback = fallbackFocus?.current;
    const el = panel.current;
    if (!el) return;
    if (!openDialogs.length) pageOverflow = document.body.style.overflow;
    // A nested confirmation owns focus and Escape until it closes.
    openDialogs.at(-1)?.setAttribute('inert', '');
    openDialogs.push(el);
    document.body.style.overflow = 'hidden';
    const first = el.querySelector<HTMLElement>(FOCUSABLE);
    (initialFocus?.current ?? first ?? el).focus();
    // The panel eases in; under reduced motion the shared helper turns this into a short fade only.
    animate(el, [{ opacity: 0, transform: 'translateY(8px)' }, { opacity: 1, transform: 'none' }], { duration: 180, easing: 'ease-out' });
    const onKey = (e: KeyboardEvent) => {
      if (e.defaultPrevented || openDialogs.at(-1) !== el) return;
      if (e.key === 'Escape') {
        e.preventDefault();
        onCloseRef.current();
        return;
      }
      if (e.key !== 'Tab') return;
      const items = Array.from(el.querySelectorAll<HTMLElement>(FOCUSABLE));
      if (items.length === 0) {
        e.preventDefault();
        return;
      }
      const firstItem = items[0]!;
      const lastItem = items[items.length - 1]!;
      if (e.shiftKey && document.activeElement === firstItem) {
        e.preventDefault();
        lastItem.focus();
      } else if (!e.shiftKey && document.activeElement === lastItem) {
        e.preventDefault();
        firstItem.focus();
      }
    };
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('keydown', onKey);
      const wasTop = openDialogs.at(-1) === el;
      openDialogs.splice(openDialogs.indexOf(el), 1);
      el.removeAttribute('inert');
      if (!wasTop) return;
      const top = openDialogs.at(-1);
      if (top) top.removeAttribute('inert');
      else document.body.style.overflow = pageOverflow;
      (opener?.isConnected ? opener : fallback)?.focus();
      if (top && !top.contains(document.activeElement)) top.focus();
    };
  }, [open, initialFocus, fallbackFocus]);

  if (!open) return null;
  return createPortal(
    <div className="om-dialog-backdrop" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div
        ref={panel}
        className={cx('om-dialog', `om-dialog-${size}`)}
        role={role}
        aria-modal="true"
        aria-labelledby={titleId}
        aria-describedby={description ? descId : undefined}
        tabIndex={-1}
      >
        <header className="om-dialog-head">
          <h2 id={titleId} className="om-dialog-title">
            {title}
          </h2>
          <button type="button" className="om-icon-btn" onClick={onClose} aria-label="Close">
            <Icon name="x" />
          </button>
        </header>
        {description && (
          <div id={descId} className="om-dialog-desc">
            {description}
          </div>
        )}
        {children && <div className="om-dialog-body">{children}</div>}
        {actions && <footer className="om-dialog-actions">{actions}</footer>}
      </div>
    </div>,
    document.body,
  );
}
