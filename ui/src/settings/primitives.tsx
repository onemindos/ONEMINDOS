// SPDX-License-Identifier: Apache-2.0
// Building blocks shared by the Settings sections, Activity and Approvals.
import './settings.css';
import { Children, useId, type ReactNode } from 'react';
import { cx } from '../lib/cx';
import { formatAgo, secondsSince } from '../lib/time';
import type { Tone } from '../tokens/tokens';
import { Button } from '../components/Button';
import { ChevronLeft, Copy, Hash, Pause, Shield, UsersRound } from 'lucide-react';
import { LucideGlyph, type IconName } from '../components/Icon';
import { ShellIcon, type ShellIconName } from '../shell/icons';
import { StatusPill } from '../components/StatusPill';
import { errorText } from './logic';
import type { Loadable } from './types';

/* ---------- icons ---------- */
const EXTRA = { users: UsersRound, shield: Shield, copy: Copy, back: ChevronLeft, pause: Pause, hash: Hash } as const;
export type SetIconName = keyof typeof EXTRA | IconName | 'key' | 'globe' | 'disk' | 'flow' | 'radio' | 'eye' | 'download';

export function SetIcon({ name, size = 20, label }: { name: SetIconName; size?: number; label?: string }) {
  if (Object.hasOwn(EXTRA, name)) return <LucideGlyph glyph={EXTRA[name as keyof typeof EXTRA]} size={size} label={label} />;
  return <ShellIcon name={name as ShellIconName} size={size} label={label} />;
}

/* ---------- async states ---------- */

export function Skeleton({ rows = 3, label }: { rows?: number; label: string }) {
  return (
    <div className="om-set-skeleton" role="status" aria-live="polite">
      <span className="om-visually-hidden">Loading {label}…</span>
      {Array.from({ length: rows }, (_, i) => (
        <div key={i} className="om-set-skel-row" aria-hidden="true">
          <span className="om-set-skel om-set-skel-dot" />
          <span className="om-set-skel-lines">
            <span className="om-set-skel" style={{ width: `${62 - i * 9}%` }} />
            <span className="om-set-skel om-set-skel-thin" style={{ width: `${38 + i * 7}%` }} />
          </span>
        </div>
      ))}
    </div>
  );
}

export interface AsyncProps<T> {
  value: Loadable<T>;
  /** What is being shown, in words: "sessions", "backup destinations". */
  label: string;
  now: number;
  rows?: number;
  onRetry?: () => void;
  /** True when the ready data has nothing to show; renders `empty` instead of children. */
  isEmpty?: (data: T) => boolean;
  empty?: ReactNode;
  children: (data: T, live: boolean) => ReactNode;
}

/**
 * One panel's data in one of four honest states (IA §4): a skeleton while loading, the error
 * code and message with Retry, the last known copy with its age when stale, or the content.
 */
export function Async<T>({ value, label, now, rows, onRetry, isEmpty, empty, children }: AsyncProps<T>) {
  if (value.status === 'loading') return <Skeleton rows={rows} label={label} />;
  if (value.status === 'error')
    return (
      <div className="om-set-error om-tone-bad" role="alert">
        <SetIcon name="alert" />
        <div className="om-set-error-text">
          <p>
            <strong>Could not load {label}.</strong> {errorText(value.error)}
          </p>
          <p className="om-set-meta">
            <code>{value.error.error}</code> · {value.error.message}
          </p>
        </div>
        {onRetry && (
          <Button size="sm" onClick={onRetry}>
            Retry
          </Button>
        )}
      </div>
    );
  const live = !value.stale;
  return (
    <div className={cx('om-set-async', !live && 'om-set-stale')}>
      {!live && (
        <p className="om-set-stale-note" role="status">
          <StatusPill tone="warn" label="Last known" detail={value.asOf && formatAgo(secondsSince(value.asOf, now))} />
          <span>The hub is not answering. This is the last copy it sent, not live. Changes are paused.</span>
        </p>
      )}
      {isEmpty?.(value.data) ? empty : children(value.data, live)}
    </div>
  );
}

/** EmptyState markup (same classes) that also takes the settings icons. */
export function Empty({ icon = 'info', title, children, command, action }: { icon?: SetIconName; title: string; children?: ReactNode; command?: string; action?: ReactNode }) {
  return (
    <div className="om-empty" role="note">
      <span className="om-empty-icon">
        <SetIcon name={icon} size={28} />
      </span>
      <p className="om-empty-title">{title}</p>
      {children && <div className="om-empty-body">{children}</div>}
      {command && (
        <p className="om-empty-cmd">
          <span className="om-visually-hidden">Or from a terminal: </span>
          <code>{command}</code>
        </p>
      )}
      {action && <div className="om-empty-action">{action}</div>}
    </div>
  );
}

