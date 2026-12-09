// SPDX-License-Identifier: Apache-2.0
import { useId, useState, type FormEvent } from 'react';
import { Link } from 'react-router';
import type { OneMind, components, operations } from '@onemind/sdk';
import { Button, Dialog } from '@onemind/ui';
import { sessionLapsed, viaSdk } from '../../lib/gateway';
import { usePoll } from '../../lib/hooks';
import { useSignedIn } from '../../session';
import { record, records, str } from '../records';

type RuleBody = operations['automation.rules.create']['requestBody']['content']['application/json'];
type RulePatch = operations['automation.rules.update']['requestBody']['content']['application/json'];
type DryRunBody = components['schemas']['DryRunBody'];
type Rule = Record<string, unknown>;
type Condition = { field: string; type: 'text' | 'number' | 'true' | 'false'; value: string };
type Action = { type: string; appId: string };
type Draft = { name: string; kind: 'schedule' | 'event'; cron: string; zone: string; event: string; where: Condition[]; actions: Action[] };
type Preview = { revision: number; requests: Rule[]; skipped: number; truncated: boolean };

// The automation registry permits these lifecycle requests. The gateway validates every saved rule.
const REQUESTS = {
  'app.install': 'Install app', 'app.restart': 'Restart app', 'app.update': 'Update app', 'app.remove': 'Remove app and keep its data',
} as const satisfies Partial<Record<components['schemas']['PlainActionRequest']['type'] | components['schemas']['PlacedActionRequest']['type'], string>>;
const FIELDS = ['resource.id', 'resource.kind', 'source_id', 'severity', 'data.'];
const problem = (error: unknown) => error instanceof Error ? error.message : String(error);
const blankAction = (): Action => ({ type: 'app.restart', appId: '' });

function object(value: unknown): Rule {
  return value && typeof value === 'object' && !Array.isArray(value) ? value as Rule : {};
}

function draftFor(rule?: Rule): Draft {
  const trigger = object(rule?.trigger);
  const schedule = object(trigger.schedule), event = object(trigger.event);
  const where = Object.entries(object(event.where)).map(([field, value]): Condition => ({
    field, value: typeof value === 'string' || typeof value === 'number' ? String(value) : '',
    type: typeof value === 'number' ? 'number' : value === true ? 'true' : value === false ? 'false' : 'text',
  }));
  const actions = Array.isArray(rule?.actions) ? rule.actions.map((a) => {
    const action = object(a);
    return { type: str(action.type, ''), appId: str(object(action.params).app_id, '') };
  }) : [];
  return { name: str(rule?.name, ''), kind: trigger.event ? 'event' : 'schedule', cron: str(schedule.cron, ''),
    zone: str(schedule.tz, 'box'), event: str(event.type, ''), where, actions: actions.length ? actions : [blankAction()] };
}

function buildRule(draft: Draft): RuleBody {
  const where: Record<string, string | number | boolean> = Object.create(null);
  if (draft.kind === 'event') for (const item of draft.where) {
    const key = item.field.trim();
    if (!key) throw new Error('Choose a field for each event condition.');
    if (Object.hasOwn(where, key)) throw new Error(`Use each event field once. ${key} appears more than once.`);
    if (item.type === 'number' && (!item.value.trim() || !Number.isFinite(Number(item.value)))) {
      throw new Error('Enter a number for each condition marked as a number.');
    }
    where[key] = item.type === 'text' ? item.value : item.type === 'number' ? Number(item.value) : item.type === 'true';
  }
  const name = draft.name.trim();
  if (!name) throw new Error('Give the rule a name.');
  const actions = draft.actions.map(({ type, appId }) => {
    if (!type || !appId.trim()) throw new Error('Choose an action and enter an app ID for each request.');
    return { type, params: { app_id: appId.trim() } };
  });
  return { name, actions, trigger: draft.kind === 'schedule'
    ? { schedule: { cron: draft.cron.trim(), tz: draft.zone.trim() || 'box' } }
    : { event: { type: draft.event.trim(), where } } };
}

