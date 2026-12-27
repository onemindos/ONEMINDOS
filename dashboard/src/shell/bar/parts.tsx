// SPDX-License-Identifier: Apache-2.0
// The pieces every panel of the bar is made of, so they all look and answer the same.
import { useId, type ReactNode } from 'react';
import { Icon, type IconName } from '@onemind/ui';
import { NOT_CONNECTED, type ChoiceControl, type LevelControl } from './controls';

export function Group({ label, title, children }: { label?: string; title?: string; children: ReactNode }) {
  const id = useId();
  return <div className="bar-group" role="group" aria-label={title ? undefined : label} aria-labelledby={title ? id : undefined}>
    {title && <h3 className="bar-title" id={id}>{title}</h3>}
    {children}
  </div>;
}

interface RowProps {
  icon?: IconName;
  children: ReactNode;
  hint?: ReactNode;
  shortcut?: string;
  /** Why it cannot be used now. The row stays in its place and can be reached, but does nothing. */
  off?: string;
  href?: string;
  expanded?: boolean;
  /** One of a set: marked when it is the one in use. */
  chosen?: boolean;
  /** The focus starts here when the panel opens. */
  first?: boolean;
  onClick?: () => void;
}
/** One line of a menu: a button, or a link when it leads somewhere. */
export function Row({ icon, children, hint, shortcut, off, href, expanded, chosen, first, onClick }: RowProps) {
  const inside = <>
    {icon && <Icon name={icon} size={16} />}
    <span className="bar-label">{children}</span>
    {/* The spaces keep the words apart for a screen reader. */}
    {(off ?? hint) && <> <span className="bar-hint">{off ?? hint}</span></>}
    {chosen && <Icon className="bar-chosen" name="check" size={15} />}
    {shortcut && !off && <> <kbd className="bar-hint">{shortcut}</kbd></>}
    {expanded !== undefined && <Icon className="bar-turn" name="chevron" size={13} />}
  </>;
  if (href && !off) return <a className="bar-row" href={href} onClick={onClick}>{inside}</a>;
  return <button type="button" className="bar-row" aria-disabled={off ? true : undefined} aria-expanded={expanded} aria-pressed={chosen} data-first={first ? '' : undefined} onClick={off ? undefined : onClick}>{inside}</button>;
}

/** A square of the control centre. `on` makes it a switch. */
export function Tile({ icon, name, state, on, off, onClick }: {
  icon: IconName; name: string; state: string; on?: boolean; off?: boolean; onClick?: () => void;
}) {
  const id = useId();
  return <button type="button" className="bar-tile" data-on={on || undefined} aria-pressed={off ? undefined : on} aria-disabled={off || undefined}
    aria-label={name} aria-describedby={id} onClick={off ? undefined : onClick}>
    <span className="bar-tile-icon"><Icon name={icon} size={17} /></span>
    <span className="bar-tile-text"><strong>{name}</strong><span id={id}>{state}</span></span>
  </button>;
}

export function SwitchRow({ icon, name, state, on, off, busy, onChange }: {
  icon?: IconName; name: string; state: string; on: boolean; off?: boolean; busy?: boolean; onChange?: (on: boolean) => void;
}) {
  const id = useId();
  return <button type="button" role="switch" className="bar-row bar-switch" aria-checked={on} aria-label={name} aria-describedby={id}
    aria-disabled={off || busy || undefined} onClick={off || busy ? undefined : () => onChange?.(!on)}>
    {icon && <Icon name={icon} size={16} />}
    <span className="bar-label">{name}<span className="bar-hint" id={id}>{state}</span></span>
    <span className="bar-knob" aria-hidden="true" />
  </button>;
}

/** A slider with its name and, on the right, its value. Without a control it is drawn in its place, switched off. */
export function LevelRow({ icon, name, control }: { icon: IconName; name: string; control: LevelControl | undefined }) {
  const id = useId();
  const level = control?.level ?? null;
  const said = !control ? NOT_CONNECTED : control.note ?? (level === null ? 'Not set' : `${Math.round(level)}%`);
  return <div className="bar-level" data-off={!control || undefined}>
    <label htmlFor={id}>{name}</label><span className="bar-hint" id={`${id}-said`}>{said}</span>
    <span className="bar-level-line"><Icon name={icon} size={16} />
      <input id={id} type="range" min={control?.min ?? 0} max={100} step={1} value={level ?? control?.min ?? 0} disabled={!control || control.busy}
        aria-describedby={`${id}-said`} onChange={event => control?.set(event.currentTarget.valueAsNumber)} />
    </span>
  </div>;
}

export function Choice<T extends string>({ name, options, control, off }: {
  name: string; options: readonly (readonly [T, string])[]; control: ChoiceControl<T> | undefined; off?: string;
}) {
  const id = useId();
  return <div className="bar-choice" data-off={!control || undefined}>
    <span id={id}>{name}</span>{!control && <span className="bar-hint">{off ?? NOT_CONNECTED}</span>}
    <div className="bar-seg" role="group" aria-labelledby={id}>
      {options.map(([value, label]) => <button key={value} type="button" aria-pressed={control ? control.value === value : undefined} disabled={!control || control.busy}
        onClick={() => control?.set(value)}>{label}</button>)}
    </div>
  </div>;
}