/* ---------- layout pieces ---------- */

/** A titled group of rows inside a section, like an iOS/umbrelOS settings card. */
export function Group({ title, description, aside, children, id }: { title: string; description?: ReactNode; aside?: ReactNode; children: ReactNode; id?: string }) {
  const hid = useId();
  return (
    <section className="om-set-group" aria-labelledby={id ?? hid}>
      <header className="om-set-group-head">
        <div>
          <h3 id={id ?? hid}>{title}</h3>
          {description && <p className="om-set-group-desc">{description}</p>}
        </div>
        {aside && <div className="om-set-group-aside">{aside}</div>}
      </header>
      <div className="om-set-group-body">{children}</div>
    </section>
  );
}

/** One row: leading icon, title, description, and a trailing value or control. */
export function Row({ icon, title, description, meta, trailing, tone }: { icon?: SetIconName; title: ReactNode; description?: ReactNode; meta?: ReactNode; trailing?: ReactNode; tone?: Tone }) {
  return (
    <div className="om-set-row">
      {icon && (
        <span className={cx('om-set-row-icon', tone && `om-tone-${tone}`)}>
          <SetIcon name={icon} size={18} />
        </span>
      )}
      <div className="om-set-row-main">
        <div className="om-set-row-title">{title}</div>
        {description && <div className="om-set-row-desc">{description}</div>}
        {meta && <div className="om-set-meta">{meta}</div>}
      </div>
      {trailing && <div className="om-set-row-trail">{trailing}</div>}
    </div>
  );
}

/** A list of rows; `label` names the list for screen readers. */
export function Rows({ label, children }: { label: string; children: ReactNode }) {
  return (
    <ul className="om-set-rows" aria-label={label}>
      {Children.toArray(children).map((c, i) => (
        <li key={i}>{c}</li>
      ))}
    </ul>
  );
}

/**
 * A switch that shows the hub's value, not an optimistic one. Flipping it creates a request
 * (or an instant call); the value changes when the hub reports it changed.
 */
export function Switch({ checked, label, onToggle, disabled, describedBy }: { checked: boolean; label: string; onToggle: () => void; disabled?: boolean; describedBy?: string }) {
  return (
    <button type="button" role="switch" aria-checked={checked} aria-label={label} aria-describedby={describedBy} className="om-set-switch" disabled={disabled} onClick={onToggle}>
      <span className="om-set-switch-thumb" aria-hidden="true" />
    </button>
  );
}

/** The CLI and API calls behind a section (P4: every UI action maps to a call). */
export function CallHint({ calls }: { calls: string[] }) {
  return (
    <details className="om-details om-set-calls">
      <summary>Same thing from a terminal or the API</summary>
      <pre className="om-code">{calls.join('\n')}</pre>
    </details>
  );
}

/** Section title block at the top of a settings page. */
export function SectionHead({ icon, title, lede, aside }: { icon: SetIconName; title: string; lede: ReactNode; aside?: ReactNode }) {
  return (
    <header className="om-set-head">
      <span className="om-set-head-icon" aria-hidden="true">
        <SetIcon name={icon} size={22} />
      </span>
      <div className="om-set-head-text">
        <h2 className="om-set-title">{title}</h2>
        <p className="om-set-lede">{lede}</p>
      </div>
      {aside && <div className="om-set-head-aside">{aside}</div>}
    </header>
  );
}

/** QR modules from the gateway as an SVG. The code below it is the fallback for people who cannot scan. */
export function QrCode({ modules, label }: { modules: number[][]; label: string }) {
  const n = modules.length;
  return (
    <svg className="om-set-qr" viewBox={`-2 -2 ${n + 4} ${n + 4}`} role="img" aria-label={label} shapeRendering="crispEdges">
      <rect x={-2} y={-2} width={n + 4} height={n + 4} className="om-set-qr-bg" />
      {modules.flatMap((row, y) => row.map((m, x) => (m ? <rect key={`${x}-${y}`} x={x} y={y} width={1} height={1} className="om-set-qr-on" /> : null)))}
    </svg>
  );
}

/** A small stat: label, value, and an optional pill. */
export function Fact({ label, value, pill }: { label: string; value: ReactNode; pill?: ReactNode }) {
  return (
    <div className="om-set-fact">
      <span className="om-set-fact-label">{label}</span>
      <span className="om-set-fact-value">{value}</span>
      {pill}
    </div>
  );
}
