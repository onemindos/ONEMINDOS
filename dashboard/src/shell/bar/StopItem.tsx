// SPDX-License-Identifier: Apache-2.0
// STOP in the bar: what is true now, a list of what to stop, for how long, and one button that does it at once.
import { useRef, useState, useSyncExternalStore, type ReactNode } from 'react';
import type { components } from '@onemind/sdk';
import { Button, Dialog, Icon } from '@onemind/ui';
import { useGateway, viaSdk } from '../../lib/gateway';
import { usePoll } from '../../lib/hooks';
import { useSignedIn } from '../../session';
import { useStopControls, type Agent } from '../stop/StopControls';
import { NAMED_GROUPS, namedScope, useNamedStopTargets } from '../stop/namedStops';
import { agentOf, judge, nameOf, SHOWN, STAYS_OFF, useStops, type Duration, type Status, type Stops, type TargetId } from '../stop/useStops';
import { BarItem } from './barItem';
import { Choice, Group, Row } from './parts';

type StopView = components['schemas']['StopView'];
const PAGE = '/stop';
const DURATIONS = [['until_resumed', 'Until I resume'], ['1h', '1 hour'], ['15m', '15 minutes']] as const;
const NARROW = '(max-width: 720px)';
const watch = (notify: () => void) => { const media = window.matchMedia?.(NARROW); media?.addEventListener?.('change', notify); return () => media?.removeEventListener?.('change', notify); };
const narrow = () => window.matchMedia?.(NARROW)?.matches ?? false;
const words = (names: string[]) => names.length < 2 ? names.join('') : `${names.slice(0, -1).join(', ')} and ${names.at(-1)}`;

/** On a narrow screen, and where the page's own state is not there, STOP leads to the page. */
export function StopItem() {
  const controls = useStopControls();
  const small = useSyncExternalStore(watch, narrow, () => false);
  return !controls || small ? <a className="dsk-preview-control dsk-preview-stop" href={PAGE}>STOP</a> : <Item controls={controls} />;
}

type Picks = ReadonlySet<TargetId>;
type Ask = { ids: TargetId[]; others: StopView[]; name: string };

function Item({ controls }: { controls: NonNullable<ReturnType<typeof useStopControls>> }) {
  const stops = useStops(controls);
  const [ask, setAsk] = useState<Ask>();
  const root = useRef<HTMLSpanElement>(null);
  const all = [...SHOWN.map(part => part.id as TargetId), ...stops.agentIds, ...stops.namedIds].map(id => ({ id, ...stops.status(id) }));
  const on = [...all.filter(item => (item.state === 'stopped' || item.state === 'part') && item.resume).map(item => nameOf(item.id)), ...stops.elsewhere.map(elsewhereName)];
  const open = all.some(item => item.state === 'failed' || item.state === 'part') || !!(controls.kill.error && controls.kill.data?.on);
  const said = [on.length ? `${on.length} stopped` : '', open ? 'not confirmed' : ''].filter(Boolean).join(', ');
  return <>
    <BarItem id="stop" title="Stop" width="panel" className="dsk-preview-stop" label={`STOP${on.length ? `. Stopped now: ${words(on)}` : ''}${open ? '. Something is not confirmed' : ''}`}
      content={<><span>STOP</span>{said && <span className="bar-stop-on"><Icon name={open ? 'alert' : 'lock'} size={13} />{said}</span>}</>}>
      {() => <Panel stops={stops} onAsk={setAsk} />}
    </BarItem>
    <span ref={root} hidden />
    <Dialog open={!!ask} role="alertdialog" onClose={() => setAsk(undefined)} title={ask ? `Resume ${ask.name}?` : 'Resume?'}
      description="What was stopped can go on. The hub may ask you to show that it is you. Things that move still need a person’s approval."
      actions={<>
        <Button variant="ghost" onClick={() => setAsk(undefined)}>Cancel</Button>
        <Button variant="primary" onClick={() => {
          const now = ask; setAsk(undefined);
          if (now) void stops.resume(now.ids, now.others).then(() => {
            // The Resume button is gone with the stop: the focus stays in the panel, not nowhere.
            if (document.activeElement === document.body) root.current?.parentElement?.querySelector<HTMLElement>('[data-bar-item="stop"] .bar-panel:not([hidden])')?.focus();
          });
        }}>{ask ? `Resume ${ask.name}` : 'Resume'}</Button>
      </>} />
  </>;
}

const PAGE_ONLY: Record<string, string> = { sessions: 'Other sessions', tokens: 'Agent and plugin tokens', network: 'Network' };
function elsewhereName(stop: StopView) {
  if (stop.scope.kind === 'everything') return 'Everything';
  return PAGE_ONLY[stop.scope.id ?? ''] ?? `${stop.scope.kind === 'node' ? 'Computer' : 'Place'} ${stop.scope.id ?? ''}`.trim();
}

