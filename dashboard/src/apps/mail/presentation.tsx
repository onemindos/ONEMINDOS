// SPDX-License-Identifier: Apache-2.0
import { useId, useRef, useState, type FormEvent } from 'react';
import { useNavigate } from 'react-router';
import { uuid4, type components, type operations } from '@onemind/sdk';
import { Button, Card, sealValues, type SecretsPublicKey } from '@onemind/ui';
import { viaSdk } from '../../lib/gateway';
import { usePoll } from '../../lib/hooks';
import { Load, useBusy, useRun } from '../../pages/parts';
import { href } from '../../shell/routes';
import { BuiltinRecordList, type BuiltinRecordPresentation } from '../BuiltinAppScreen';
import { previewLine } from '../preview';
import { useBuiltinClient, type BuiltinApp, type BuiltinRecord } from '../registry';

type Account = components['schemas']['AccountSummary'];
type MailRequest = operations['mail.request']['requestBody']['content']['application/json'];
type Action = components['schemas']['Action'];
const text = (data: FormData, key: string) => String(data.get(key) ?? '');

function Mailbox({ app }: { app: BuiltinApp }) {
  const client = useBuiltinClient();
  const accounts = usePoll(() => viaSdk(() => client.call<Account[]>({ method: 'GET', path: '/v1/mail/accounts' })), 15_000);
  const run = useRun();
  const [busy, withBusy] = useBusy();
  const [synced, setSynced] = useState('');
  const [inboxVersion, refreshInbox] = useState(0);
  const sync = (account: Account) => void withBusy(async () => {
    setSynced('');
    const result = await run(() => viaSdk(() => client.call<components['schemas']['MailSync']>({
      method: 'POST', path: '/v1/mail/sync', body: { account_id: account.account_id }, headers: { 'Idempotency-Key': uuid4() },
    })), 'Could not sync this mailbox');
    refreshInbox((version) => version + 1);
    if (result) setSynced(`New messages copied: ${result.imported}. Over the 256 KiB limit: ${result.skipped_large}.`);
  });
  return <>
    <Load res={accounts} what="Mail accounts">{(rows) => <>
      {!rows.length && <p role="status">Mail is not set up yet. Add an IMAP and SMTP account.</p>}
      <MailForm />
      {!!rows.length && <>
        <Card title="Accounts">
          {rows.map((account) => <div key={account.account_id} className="dash-row">
            <span>{account.address}</span>
            <Button busy={busy} onClick={() => sync(account)}>Sync inbox</Button>
          </div>)}
          {synced && <p role="status">{synced}</p>}
        </Card>
        <MailForm accounts={rows} />
      </>}
    </>}</Load>
    <BuiltinRecordList key={inboxVersion} app={app} label="message" presentation={inbox} />
  </>;
}

function MailForm({ accounts }: { accounts?: Account[] }) {
  const id = useId();
  const run = useRun();
  const client = useBuiltinClient();
  const navigate = useNavigate();
  const [busy, withBusy] = useBusy();
  const attempt = useRef(uuid4());
  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    void withBusy(async () => {
      const action = await run(async () => {
        let body: MailRequest;
        if (accounts) {
          body = {
            change: 'send', account_id: text(data, 'account'), to: text(data, 'recipient'),
            subject: text(data, 'subject'), body: text(data, 'body'),
          };
        } else {
          const pk = await viaSdk(() => client.call<SecretsPublicKey>({ method: 'GET', path: '/v1/secrets/public-key' }));
          const sealed = await sealValues(pk, 'mail', { mail: { password: text(data, 'password') } });
          body = {
            change: 'setup', sealed,
            account: { address: text(data, 'address'), imap_host: text(data, 'imap'), smtp_host: text(data, 'smtp') },
          };
        }
        return viaSdk(() => client.call<Action>({
          method: 'POST', path: '/v1/mail/requests', body, headers: { 'Idempotency-Key': attempt.current },
        }));
      }, 'Could not request Mail approval');
      if (action) navigate(href.approval(action.id));
    });
  };
  return <Card title={accounts ? 'Compose' : 'Add or update an account'}>
    <form className="dash-form" onSubmit={submit} onChange={() => { attempt.current = uuid4(); }}>
      {accounts ? <>
        <label htmlFor={id}>From</label>
        <select className="om-input" name="account" id={id}>
          {accounts.map((row) => <option key={row.account_id} value={row.account_id}>{row.address}</option>)}
        </select>
        <label htmlFor={`${id}-to`}>To</label><input className="om-input" name="recipient" id={`${id}-to`} type="email" required />
        <label htmlFor={`${id}-subject`}>Subject</label><input className="om-input" name="subject" id={`${id}-subject`} maxLength={200} />
        <label htmlFor={`${id}-body`}>Message</label><textarea className="om-input" name="body" id={`${id}-body`} maxLength={16000} required />
      </> : <>
        <label htmlFor={id}>Email address</label><input className="om-input" name="address" id={id} type="email" required />
        <label htmlFor={`${id}-imap`}>IMAP host (TLS on port 993)</label><input className="om-input" name="imap" id={`${id}-imap`} required />
        <label htmlFor={`${id}-smtp`}>SMTP host (TLS on port 465)</label><input className="om-input" name="smtp" id={`${id}-smtp`} required />
        <label htmlFor={`${id}-password`}>Mail password or app password</label>
        <input className="om-input" name="password" id={`${id}-password`} type="password" autoComplete="new-password" maxLength={1024} required />
      </>}
      <Button type="submit" busy={busy}>{accounts ? 'Request send' : 'Request account setup'}</Button>
    </form>
  </Card>;
}

