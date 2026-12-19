// SPDX-License-Identifier: Apache-2.0
// Report a problem: the last things the owner did in the dashboard, kept in memory only (never stored by the
// browser) so a report can say how the problem was reached. What is recorded, and what never is:
// - navigate: the route (path and query, redacted);
// - click: what was clicked, by its accessible label (a button's or link's name), cut to 80 characters;
// - submit: that a form was sent, by the form's label; never a field's value;
// - key: Enter or Escape only; never any other key, so nothing typed can be rebuilt;
// - error: an uncaught error or rejected promise's message (redacted).
// A click on a form field records only the kind of field. Anything inside [data-report-private] or the report
// dialog itself is not recorded.
import { redactText } from './redact';

export type ActionKind = 'navigate' | 'click' | 'submit' | 'key' | 'error';
export interface RecordedAction { at: string; kind: ActionKind; target: string }

export const RING_SIZE = 50;
const MAX_TARGET = 80;
const FIELD = 'input, textarea, select, [contenteditable=""], [contenteditable="true"]';
const SKIP = '[data-report-private], [data-report-ui]';
const CLICKABLE = 'button, a, [role="button"], [role="link"], [role="menuitem"], [role="tab"], [role="option"], [role="switch"], [role="checkbox"], summary, label';

export class ActionRing {
  private items: RecordedAction[] = [];
  constructor(private readonly size = RING_SIZE, private readonly now: () => Date = () => new Date()) {}

  record(kind: ActionKind, target: string): void {
    const clean = redactText(target.replace(/\s+/g, ' ').trim()).slice(0, MAX_TARGET);
    if (!clean) return;
    this.items.push({ at: this.now().toISOString(), kind, target: clean });
    if (this.items.length > this.size) this.items.splice(0, this.items.length - this.size);
  }

  list(): RecordedAction[] { return this.items.map((a) => ({ ...a })); }
  clear(): void { this.items = []; }
}

/** The accessible name of a control, from aria-label, aria-labelledby, title or its visible text. Never a value. */
export function labelOf(el: Element): string {
  const aria = el.getAttribute('aria-label');
  if (aria) return aria;
  const by = el.getAttribute('aria-labelledby');
  if (by) {
    const text = by.split(/\s+/).map((id) => el.ownerDocument.getElementById(id)?.textContent ?? '').join(' ').trim();
    if (text) return text;
  }
  const title = el.getAttribute('title');
  if (title) return title;
  return (el.textContent ?? '').trim();
}

/** What a click on `target` records, or null when it records nothing. */
export function describeClick(target: Element | null): string | null {
  if (!target || target.closest(SKIP)) return null;
  const field = target.closest(FIELD);
  if (field) {
    const kind = field.tagName === 'INPUT' ? `${(field as HTMLInputElement).type || 'text'} field` : field.tagName === 'SELECT' ? 'list' : 'text box';
    return kind;
  }
  const el = target.closest(CLICKABLE);
  if (!el) return null;
  const role = el.getAttribute('role') ?? (el.tagName === 'A' ? 'link' : el.tagName === 'BUTTON' ? 'button' : el.tagName.toLowerCase());
  const name = labelOf(el);
  return name ? `${role}: ${name}` : role;
}

/** Listen on `doc` and `win` for the actions above; returns the function that stops listening. */
export function watchActions(ring: ActionRing, doc: Document = document, win: Window = window): () => void {
  const onClick = (e: Event) => {
    const d = describeClick(e.target instanceof Element ? e.target : null);
    if (d) ring.record('click', d);
  };
  const onSubmit = (e: Event) => {
    const form = e.target instanceof Element ? e.target : null;
    if (!form || form.closest(SKIP)) return;
    ring.record('submit', `form: ${labelOf(form).slice(0, 40) || 'unnamed'}`);
  };
  const onKey = (e: KeyboardEvent) => {
    if (e.key !== 'Enter' && e.key !== 'Escape') return;
    if (e.target instanceof Element && e.target.closest(SKIP)) return;
    ring.record('key', e.key);
  };
  const onError = (e: ErrorEvent) => ring.record('error', e.message || 'error');
  const onRejection = (e: PromiseRejectionEvent) => {
    const r = e.reason as { message?: unknown } | undefined;
    ring.record('error', typeof r?.message === 'string' ? r.message : String(e.reason ?? 'rejected'));
  };
  doc.addEventListener('click', onClick, true);
  doc.addEventListener('submit', onSubmit, true);
  doc.addEventListener('keydown', onKey, true);
  win.addEventListener('error', onError);
  win.addEventListener('unhandledrejection', onRejection);
  return () => {
    doc.removeEventListener('click', onClick, true);
    doc.removeEventListener('submit', onSubmit, true);
    doc.removeEventListener('keydown', onKey, true);
    win.removeEventListener('error', onError);
    win.removeEventListener('unhandledrejection', onRejection);
  };
}

/** The one ring for this tab. */
export const actions = new ActionRing();
