// SPDX-License-Identifier: Apache-2.0
// The Space's name in the menu bar, and the menu it opens. SpacesWorkspace owns what the menu does and draws this
// into the bar (a portal), because the Space's page is inert while an app window is in front and the bar never is.
import { useEffect, useId, useRef, useState, type KeyboardEvent, type ReactNode, type RefObject } from 'react';
import { Icon } from '@onemind/ui';

/** Closes the menu, gives the focus back to the Space's name, then acts: a dialog opened here returns there too. */
export type RunFromMenu = (action: () => void) => void;

export interface SpaceSaving {
  /** Why the last change was not saved. */
  error?: string;
  /** A change waits for the hub, or is on its way. */
  pending: boolean;
  /** The hub has been asked and has not answered yet. */
  saving: boolean;
}

const SLOW_MS = 1000;
function useSlow(active: boolean) {
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    if (!active) return;
    const timer = window.setTimeout(() => setSlow(true), SLOW_MS);
    return () => {
      window.clearTimeout(timer);
      setSlow(false);
    };
  }, [active]);
  return active && slow;
}

const items = (panel: HTMLElement | null) => Array.from(panel?.querySelectorAll<HTMLElement>('button:not([disabled]), a[href]') ?? []);

export function SpaceMenu({ name, state, retry, reload, trigger, takeFocus, children }: {
  name: string;
  state: SpaceSaving;
  retry: () => void;
  reload: () => void;
  trigger: RefObject<HTMLButtonElement | null>;
  /** Set when the name left the bar with the focus on it (a reload from the hub): it takes the focus back. */
  takeFocus: RefObject<boolean>;
  children: (open: boolean, run: RunFromMenu) => ReactNode;
}) {
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const panel = useRef<HTMLDivElement>(null);
  const panelId = useId();
  const slow = useSlow(state.saving && !state.error);

  useEffect(() => {
    if (!takeFocus.current) return;
    takeFocus.current = false;
    trigger.current?.focus();
  }, [takeFocus, trigger]);

  useEffect(() => {
    if (!open) return;
    // What went wrong comes first; otherwise the menu opens on the Space the person is in.
    const all = items(panel.current);
    (panel.current?.querySelector<HTMLElement>('[data-first]') ?? all.find(item => item.getAttribute('aria-pressed') === 'true') ?? all[0])?.focus();
    const onKey = (event: globalThis.KeyboardEvent) => {
      if (event.key !== 'Escape') return;
      event.preventDefault();
      setOpen(false);
      trigger.current?.focus();
    };
    const onPointer = (event: PointerEvent) => {
      if (!root.current?.contains(event.target as Node)) setOpen(false);
    };
    window.addEventListener('keydown', onKey, true);
    document.addEventListener('pointerdown', onPointer);
    return () => {
      window.removeEventListener('keydown', onKey, true);
      document.removeEventListener('pointerdown', onPointer);
    };
  }, [open, trigger]);

  const run: RunFromMenu = action => {
    setOpen(false);
    trigger.current?.focus();
    action();
  };

  function onKeyDown(event: KeyboardEvent) {
    // A dialog opened from the menu is its child in React, not on the page: its keys are its own.
    if (!panel.current?.contains(event.target as Node)) return;
    const all = items(panel.current);
    const at = all.indexOf(document.activeElement as HTMLElement);
    const to = { ArrowDown: at + 1, ArrowUp: at < 0 ? all.length - 1 : at - 1, Home: 0, End: all.length - 1 }[event.key];
    if (to === undefined || !all.length) return;
    event.preventDefault();
    all[(to + all.length) % all.length]!.focus();
  }

  const said = state.error ? 'Changes not saved' : state.pending ? 'Saving…' : 'Saved on hub';
  return <div className="dsk-space" ref={root} onKeyDown={onKeyDown} onBlur={event => {
    if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setOpen(false);
  }}>
    <button type="button" className="dsk-preview-control dsk-space-name" ref={trigger} title={name}
      aria-expanded={open} aria-controls={panelId} aria-label={`Space menu, current Space: ${name}${state.error ? ', changes not saved' : ''}`}
      data-unsaved={state.error ? '' : undefined}
      onClick={() => setOpen(!open)} onKeyDown={event => {
        if (event.key !== 'ArrowDown' || open) return;
        event.preventDefault();
        setOpen(true);
      }}>
      {state.error && <Icon className="dsk-space-mark" name="alert" size={14} />}
      <span className="dsk-space-text">{name}</span><Icon className="dsk-preview-chevron" name="chevron" size={13} />
    </button>
    {/* Always said to a screen reader; seen only while the hub is slow to answer. */}
    <span role="status" className={slow ? 'dsk-space-saving' : 'om-visually-hidden'}>{said}</span>
    {/* The panel can take the focus itself, so a click on a line of text, or on a button in Safari, does not close it. */}
    <div id={panelId} ref={panel} className="dsk-menu dsk-space-menu" role="group" aria-label="Space menu" tabIndex={-1} hidden={!open}>
      {open && state.error && <div className="dsk-space-section dsk-space-failed">
        <p>Your last change was not saved. {state.error}</p>
        <button type="button" className="dsk-menu-item" data-first="" onClick={() => run(retry)}>Try again</button>
        <button type="button" className="dsk-menu-item" onClick={() => run(reload)}>Reload from hub</button>
      </div>}
      {children(open, run)}
    </div>
  </div>;
}

export function MenuSection({ title, children }: { title: string; children: ReactNode }) {
  const id = useId();
  return <div className="dsk-space-section" role="group" aria-labelledby={id}>
    <p className="dsk-space-title" id={id}>{title}</p>
    {children}
  </div>;
}

/** One thing to choose. `hint` is what it is set to now, or its shortcut. `chosen` marks one of a set. */
export function MenuItem({ children, hint, shortcut, chosen, disabled, onClick }: {
  children: ReactNode;
  hint?: string;
  shortcut?: string;
  chosen?: boolean;
  disabled?: boolean;
  onClick: () => void;
}) {
  return <button type="button" className="dsk-menu-item" aria-pressed={chosen} disabled={disabled} onClick={onClick}>
    {chosen !== undefined && <span className="dsk-space-check">{chosen && <Icon name="check" size={14} />}</span>}
    <span className="dsk-space-label">{children}</span>
    {hint && <> <span className="dsk-space-hint">{hint}</span></>}
    {shortcut && <> <kbd className="dsk-space-hint">{shortcut}</kbd></>}
  </button>;
}