function Panel({ stops, onAsk }: { stops: Stops; onAsk: (ask: Ask) => void }) {
  const { status, owner } = stops;
  const named = useNamedStopTargets(owner);
  const free = (id: TargetId) => !['stopped', 'part', 'waiting'].includes(status(id).state);
  const [picks, setPicks] = useState<Picks>(() => new Set<TargetId>(free('agents') ? ['agents'] : []));
  const [duration, setDuration] = useState<Duration>('until_resumed');
  const [names, setNames] = useState<ReadonlySet<TargetId>>(new Set());
  const [pressed, setPressed] = useState<readonly TargetId[]>([]);
  const agents = status('agents'), moving = status('physical');
  // What was stopped meanwhile, here or elsewhere, is no longer picked.
  const chosen = [...picks].filter(id => {
    const scope = namedScope(id);
    return free(id) && !(agentOf(id) && !free('agents')) && (!scope || named[scope.kind].ids.some(one => one === id));
  });
  const parts = SHOWN.map(part => part.id as TargetId);
  const left = parts.filter(free);
  const resumable = [...parts, ...stops.agentIds, ...stops.namedIds].filter(id => status(id).resume);
  const everything = stops.elsewhere.filter(one => one.scope.kind === 'everything' || one.scope.kind === 'node' || one.scope.kind === 'place');

  if (!owner) return <>
    <h3 className="bar-heading">Stop</h3>
    <ul className="bar-stop-now" aria-label="Right now"><Now name="AI agents" status={agents} word={agents.state === 'free' ? agents.text : undefined} /></ul>
    <p className="bar-text">Only the owner of this box can stop and resume, and see what else is stopped.</p>
    <Group><Row icon="external" href={PAGE}>Open the Stop page</Row></Group>
  </>;

  const toggle = (id: TargetId) => setPicks(previous => {
    const next = new Set(previous);
    if (id === 'agents' || id === 'apps' || id === 'machines') for (const one of previous) {
      const scope = namedScope(one);
      if ((id === 'agents' && agentOf(one)) || (id === 'apps' && scope?.kind === 'app')
        || (id === 'machines' && scope?.kind === 'machine')) next.delete(one);
    }
    if (!next.delete(id)) next.add(id);
    return next;
  });
  const allPicked = left.length > 0 && left.every(id => chosen.includes(id));
  const label = !chosen.length ? 'Stop' : allPicked && left.length === parts.length ? 'Stop everything above' : `Stop ${words([
    ...SHOWN.filter(part => chosen.includes(part.id)).map(part => part.name),
    ...(count => count.length > 2 ? [`${count.length} AI agents`] : count.map(nameOf))(chosen.filter(id => agentOf(id))),
    ...chosen.filter(id => namedScope(id)).map(nameOf),
  ])}`;
  const go = () => { if (!chosen.length) return; setPressed(chosen); setPicks(new Set()); stops.stop(chosen, duration); };
  const staying = chosen.filter(id => STAYS_OFF.includes(id) || namedScope(id)).map(nameOf);

  return <>
    <Group title="Right now">
      <ul className="bar-stop-now">
        <Now name="AI agents" status={agents} word={agents.state === 'free' ? agents.text : undefined} />
        <Now name="Things that move" status={moving} word={moving.state === 'stopped' ? 'Locked' : undefined} />
        {!stops.scopedKnown && <Now name="Other stops" status={{ state: 'unknown', text: '' }} />}
        {parts.filter(id => id !== 'agents' && id !== 'physical' && ['stopped', 'part'].includes(status(id).state)).map(id => <Now key={id} name={nameOf(id)} status={status(id)} />)}
        {stops.elsewhere.map(one => <Now key={one.id} name={elsewhereName(one)} status={judge(one)}>
          {everything.includes(one) ? <Button size="sm" aria-label={`Resume ${elsewhereName(one)}`} onClick={() => onAsk({ ids: [], others: [one], name: elsewhereName(one) })}>Resume</Button> : <a className="bar-link" href={PAGE}>Stop page</a>}
        </Now>)}
      </ul>
      {resumable.length + everything.length > 1 && <div className="bar-stop-all"><Button size="sm" onClick={() => onAsk({ ids: resumable, others: everything, name: 'all' })}>Resume all</Button></div>}
      {stops.elsewhereProblem && <p className="bar-text" role="alert">{stops.elsewhereProblem}</p>}
    </Group>
    <Group title="What to stop">
      {left.length > 0 && <Check name="Everything below" on={allPicked ? true : chosen.length ? 'mixed' : false} onToggle={() => setPicks(new Set(allPicked ? [] : left))} />}
      {SHOWN.map(part => {
        const id: TargetId = part.id;
        const kind = id === 'apps' ? 'app' : id === 'machines' ? 'machine' : undefined;
        const inventory = kind && named[kind];
        const matching = kind ? stops.namedIds.filter(one => namedScope(one)?.kind === kind) : [];
        const expanded = names.has(id);
        const live = inventory ? inventory.ids : [];
        const single = chosen.some(one => kind ? namedScope(one)?.kind === kind : id === 'agents' && agentOf(one));
        const namedIds = [...new Set<TargetId>([...(expanded ? live : []), ...matching])];
        const toggleName = (one: TargetId) => setPicks(previous => {
          const next = new Set(previous);
          if (next.delete(id)) live.filter(free).forEach(target => next.add(target));
          if (!next.delete(one)) next.add(one);
          return next;
        });
        return <div className="bar-stop-part" key={id}>
          <Line id={id} what={part.what} stops={stops} on={chosen.includes(id) ? true : single ? 'mixed' : false} onToggle={() => toggle(id)} onAsk={onAsk}>
            {(id === 'agents' || (inventory && inventory.supported)) && <button type="button" className="bar-clear" aria-expanded={expanded}
              aria-label={`Names of the ${part.name}`} onClick={() => setNames(previous => {
                const next = new Set(previous);
                if (!next.delete(id)) next.add(id);
                return next;
              })}><Icon className="bar-turn" name="chevron" size={14} /></button>}
          </Line>
          {id === 'agents' && (expanded ? <Names stops={stops} picks={picks} onPick={setPicks} onAsk={onAsk} />
            : stops.agentIds.length > 0 && <div className="bar-stop-names">{stops.agentIds.map(one => <Line key={one} id={one} stops={stops} on={picks.has(one)} onToggle={() => toggle(one)} onAsk={onAsk} />)}</div>)}
          {kind && (namedIds.length > 0 || (expanded && inventory && inventory.supported)) && <div className="bar-stop-names" role="group" aria-label={`${NAMED_GROUPS[kind]} by name`}>
            {expanded && inventory && inventory.supported && (inventory.error ? <p className="bar-text bar-hint">The hub could not confirm the names.</p>
              : !namedIds.length && <p className="bar-text bar-hint">{inventory.loading ? 'Reading the names…' : 'There are no names to show.'}</p>)}
            {namedIds.map(one => <Line key={one} id={one} stops={stops} on={picks.has(id) || picks.has(one)}
              canStop={live.some(target => target === one)} onToggle={() => toggleName(one)} onAsk={onAsk} />)}
          </div>}
        </div>;
      })}
    </Group>
    <Group>
      <div className="bar-stop-time"><Choice name="For how long" options={DURATIONS} control={{ value: duration, set: setDuration }} /></div>
      {duration !== 'until_resumed' && staying.length > 0 && <p className="bar-text bar-hint">{words(staying)} stay off after that time, until you press Resume.</p>}
    </Group>
    {/* Always in sight, however long the list is. */}
    <div className="bar-stop-go">
      <Button variant="danger" aria-disabled={!chosen.length || undefined} aria-describedby="bar-stop-why" onClick={go}>{label}</Button>
      <p id="bar-stop-why" className="bar-hint" hidden={!!chosen.length}>{!chosen.length ? (left.length ? 'Nothing is ticked. Tick what you want to stop.' : 'Everything here is stopped already.') : ''}</p>
      <p role="status">{summary(pressed, status)}</p>
    </div>
    <Group>
      <p className="bar-text bar-hint">Signing out other sessions, taking back tokens and cutting the network are not part of this. They are on the Stop page.</p>
      <Row icon="external" href={PAGE}>Open the Stop page</Row>
    </Group>
  </>;
}