function MessageBody({ record }: { record: BuiltinRecord }) {
  const client = useBuiltinClient();
  const run = useRun();
  const navigate = useNavigate();
  const [busy, withBusy] = useBusy();
  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const body: MailRequest = {
      change: 'share', record_id: record.id, version: record.version,
      agent_id: text(data, 'agent'), allow: text(data, 'access') === 'grant',
    };
    void withBusy(async () => {
      const action = await run(() => viaSdk(() => client.call<Action>({
        method: 'POST', path: '/v1/mail/requests', body, headers: { 'Idempotency-Key': uuid4() },
      })), 'Could not request Mail access change');
      if (action) navigate(href.approval(action.id));
    });
  };
  return <>
    <p style={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>{record.body}</p>
    <details>
      <summary>Agent access</summary>
      <p>{record.shared_agents?.length ? record.shared_agents.join(', ') : 'Only you can read this message.'}</p>
      <form className="dash-form" onSubmit={submit}>
        <label>Agent ID<input className="om-input" name="agent" placeholder="agent:name" pattern="agent:[A-Za-z0-9_-]+" required /></label>
        <label>Access<select className="om-input" name="access"><option value="grant">Allow this agent to read</option><option value="revoke">Revoke access</option></select></label>
        <Button type="submit" busy={busy}>Request access change</Button>
      </form>
    </details>
  </>;
}

export function MailProposal({ actionId }: { actionId: string }) {
  const client = useBuiltinClient();
  const proposal = usePoll(() => viaSdk(() => client.call<components['schemas']['MailPreview']>({
    method: 'GET', path: `/v1/mail/requests/${encodeURIComponent(actionId)}`,
  })), 0);
  return <Load res={proposal} what="Mail proposal">{({ account, message, share, title }) => share ? <>
    <p>{share.allow ? 'Allow' : 'Revoke'} {share.agent_id} access to this message.</p>
    <p>{title}</p>
  </> : message && account ? <>
    <p>From {account.address} to {message.to}</p>
    <p>{message.subject || '(No subject)'}</p>
    <p style={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>{message.body}</p>
  </> : account ? <>
    <p>Connect {account.address} to the IMAP and SMTP servers below. The box will save the credential in Vault.</p>
    <p>IMAP {account.imap_host} · SMTP {account.smtp_host}</p>
  </> : null}</Load>;
}

const inbox: BuiltinRecordPresentation = {
  subtitle: (record) => previewLine(record.body),
  empty: { icon: 'bell', title: 'Your inbox is empty',
    hint: 'Choose Sync inbox on an account above to copy new messages onto this box. Nothing is sent or fetched until you ask.',
    action: '' },
};

export default { label: 'message', readOnly: true, List: Mailbox, Body: MessageBody, ...inbox } satisfies BuiltinRecordPresentation;