export function RuleEditor({ sdk, rule, close, reload }: { sdk: OneMind; rule?: Rule; close(): void; reload(): Promise<void> }) {
  const { signOut } = useSignedIn();
  const formId = useId();
  const apps = usePoll(() => viaSdk(sdk.apps.list), 0);
  const [draft, setDraft] = useState(() => draftFor(rule));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const patch = (values: Partial<Draft>) => setDraft(current => ({ ...current, ...values }));
  const updateCondition = (index: number, values: Partial<Condition>) => patch({ where: draft.where.map((item, i) => i === index ? { ...item, ...values } : item) });
  const updateAction = (index: number, values: Partial<Action>) => patch({ actions: draft.actions.map((item, i) => i === index ? { ...item, ...values } : item) });
  const id = typeof rule?.id === 'string' ? rule.id : undefined;

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    setError('');
    try {
      const body = buildRule(draft);
      if (id) {
        const current = record(await sdk.call<unknown>({ method: 'GET', path: `/v1/automation/rules/${encodeURIComponent(id)}` }));
        if (current.id !== id || typeof current.revision !== 'number' || current.revision !== rule?.revision) {
          throw new Error('This rule changed. Close the editor and reopen the current rule.');
        }
        const changes: RulePatch = { ...body, expected_revision: current.revision };
        await sdk.call<unknown>({ method: 'PATCH', path: `/v1/automation/rules/${encodeURIComponent(id)}`, body: changes });
      } else {
        await sdk.call<unknown>({ method: 'POST', path: '/v1/automation/rules', body });
      }
      await reload();
      close();
    } catch (reason) {
      if (sessionLapsed(reason)) signOut();
      else setError(problem(reason));
    } finally { setBusy(false); }
  }

  return <Dialog open title={id ? `Edit ${str(rule?.name, id)}` : 'New automation rule'} onClose={() => { if (!busy) close(); }} size="lg"
    actions={<><Button disabled={busy} onClick={close}>Cancel</Button><Button variant="primary" type="submit" form={formId} busy={busy}>Save rule</Button></>}>
    <form id={formId} onSubmit={event => void save(event)} className="dash-stack">
      <label>Rule name <input className="om-input" value={draft.name} required maxLength={120} disabled={busy} onChange={e => patch({ name: e.target.value })} /></label>
      <fieldset disabled={busy}><legend>Trigger</legend>
        <label>Trigger type <select className="om-input" value={draft.kind} onChange={e => patch({ kind: e.target.value === 'event' ? 'event' : 'schedule' })}>
          <option value="schedule">Schedule</option><option value="event">Event</option>
        </select></label>
        {draft.kind === 'schedule' ? <>
          <p><label>Cron schedule <input className="om-input" value={draft.cron} required placeholder="0 3 * * *" onChange={e => patch({ cron: e.target.value })} /></label></p>
          <p><label>Time zone <input className="om-input" value={draft.zone} maxLength={64} onChange={e => patch({ zone: e.target.value })} /></label></p>
          <p className="om-hint">A five-field cron schedule uses minute, hour, day, month and weekday. Use “box” for the hub’s time zone.</p>
        </> : <>
          <p><label>Event type <input className="om-input" required maxLength={200} value={draft.event} placeholder="app.unhealthy" onChange={e => patch({ event: e.target.value })} /></label></p>
          <h3>Event conditions</h3>
          <p className="om-hint">The event must match every condition.</p>
          <datalist id={`${formId}-fields`}>{FIELDS.map(field => <option key={field} value={field} />)}</datalist>
          {draft.where.map((item, i) => <fieldset key={i}><legend>Condition {i + 1}</legend>
            <label>Event field <input list={`${formId}-fields`} className="om-input" required value={item.field} onChange={e => updateCondition(i, { field: e.target.value })} /></label>{' '}
            <label>Equals <select className="om-input" value={item.type} onChange={e => updateCondition(i, { type: e.target.value as Condition['type'] })}>
              <option value="text">Text</option><option value="number">Number</option><option value="true">True</option><option value="false">False</option>
            </select></label>{' '}
            {(item.type === 'number' || item.type === 'text') && <label>Value <input className="om-input" value={item.value} onChange={e => updateCondition(i, { value: e.target.value })} /></label>}{' '}
            <Button size="sm" variant="ghost" onClick={() => patch({ where: draft.where.filter((_, index) => index !== i) })}>Remove condition {i + 1}</Button>
          </fieldset>)}
          <Button size="sm" disabled={draft.where.length >= 10} onClick={() => patch({ where: [...draft.where, { field: '', type: 'text', value: '' }] })}>Add condition</Button>
        </>}
      </fieldset>
      <fieldset disabled={busy}><legend>Action requests</legend>
        <p className="om-hint">When the rule fires, the hub files these in Approvals. Matching standing approvals can cover eligible requests.</p>
        {draft.kind === 'event' && <p className="om-hint">Use <code>{'${event.resource.id}'}</code> as the app ID to request an action on the app named by the event.</p>}
        <datalist id={`${formId}-apps`}>{apps.data?.map(app => <option key={app.id} value={app.id}>{app.name}</option>)}</datalist>
        {draft.actions.map((item, i) => <fieldset key={i}><legend>Request {i + 1}</legend>
          <label>Action <select className="om-input" required value={item.type} onChange={e => updateAction(i, { type: e.target.value })}>
            <option value="" disabled>Choose an action</option>
            {Object.entries(REQUESTS).map(([type, label]) => <option key={type} value={type}>{label}</option>)}
          </select></label>{' '}
          <label>App ID <input className="om-input" list={`${formId}-apps`} required value={item.appId} maxLength={59} onChange={e => updateAction(i, { appId: e.target.value })} /></label>{' '}
          {draft.actions.length > 1 && <Button size="sm" variant="ghost" onClick={() => patch({ actions: draft.actions.filter((_, index) => index !== i) })}>Remove request {i + 1}</Button>}
        </fieldset>)}
        <Button size="sm" disabled={draft.actions.length >= 5} onClick={() => patch({ actions: [...draft.actions, blankAction()] })}>Add request</Button>
      </fieldset>
      <p className="om-hint">Saving leaves this revision off until you review a dry run and enable it.</p>
      {error && <p role="alert" className="om-tone-bad">{error}</p>}
    </form>
  </Dialog>;
}