/** Never one good line over a part that failed. */
function summary(pressed: readonly TargetId[], status: Stops['status']) {
  if (!pressed.length) return '';
  const is = (...states: Status['state'][]) => pressed.filter(id => states.includes(status(id).state));
  const waiting = is('waiting'), done = is('stopped'), open = is('part', 'failed', 'unknown');
  if (!waiting.length && !open.length) return done.length ? `${pressed.length > 1 ? `All ${pressed.length} stopped` : 'Stopped'} and confirmed by the hub.` : '';
  return [`${done.length} of ${pressed.length} stopped and confirmed.`, open.length ? `Not confirmed: ${words(open.map(nameOf))}.` : '', waiting.length ? `Waiting for the hub: ${words(waiting.map(nameOf))}.` : ''].filter(Boolean).join(' ');
}

/** The state in a word or two; the whole sentence stands in the row of the thing itself. */
const SHORT = { free: 'Allowed', stopped: 'Stopped', part: 'Not all confirmed', failed: 'Not confirmed', unknown: 'Not confirmed', waiting: 'Waiting for the hub' } as const;
const MARK = { free: 'check', stopped: 'lock', part: 'alert', failed: 'alert', unknown: 'info', waiting: 'clock' } as const;
function Now({ name, status, word, children }: { name: string; status: Status; word?: string; children?: ReactNode }) {
  return <li data-state={status.state}><Icon name={MARK[status.state]} size={16} /><strong className="bar-label">{name}</strong><span className="bar-hint">{word ?? SHORT[status.state]}</span>{children}</li>;
}

