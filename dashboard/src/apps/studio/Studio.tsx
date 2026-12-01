// SPDX-License-Identifier: Apache-2.0
import { useId, useState, type FormEvent } from 'react';
import type { components } from '@onemind/sdk';
import { Button, Card, PageHeader } from '@onemind/ui';
import { Link } from 'react-router';
import { viaSdk } from '../../lib/gateway';
import { usePoll } from '../../lib/hooks';
import { Load, useBusy, useRun } from '../../pages/parts';
import { useSignedIn } from '../../session';
import { href } from '../../shell/routes';
import { useBuiltinClient } from '../registry';

type Template = components['schemas']['StudioTemplate'];
type Templates = components['schemas']['StudioTemplates'];
type PlanBody = components['schemas']['StudioPlanBody'];
type Plan = components['schemas']['CustomPlanResult'];

export function Studio() {
  const client = useBuiltinClient();
  const list = usePoll(() => viaSdk(() => client.call<Templates>({
    method: 'GET', path: '/v1/studio/templates',
  })), 0);
  const { account, principal } = useSignedIn();
  const person = account ?? principal;
  const owner = person?.kind === 'person' && person.role === 'owner';
  const [plan, setPlan] = useState<Plan>();
  const [busy, withBusy] = useBusy();
  const run = useRun();
  const id = useId();
  const submit = (event: FormEvent<HTMLFormElement>, template: Template) => {
    event.preventDefault();
    if (!owner || busy) return;
    const form = new FormData(event.currentTarget);
    const body: PlanBody = { template: template.id, app_id: String(form.get('app_id')), name: String(form.get('name')) };
    setPlan(undefined);
    void withBusy(async () => setPlan(await run(() => viaSdk(() => client.call<Plan>({
      method: 'POST', path: '/v1/studio/plan', body,
    })), 'Could not prepare Studio app')));
  };

  return <div className="dash-stack">
    <PageHeader title="Studio" />
    <Load res={list} what="Studio templates">{({ templates }) => <>
      {templates.map((template) => <Card key={template.id} title={template.name} as="section">
        <p>{template.description}</p>
        <p><code style={{ overflowWrap: 'anywhere' }}>{template.image}</code></p>
        {owner && <form className="dash-form" onSubmit={(event) => submit(event, template)}>
          <label htmlFor={`${id}-${template.id}-app`}>App ID</label>
          <input id={`${id}-${template.id}-app`} className="om-input" name="app_id" required maxLength={59}
            pattern="[a-z](?:[a-z0-9\-]{0,57}[a-z0-9])?" />
          <label htmlFor={`${id}-${template.id}-name`}>App name</label>
          <input id={`${id}-${template.id}-name`} className="om-input" name="name" required maxLength={80} />
          <div><Button type="submit" busy={busy}>Check template</Button></div>
        </form>}
      </Card>)}
    </>}</Load>
    {!owner && <p role="note">An owner can prepare the app and approve installation.</p>}
    {plan && <Card title={plan.verdict === 'ready' ? 'Revision ready for approval' : 'Template checks failed'} as="section">
      {plan.revision != null && <p>Revision {plan.revision}. Scan result {plan.scan?.result ?? 'unavailable'}.</p>}
      {plan.problems.length > 0 && <ul>{plan.problems.map((problem) => <li key={problem}>{problem}</li>)}</ul>}
      {plan.verdict === 'ready' && plan.app_id
        ? <Link to={plan.action_type === 'app.update' ? href.manage(plan.app_id) : href.app(plan.app_id)}>
          {plan.action_type === 'app.update' ? 'Request an update' : 'Request installation'}
        </Link>
        : null}
    </Card>}
    {owner && <Link to="/custom">Browse custom app revisions</Link>}
  </div>;
}
