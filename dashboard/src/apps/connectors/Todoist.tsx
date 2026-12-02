// SPDX-License-Identifier: Apache-2.0
import { useId, type FormEvent } from 'react';
import { Link } from 'react-router';
import { uuid4, type components } from '@onemind/sdk';
import { Button, Card, PageHeader, sealValues } from '@onemind/ui';
import { viaSdk } from '../../lib/gateway';
import { usePoll } from '../../lib/hooks';
import { Load, useBusy, useRun } from '../../pages/parts';
import { useSignedIn } from '../../session';
import { useBuiltinClient } from '../registry';

type ConnectorStatus = components['schemas']['ConnectorStatus'];

export function TodoistConnect() {
  const { account, principal, api } = useSignedIn();
  const actor = account ?? principal;
  const owner = actor?.kind === 'person' && actor.role === 'owner';
  const client = useBuiltinClient();
  const status = usePoll(() => owner ? viaSdk(() => client.call<ConnectorStatus>({
    method: 'GET', path: '/v1/connectors/todoist',
  })) : Promise.resolve(undefined), 0);
  const run = useRun();
  const [busy, withBusy] = useBusy();
  const id = useId();
  const start = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = event.currentTarget;
    const key = String(new FormData(form).get('key') ?? '').trim();
    form.reset();
    if (!owner || !key || busy) return;
    void withBusy(async () => {
      await run(async () => {
        if (!api.secretsPublicKey) throw new Error('The gateway does not provide a sealing key.');
        const sealed = await sealValues(await api.secretsPublicKey(), 'connector:todoist', { connector: { api_key: key } });
        return viaSdk(() => client.call<ConnectorStatus>({
          method: 'POST', path: '/v1/connectors/todoist/start', body: { sealed }, headers: { 'Idempotency-Key': uuid4() },
        }));
      }, 'Could not connect Todoist');
      await status.reload();
    });
  };
  const sync = () => void withBusy(async () => {
    await run(() => viaSdk(() => client.call<ConnectorStatus>({
      method: 'POST', path: '/v1/connectors/todoist/sync', headers: { 'Idempotency-Key': uuid4() },
    })), 'Could not sync Todoist');
    await status.reload();
  });

  return <div className="dash-stack">
    <PageHeader title="Connect Todoist" />
    {owner ? <>
      <Card title="Todoist API key" as="section">
        <form className="dash-form" onSubmit={start}>
          <label htmlFor={id}>API key</label>
          <input id={id} name="key" type="password" autoComplete="off" required maxLength={4096} className="om-input" />
          <Button type="submit" busy={busy}>Test connection and import</Button>
        </form>
        <p>OneMind imports active tasks and keeps an offline copy in your Files.</p>
      </Card>
      <Load res={status} what="Todoist connection">{(value) => value?.connected ? <Card title="Connected" as="section">
        <Button onClick={sync} busy={busy}>Sync now</Button>
        {value.last && <p>{value.last.created} new tasks. Copy in <Link to="/files">Files</Link> · {value.last.snapshot_path}</p>}
        {value.move_offer && <p><Link to="/work">Continue in OneMind Projects</Link></p>}
      </Card> : <p>Connect your Todoist account to start.</p>}</Load>
    </> : <p>An owner can connect external accounts.</p>}
  </div>;
}