export function RuleControls({ sdk, rule, id, edit, reload }: { sdk: OneMind; rule: Rule; id: string; edit(): void; reload(): Promise<void> }) {
  const { signOut } = useSignedIn();
  const [busy, setBusy] = useState(false);
  const [showDry, setShowDry] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [sample, setSample] = useState('');
  const [preview, setPreview] = useState<Preview>();
  const [error, setError] = useState('');
  const ruleId = encodeURIComponent(id);
  const close = () => { if (!busy) { setShowDry(false); setError(''); } };
  const job = async (run: () => Promise<void>) => {
    if (busy) return;
    setBusy(true); setError('');
    try { await run(); }
    catch (reason) { if (sessionLapsed(reason)) signOut(); else setError(problem(reason)); }
    finally { setBusy(false); }
  };
  const dryRun = () => job(async () => {
    setPreview(undefined);
    const body: DryRunBody = {};
    if (sample.trim() && object(rule.trigger).event) {
      let parsed: unknown;
      try { parsed = JSON.parse(sample); } catch { throw new Error('Enter the sample event as valid JSON.'); }
      body.sample_event = record(parsed);
    }
    const result = record(await sdk.call<unknown>({ method: 'POST', path: `/v1/automation/rules/${ruleId}/dry-run`, body }));
    if (result.rule_id !== id || typeof result.revision !== 'number' || result.revision !== rule.revision) {
      await reload();
      throw new Error('The rule changed. Review a dry run of its current revision.');
    }
    setPreview({ revision: result.revision, requests: records(result.would_request),
      skipped: records(result.skipped).length, truncated: result.truncated === true });
  });
  const toggle = (what: 'enable' | 'disable') => job(async () => {
    if (what === 'enable') {
      const latest = record(await sdk.call<unknown>({ method: 'GET', path: `/v1/automation/rules/${ruleId}` }));
      if (!preview || latest.id !== id || latest.revision !== preview.revision) {
        setPreview(undefined);
        await reload();
        throw new Error('The rule changed. Review a dry run of its current revision.');
      }
      await sdk.call<unknown>({ method: 'POST', path: `/v1/automation/rules/${ruleId}/enable`,
        body: { expected_revision: preview.revision } satisfies components['schemas']['RuleRevision'] });
    } else {
      await sdk.call<unknown>({ method: 'POST', path: `/v1/automation/rules/${ruleId}/disable` });
    }
    setShowDry(false);
    setPreview(undefined);
    await reload();
  });

  const remove = () => job(async () => {
    await sdk.call<unknown>({ method: 'DELETE', path: `/v1/automation/rules/${ruleId}` });
    setDeleting(false);
    await reload();
  });

  return <>
    <Button size="sm" disabled={busy} onClick={edit}>Edit {str(rule.name, id)}</Button>{' '}
    <Button size="sm" disabled={busy} onClick={() => { setError(''); setPreview(undefined); setShowDry(true); }}>Dry run</Button>{' '}
    <Button size="sm" variant="danger" disabled={busy} aria-label={`Delete ${str(rule.name, id)}`} onClick={() => { setError(''); setDeleting(true); }}>Delete rule</Button>{' '}
    {rule.enabled === true && <Button size="sm" busy={busy && !showDry} onClick={() => void toggle('disable')}>Disable rule</Button>}
    <p className="om-hint"><Link to="/settings/standing-approvals">Standing approvals</Link> recognize this rule as <code>automation:{id}</code>.</p>
    {error && !showDry && <p role="alert" className="om-tone-bad">{error}</p>}
    <Dialog open={deleting} role="alertdialog" title={`Delete ${str(rule.name, id)}?`} onClose={() => { if (!busy) { setDeleting(false); setError(''); } }} actions={<>
      <Button disabled={busy} onClick={() => { setDeleting(false); setError(''); }}>Keep rule</Button>
      <Button variant="danger" busy={busy} onClick={() => void remove()}>Delete rule</Button>
    </>}>
      <p>The rule stops for good and its schedule is removed. Past runs stay in the list. To pause it for a while, disable it instead.</p>
      {error && <p role="alert" className="om-tone-bad">{error}</p>}
    </Dialog>
    <Dialog open={showDry} title={`Dry run ${str(rule.name, id)}`} onClose={close} size="lg" actions={<>
      <Button disabled={busy} onClick={close}>Close</Button>
      <Button busy={busy} onClick={() => void dryRun()}>Run preview</Button>
      {rule.enabled !== true && preview && <Button variant="primary" disabled={busy} onClick={() => void toggle('enable')}>Enable rule</Button>}
    </>}>
      <p className="om-hint">This preview checks triggers, request parameters and approval policy without filing an action.</p>
      {Boolean(object(rule.trigger).event) && <details><summary>Optional sample event</summary>
        <label>Sample event JSON <textarea rows={5} value={sample} disabled={busy} onChange={e => { setSample(e.target.value); setPreview(undefined); }} /></label>
      </details>}
      {preview && <>
        <p role="status">{preview.requests.length} requests in preview · {preview.skipped} skipped
          {preview.truncated ? ' · Preview limit reached' : ''}</p>
        {!preview.requests.length && <p>No matching trigger was found in this preview.</p>}
        <ul>{preview.requests.map((request, index) => <li key={index}>
          {str(request.type)} · {str(object(request.params).app_id)} · {str(request.at)} · {' '}
          {request.verdict === 'auto_approved' ? 'Standing approval matches' : request.verdict === 'needs_approval' ? 'Needs approval' : str(request.verdict)}
          {typeof request.reason === 'string' && request.reason ? ` (${request.reason})` : ''}
        </li>)}</ul>
      </>}
      {error && <p role="alert" className="om-tone-bad">{error}</p>}
    </Dialog>
  </>;
}
