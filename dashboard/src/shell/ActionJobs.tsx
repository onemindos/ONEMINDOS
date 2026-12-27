// SPDX-License-Identifier: Apache-2.0
import { useEffect, useId, useState, type CSSProperties } from 'react';
import { Card, Icon, StatusGlyph } from '@onemind/ui';
import { subjectOf, useHub } from '../data/hub';
import { href } from './routes';
import { isActive } from '../data/adapters';
import type { Action } from '../api/types';
import { formatAgo, secondsSince } from '../lib/time';

/** Room the shell reserves under scrolling content for the pill when it stacks above the dock: pill (44px) + gap above the dock + gap above the pill. */
export const JOBS_STACK = '60px';

/** Root style for the desktop shell: the reserve exists only while a job is shown, so no gap is kept otherwise. */
export function jobsStackStyle(shown: boolean): CSSProperties | undefined {
  return shown ? ({ '--dsk-jobs-stack': JOBS_STACK } as CSSProperties) : undefined;
}

/** Short pill text, never cut with an ellipsis: the count plus one state word. */
export function pillLabel(activeCount: number, lead: Pick<Action, 'state'>): string {
  if (!activeCount) return 'Jobs done';
  const noun = activeCount === 1 ? 'job' : 'jobs';
  return `${activeCount} ${noun} ${lead.state === 'awaiting_approval' ? 'waiting' : 'running'}`;
}

/** One plain line per ledger state (§3). The words are ours; the state itself stays under Technical details. */
const HISTORY: Record<string, string> = {
  requested: 'Request sent.',
  awaiting_approval: 'Waiting for the owner to approve.',
  accepted: 'Approved. Starting soon.',
  dispatched: 'Working on it.',
  succeeded: 'Done.',
  failed: 'It did not work. Technical details below say why.',
  outcome_unknown: 'We are not sure it finished. Check the app before trying again.',
  expired: 'The request ran out of time before it was approved.',
  cancelled: 'Cancelled.',
};

/** Who it was, in the hub's words: the role when it names one, else the kind of principal (a request carries no role). */
const who = (p: { role?: string; kind: string }) => p.role ?? `${/^[aeiou]/.test(p.kind) ? 'an' : 'a'} ${p.kind}`;

/** A real history line from the request itself: who asked, who approved, how long ago. Only fields the hub sent. */
export function historyLine(a: Action, now: number): string {
  const base = HISTORY[a.state] ?? `Status: ${a.state.replace(/_/g, ' ')}.`;
  if (a.state !== 'succeeded') return base;
  const verb = a.type === 'app.remove' ? 'Removed' : a.type === 'app.install' ? 'Installed' : 'Done';
  const parts: string[] = [];
  if (a.requested_by) parts.push(`${verb} by ${who(a.requested_by)}`);
  if (a.decided_by) parts.push(`approved by ${who(a.decided_by)}`);
  const when = a.updated_at ?? a.decided_at;
  if (when && secondsSince(when, now) !== null) parts.push(formatAgo(secondsSince(when, now)));
  return parts.length ? parts.join(' \u00b7 ') : base;
}

export function ActionStatus({ action: a, label = 'Request progress', now = Date.now() }: { action: Action; label?: string; now?: number }) {
  const state = a.state.replace(/_/g, ' ');
  const hasTech = !!a.progress || !!a.result?.message;
  return <Card as="section" title={label} variant="sunken" className="dash-status">
    <p role="status">{historyLine(a, now)}</p>
    {a.progress && Number.isFinite(a.progress.pct) && <progress aria-label={`${a.type} progress`} max={100} value={a.progress.pct}>{a.progress.pct}%</progress>}
    <details className="dash-tech">
      <summary>Technical details</summary>
      <p>State: {state}</p>
      {a.progress && <p>Executor step: {a.progress.step}</p>}
      {a.result?.message && <p>Hub result: {a.result.message}</p>}
      {!hasTech && <p className="om-hint">The hub has sent nothing more for this request.</p>}
    </details>
  </Card>;
}

/** Show ledger states and executor percentages, never guessed install/health stages. */
export function ActionJobs({ onShown }: { onShown?: (shown: boolean) => void } = {}) {
  const hub = useHub();
  const [open, setOpen] = useState(false);
  const panel = useId();
  const [dismissed, setDismissed] = useState<ReadonlySet<string>>(new Set());
  const jobs = hub.actionList.filter((a) => a.type.startsWith('app.') && !dismissed.has(a.id) && (isActive(a) || Date.parse(a.updated_at ?? '') > hub.now - 60_000));
  const shown = jobs.length > 0;
  useEffect(() => {
    onShown?.(shown);
    return () => onShown?.(false);
  }, [shown, onShown]);
  if (!shown) return null;
  const active = jobs.filter(isActive);
  const lead = active.find((a) => a.state !== 'awaiting_approval') ?? active[0] ?? jobs[0]!;
  const state = lead.state.replace(/_/g, ' ');
  return <aside aria-label="Jobs in progress" className={`om-store-tray${open ? ' om-store-tray-open' : ''}`}>
    {open && <div id={panel} className="om-store-tray-panel"><ul>{jobs.map((a) => <li key={a.id}>
      <div className="om-store-tray-text"><a href={href.approval(a.id)}>{a.type}: {subjectOf(hub, a)}</a><ActionStatus action={a} now={hub.now} /></div>
      {!isActive(a) && <button type="button" className="om-icon-btn" aria-label={`Dismiss ${subjectOf(hub, a)}`} onClick={() => setDismissed(new Set(dismissed).add(a.id))}><Icon name="x" size={16} /></button>}
    </li>)}</ul></div>}
    <button type="button" className="om-store-tray-pill" aria-label={`${pillLabel(active.length, lead)}: ${subjectOf(hub, lead)}, ${state}${lead.progress && Number.isFinite(lead.progress.pct) ? ` ${lead.progress.pct}%` : ''}`} aria-expanded={open} aria-controls={panel} onClick={() => setOpen(!open)}>
      {/* Its own glyph: an open progress arc (spinning while it runs), a check when done. Never the hollow "offline" ring. */}
      <StatusGlyph kind={isActive(lead) ? 'progress' : 'ok'} size={16} spin={isActive(lead) && lead.state !== 'awaiting_approval'} className="om-store-tray-glyph" />
      <span aria-live="polite">{pillLabel(active.length, lead)}</span>
      <Icon name="chevron" size={16} className={open ? 'om-store-rot' : undefined} />
    </button>
  </aside>;
}