function Check({ name, hint, on, onToggle }: { name: string; hint?: string; on: boolean | 'mixed'; onToggle: () => void }) {
  return <button type="button" role="checkbox" className="bar-row bar-check" aria-checked={on} aria-label={name} title={hint} onClick={onToggle}>
    <span className="bar-box" aria-hidden="true">{on === true && <Icon name="check" size={13} />}</span>
    <span className="bar-label">{name}{hint && <span className="bar-hint">{hint}</span>}</span>
  </button>;
}

/** One thing that can be stopped: a box to tick, or what became of it and the way back. */
function Line({ id, what, stops, on, onToggle, onAsk, canStop = true, children }: { id: TargetId; what?: string; stops: Stops; on: boolean | 'mixed'; onToggle: () => void; onAsk: (ask: Ask) => void; canStop?: boolean; children?: ReactNode }) {
  const now = stops.status(id), name = nameOf(id);
  const pickable = ['free', 'unknown', 'failed'].includes(now.state);
  return <div className="bar-stop-line" data-state={now.state}>
    {pickable && canStop ? <Check name={name} hint={now.state === 'failed' ? now.text : what} on={on} onToggle={onToggle} />
      : <div className="bar-row bar-stop-said" data-state={now.state}><Icon name={MARK[now.state]} size={16} /><span className="bar-label">{name}<span className="bar-hint">{now.text}</span>{now.problem && <span className="bar-hint" role="alert">{now.problem}</span>}</span></div>}
    {now.again && canStop && <Button size="sm" aria-label={`Try again: ${name}`} onClick={() => stops.again(id)}>Try again</Button>}
    {now.resume && <Button size="sm" aria-label={`Resume ${name}`} onClick={() => onAsk({ ids: [id], others: [], name })}>Resume</Button>}
    {children}
  </div>;
}

/** The agents by name, so one alone can be stopped. */
function Names({ stops, picks, onPick, onAsk }: { stops: Stops; picks: Picks; onPick: (picks: Picks) => void; onAsk: (ask: Ask) => void }) {
  const { token } = useSignedIn();
  const sdk = useGateway(token);
  const agents = usePoll(async () => {
    const rows = await viaSdk(() => sdk.call<Agent[]>({ method: 'GET', path: '/v1/agents' }));
    if (!Array.isArray(rows)) throw new Error('The hub returned an invalid agent list.');
    return rows.filter(row => row && typeof row.id === 'string');
  }, 30_000);
  const rows = agents.data ?? [];
  const live = rows.filter(row => !row.cancelled).map((row): TargetId => `agent:${row.id}`);
  const ids = [...new Set([...live, ...stops.agentIds])];
  const whole = picks.has('agents');
  const toggle = (id: TargetId) => {
    const next = new Set(picks);
    if (whole) { next.delete('agents'); live.forEach(one => next.add(one)); }
    if (!next.delete(id)) next.add(id);
    if (!whole && live.length > 1 && live.every(one => next.has(one))) { live.forEach(one => next.delete(one)); next.add('agents'); }
    onPick(next);
  };
  return <div className="bar-stop-names" role="group" aria-label="AI agents by name">
    {agents.error ? <p className="bar-text bar-hint">The hub does not say which agents there are. All of them can still be stopped.</p>
      : agents.loading ? <p className="bar-text bar-hint">Reading the names…</p> : !ids.length && <p className="bar-text bar-hint">No AI agent has used this box yet.</p>}
    {ids.map(id => <Line key={id} id={id} stops={stops} on={whole || picks.has(id)} onToggle={() => toggle(id)} onAsk={onAsk} />)}
    {rows.filter(row => row.cancelled).map(row => <p key={row.id} className="bar-text bar-hint">{row.id}: cancelled on the Stop page</p>)}
  </div>;
}
