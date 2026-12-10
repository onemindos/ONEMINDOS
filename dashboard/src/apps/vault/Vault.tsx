// SPDX-License-Identifier: Apache-2.0
import { useEffect, useState, type FormEvent } from 'react';
import { Link } from 'react-router';
import { nextCursor, type components, type OneMind } from '@onemind/sdk';
import { Button, Card, PageHeader, sealValues, type SecretsPublicKey } from '@onemind/ui';
import { ApiError } from '../../api/types';
import { useGateway, viaSdk } from '../../lib/gateway';
import { usePoll } from '../../lib/hooks';
import { uuidv4 } from '../../lib/uuid';
import { useSignedIn } from '../../session';
import { href } from '../../shell/routes';
import { OfferLegalSpace } from '../../pages/spaces/LegalRenewals';

type Credential = components['schemas']['VaultCredential'];
type Change = components['schemas']['CredentialChange'];
type Action = components['schemas']['Action'];

export function Vault() {
  const { token, principal, mock, person } = useSignedIn();
  const client = useGateway(token);
  return <div className="dash-stack">
    <PageHeader title="Vault" actions={!mock && principal?.kind === 'person' && principal.role === 'owner' && <OfferLegalSpace />} />
    {mock ? <p>Connect to a hub to open Vault.</p> : principal?.role !== 'owner'
      ? <p role="status">Only an owner can open Vault.</p>
      : <Credentials key={person} client={client} />}
  </div>;
}

function Credentials({ client }: { client: OneMind }) {
  const [cursor, setCursor] = useState('');
  const [target, setTarget] = useState<{ credential?: Credential; key: string }>();
  const [actionId, setActionId] = useState('');
  const list = usePoll(async () => {
    const query = cursor ? `?cursor=${encodeURIComponent(cursor)}` : '';
    const result = await viaSdk(() => client.callWithHeaders<Credential[]>({ method: 'GET', path: '/v1/vault/credentials' + query }));
    return { rows: result.body, cursor, next: nextCursor(result.headers) };
  }, 10_000);
  const reload = list.reload;
  useEffect(() => { void reload(); }, [cursor, reload]);
  const page = list.data?.cursor === cursor ? list.data : undefined;
  const edit = (credential?: Credential) => { setTarget({ credential, key: uuidv4() }); setActionId(''); };
  return <Card title="Credentials">
    <p>Values are sealed on entry. An owner verifies and approves each change.</p>
    <Button type="button" onClick={() => edit()}>Add credential</Button>
    {target && <CredentialEditor key={target.key} client={client} target={target} close={() => setTarget(undefined)}
      filed={(action) => { setTarget(undefined); setActionId(action.id); }} />}
    {actionId && <p role="status">Request filed. <Link to={href.approval(actionId)}>Review in Approvals</Link></p>}
    {list.error ? <p role="alert">Vault could not load credentials.</p>
      : !page ? <p role="status">Loading credentials…</p>
        : page.rows.length === 0 ? <p>No credentials saved.</p>
          : <ul>{page.rows.map((entry) => <li key={entry.name}>
            <strong>{entry.name}</strong> · Version {entry.version} · {new Date(entry.updated_at).toLocaleString()}
            {' '}<Button type="button" aria-label={`Rotate ${entry.name}`} onClick={() => edit(entry)}>Rotate</Button>
          </li>)}</ul>}
    {page?.next && <Button type="button" onClick={() => setCursor(page.next ?? '')}>Next page</Button>}
    {cursor && <Button type="button" onClick={() => setCursor('')}>First page</Button>}
  </Card>;
}

function CredentialEditor({ client, target, close, filed }: {
  client: OneMind; target: { credential?: Credential; key: string }; close: () => void; filed: (action: Action) => void;
}) {
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState('');
  const entry = target.credential;
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const form = event.currentTarget;
    const fields = new FormData(form);
    const name = entry?.name ?? String(fields.get('name') ?? '');
    const value = String(fields.get('value') ?? '');
    fields.delete('value');
    const input = form.elements.namedItem('value');
    if (input instanceof HTMLInputElement) input.value = '';
    setBusy(true);
    setProblem('');
    try {
      const key = await viaSdk(() => client.call<SecretsPublicKey>({ method: 'GET', path: '/v1/secrets/public-key' }));
      let sealed: Change['sealed'];
      try {
        sealed = await sealValues(key, `@vault/${name}`, { credential: { value } });
      } catch {
        throw new Error('This browser could not seal the credential. Use onemind-secrets vault-seal.');
      }
      const body: Change = { name, expected_version: entry?.version ?? 0, sealed };
      const action = await viaSdk(() => client.call<Action>({ method: 'POST', path: '/v1/vault/credentials', body,
        headers: { 'Idempotency-Key': target.key } }));
      filed(action);
    } catch (error) {
      setProblem(error instanceof ApiError || error instanceof Error ? error.message : 'The credential request failed.');
    } finally {
      setBusy(false);
    }
  }
  return <form className="dash-form" onSubmit={(event) => void submit(event)}>
    {entry ? <p>Rotate {entry.name} from version {entry.version}.</p> :
      <label>Name <input name="name" pattern="[a-z][a-z0-9_\\-]{0,63}" maxLength={64} autoComplete="off" required /></label>}
    <label>New value <input name="value" type="password" minLength={4} maxLength={8192} autoComplete="new-password" required /></label>
    <div className="dash-actions">
      <Button type="submit" disabled={busy}>Request {entry ? 'rotation' : 'addition'}</Button>
      <Button type="button" disabled={busy} onClick={close}>Cancel</Button>
    </div>
    {problem && <p role="alert">{problem}</p>}
  </form>;
}
