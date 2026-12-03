// SPDX-License-Identifier: Apache-2.0
// MH-17: the org chart of agent teams. A controller leads members grouped by session; the owner sets the
// ceiling, each member's daily budget and removes members. New hires wait in Approvals.
import { useId, useState, type FormEvent } from 'react';
import { type components } from '@onemind/sdk';
import { Button, Card, StatusPill } from '@onemind/ui';
import { Link } from 'react-router';
import { useGateway, viaSdk } from '../../lib/gateway';
import { usePoll } from '../../lib/hooks';
import { useSignedIn } from '../../session';
import { useShell } from '../../shell/Shell';
import { href } from '../../shell/routes';
import { Load, TextField, useBusy, useRun } from '../parts';

type Schemas = components['schemas'];
type Team = Schemas['TeamView'];
type Member = Schemas['TeamMember'];

const label = (id: string) => id.replace(/^agent:/, '');
const enc = encodeURIComponent;

export function LegacyTeams() {
  const { role } = useShell();
  const { token, mock } = useSignedIn();
  if (role !== 'owner' || mock) return <p className="om-hint">The hub owner manages agent teams on a connected hub.</p>;
  return <OwnerTeams token={token} />;
}

function OwnerTeams({ token }: { token: string }) {
  const client = useGateway(token);
  const teams = usePoll(() => viaSdk(() => client.call<Schemas['TeamList']>({ method: 'GET', path: '/v1/agents/teams' })));
  const run = useRun();
  const [busy, doBusy] = useBusy();

  const act = (what: string, fn: () => Promise<unknown>) => doBusy(() => run(async () => { await fn(); await teams.reload(); }, what));
  const setBudget = (team: string, member: string, budget: number) => act(`Could not set the budget of ${label(member)}`, () =>
    viaSdk(() => client.call<Team>({ method: 'PUT', path: `/v1/agents/teams/${enc(team)}/members/${enc(member)}/budget`, body: { budget_per_day: budget } })));
  const remove = (team: string, member: string) => act(`Could not remove ${label(member)}`, () =>
    viaSdk(() => client.call<Team>({ method: 'DELETE', path: `/v1/agents/teams/${enc(team)}/members/${enc(member)}` })));
  const dissolve = (team: string) => act(`Could not dissolve ${team}`, () =>
    viaSdk(() => client.call<Schemas['TeamDeleted']>({ method: 'DELETE', path: `/v1/agents/teams/${enc(team)}` })));
  const save = (name: string, controller: string, scopes: string[]) => act(`Could not save team ${name}`, () =>
    viaSdk(() => client.call<Team>({ method: 'PUT', path: `/v1/agents/teams/${enc(name)}`, body: { controller, scopes } })));

  return <Card title="Agent teams">
    <Load res={teams} what="Reading agent teams">{({ teams: list }) => <div className="dash-stack">
      {list.length === 0 && <p>No agent teams yet. Create one below, then agents or you request hires; you approve each in Approvals.</p>}
      {list.map((team) => <TeamChart key={team.name} team={team} busy={busy} onBudget={setBudget} onRemove={remove} onDissolve={dissolve} />)}
      <TeamForm busy={busy} onSave={save} />
    </div>}</Load>
  </Card>;
}

function TeamChart({ team, busy, onBudget, onRemove, onDissolve }: {
  team: Team; busy: boolean;
  onBudget: (team: string, member: string, budget: number) => Promise<void> | void;
  onRemove: (team: string, member: string) => Promise<void> | void;
  onDissolve: (team: string) => Promise<void> | void;
}) {
  const byId = new Map(team.members.map((m) => [m.id, m]));
  return <Card level={3} as="article" title={team.name}
    aside={<Button size="sm" variant="ghost" disabled={busy} onClick={() => void onDissolve(team.name)}>Dissolve {team.name}</Button>}>
    <p><StatusPill tone="ok" label="Controller" /> <strong>{label(team.controller)}</strong></p>
    <p className="om-hint">Ceiling: {team.scopes.join(', ')}. No member holds more.</p>
    {team.members.length === 0 && <p>No members yet.</p>}
    <ul aria-label={`Members of ${team.name}, by session`}>
      {team.sessions.map((group) => <li key={group.session ?? '-'}>
        <span>{group.session ? `Session ${group.session}` : 'No session set'}</span>
        <ul>{group.members.map((id) => byId.get(id)).filter((m): m is Member => !!m).map((m) =>
          <MemberRow key={m.id} team={team.name} member={m} busy={busy} onBudget={onBudget} onRemove={onRemove} />)}</ul>
      </li>)}
    </ul>
    {team.pending_hires.map((h) => <p key={h.action_id} role="status">
      Waiting for your approval: {label(h.member)} ({h.scopes.join(', ')}). <Link to={href.approval(h.action_id)}>Review hire of {label(h.member)}</Link>
    </p>)}
  </Card>;
}

function MemberRow({ team, member, busy, onBudget, onRemove }: {
  team: string; member: Member; busy: boolean;
  onBudget: (team: string, member: string, budget: number) => Promise<void> | void;
  onRemove: (team: string, member: string) => Promise<void> | void;
}) {
  const id = useId();
  const [budget, setBudget] = useState(String(member.budget_per_day));
  const n = Number(budget);
  const valid = budget.trim() !== '' && Number.isInteger(n) && n >= 0 && n <= 10_000;
  return <li className="om-row">
    <span>{label(member.id)}: {member.scopes.join(', ')}. {member.used_24h} of {member.budget_per_day} requests today.</span>
    <label htmlFor={id}>Daily budget for {label(member.id)}</label>
    <input id={id} inputMode="numeric" value={budget} onChange={(e) => setBudget(e.target.value)} />
    <Button size="sm" variant="secondary" disabled={busy || !valid || n === member.budget_per_day} onClick={() => void onBudget(team, member.id, n)}>Save budget for {label(member.id)}</Button>
    <Button size="sm" variant="ghost" disabled={busy} onClick={() => void onRemove(team, member.id)}>Remove {label(member.id)}</Button>
  </li>;
}

function TeamForm({ busy, onSave }: { busy: boolean; onSave: (name: string, controller: string, scopes: string[]) => Promise<void> | void }) {
  const id = useId();
  const [name, setName] = useState('');
  const [controller, setController] = useState('');
  const [scopes, setScopes] = useState('');
  const list = scopes.split(',').map((s) => s.trim()).filter(Boolean);
  const valid = /^[a-z0-9][a-z0-9-]{0,39}$/.test(name) && /^[a-z0-9][a-z0-9._:-]{0,79}$/.test(controller) && list.length > 0;
  function submit(event: FormEvent) {
    event.preventDefault();
    if (busy || !valid) return;
    void Promise.resolve(onSave(name, controller, list)).then(() => { setName(''); setController(''); setScopes(''); });
  }
  return <form className="dash-form" onSubmit={submit}>
    <p className="om-hint">Create a team, or change a team's controller and ceiling by using its name. A lower ceiling cuts members' scopes to fit.</p>
    <TextField id={`${id}-name`} label="Team name (a-z, 0-9, -)" value={name} onChange={setName} />
    <TextField id={`${id}-ctl`} label="Controller agent (for example agent:lead)" value={controller} onChange={setController} />
    <TextField id={`${id}-scopes`} label="Ceiling scopes, comma separated" value={scopes} onChange={setScopes} />
    <Button type="submit" disabled={busy || !valid}>Save team</Button>
  </form>;
}
