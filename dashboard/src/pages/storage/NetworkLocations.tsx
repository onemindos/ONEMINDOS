// SPDX-License-Identifier: Apache-2.0
// Network locations (item 303, #718): a share on another NAS, connected read-only. The owner types the host and the
// share; nothing here searches the network. An SMB sign-in is sealed in the browser before it is sent. Connecting only
// files a request, approved with the owner's passkey. The state shown is what the box answered, never a guess.
import { useEffect, useId, useRef, useState, type FormEvent } from 'react';
import { Link } from 'react-router';
import { OneMindError, type OneMind } from '@onemind/sdk';
import { Button, Card, StatusPill, sealValues, type SecretsPublicKey } from '@onemind/ui';
import { ApiError } from '../../api/types';
import { usePoll } from '../../lib/hooks';
import { viaSdk } from '../../lib/gateway';
import { uuidv4 } from '../../lib/uuid';
import { useSignedIn } from '../../session';
import { href } from '../../shell/routes';
import { record, records, str } from '../records';
import { Load } from '../parts';

type Protocol = 'smb' | 'nfs';
const PROTOCOLS: Record<Protocol, string> = { smb: 'SMB 3', nfs: 'NFS 4' };
const STATES: Record<string, { tone: 'ok' | 'bad' | 'warn' | 'neutral'; label: string }> = {
  connecting: { tone: 'neutral', label: 'Connecting' }, connected: { tone: 'ok', label: 'Connected' },
  lost: { tone: 'bad', label: 'Connection lost' }, unproven: { tone: 'warn', label: 'Not proven' },
  unknown: { tone: 'warn', label: 'Not known' }, uncertain: { tone: 'warn', label: 'Not confirmed' },
  disconnecting: { tone: 'neutral', label: 'Disconnecting' }, failed: { tone: 'bad', label: 'Did not connect' },
  disconnected: { tone: 'neutral', label: 'Disconnected' },
};

interface Location { id: string; generation: string; protocol: Protocol; host: string; share: string; state: string; message: string; canDisconnect: boolean; confirmedAt: string }
interface View { available: boolean; message: string; usable: Record<Protocol, string | undefined>; limits: string[]; locations: Location[] }

function protocolOf(v: unknown): Protocol {
  if (v !== 'smb' && v !== 'nfs') throw new Error('The hub returned an invalid network location.');
  return v;
}
function location(v: Record<string, unknown>): Location {
  const [id, generation, host, share, state] = [v.id, v.generation, v.host, v.share, v.state].map((x) => str(x, ''));
  if (!id || !generation || !host || !share || !STATES[state!] || v.access !== 'ro') throw new Error('The hub returned an invalid network location.');
  return { id, generation, host, share, state: state!, protocol: protocolOf(v.protocol), message: str(v.message, ''),
    canDisconnect: v.can_disconnect === true, confirmedAt: str(v.confirmed_at, '') };
}
function view(value: unknown): View {
  const v = record(value);
  const usable: View['usable'] = { smb: 'Not reported', nfs: 'Not reported' }; // undefined: it can be used
  for (const p of records(v.protocols)) usable[protocolOf(p.protocol)] = p.available === true ? undefined : str(p.message, 'Not available');
  return { available: v.available === true, message: str(v.message, ''), usable, locations: records(v.locations).map(location),
    limits: Array.isArray(v.limits) ? v.limits.filter((x): x is string => typeof x === 'string') : [] };
}
const place = (l: { protocol: Protocol; host: string; share: string }) => l.protocol === 'smb' ? `//${l.host}/${l.share}` : `${l.host}:${l.share}`;
const why = (e: unknown) => (e instanceof Error ? e.message : String(e));

/** The exact target on the approval card. The action names only a tag, because guests and agents read actions; the
 *  hub gives the names to the owner who asked, and refuses an approval of a target that was not read. */
export function NetworkLocationProposal({ client, action }: { client: OneMind; action: { id: string; plan_sha256?: string } }) {
  const res = usePoll(async () => record(await viaSdk(() => client.call<unknown>({
    method: 'GET', path: `/v1/storage/network/requests/${encodeURIComponent(action.id)}` }))), 0);
  if (res.error) return <p role="status">The exact NAS and share cannot be shown. Only the owner who asked can see them, until the request ends or the box restarts. Do not approve it; deny it and connect again.</p>;
  const v = res.data;
  if (v === undefined) return <p role="status">Reading the exact NAS and share.</p>;
  const [host, share] = [str(v.host, ''), str(v.share, '')];
  if (v.action_id !== action.id || !action.plan_sha256 || v.plan_sha256 !== action.plan_sha256 || !host || !share
    || (v.protocol !== 'smb' && v.protocol !== 'nfs') || v.access !== 'ro') return <p>This request is not valid. Deny it.</p>;
  return <>
    <p>Connect this box to one network share, read-only.</p>
    <dl className="om-facts">
      <div><dt>NAS</dt><dd>{host}</dd></div>
      <div><dt>Share</dt><dd>{share}</dd></div>
      <div><dt>Protocol</dt><dd>{PROTOCOLS[v.protocol]}</dd></div>
    </dl>
    <p>Approve only if this is exactly the NAS and the share you typed.</p>
  </>;
}

export function NetworkLocations({ client }: { client: OneMind }) {
  const { account, principal } = useSignedIn();
  const actor = account ?? principal;
  if (actor?.kind !== 'person' || actor.role !== 'owner') {
    return <Card as="article" title="Network locations"><p>Only an owner can see and connect network locations.</p></Card>;
  }
  return <OwnerLocations client={client} />;
}

function OwnerLocations({ client }: { client: OneMind }) {
  const read = usePoll(async () => view(await viaSdk(() => client.call<unknown>({ method: 'GET', path: '/v1/storage/network' }))), 30_000);
  const denied = [401, 403].includes(read.error?.status ?? 0);
  const res = denied ? { ...read, data: undefined } : read;
  const [confirming, setConfirming] = useState<string>();
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState('');
  useEffect(() => { if (denied) { setFailed(''); setConfirming(undefined); } }, [denied]); // these name a NAS
  const disconnect = async (l: Location) => {
    if (busy) return;
    setBusy(true); setFailed('');
    try {
      const now = location(record(await viaSdk(() => client.call<unknown>({
        method: 'POST', path: `/v1/storage/network/${encodeURIComponent(l.id)}/disconnect`, body: { generation: l.generation },
      }))));
      const same = now.id === l.id && now.generation === l.generation; // an answer about another connection proves nothing
      if (!same || now.state !== 'disconnected') setFailed(`The box did not confirm that ${place(l)} is disconnected. ${same ? now.message : ''}`);
    } catch (e) { if (!(e instanceof ApiError && [401, 403].includes(e.status))) setFailed(`Could not confirm the disconnect of ${place(l)}: ${why(e)} Check its state below before you try again.`); }
    finally { setConfirming(undefined); setBusy(false); void read.reload(); }
  };
  return <Card as="article" title="Network locations">
    <p>Connect a share from another NAS to this box. You type the NAS and the share. OneMind does not search your network.</p>
    {res.error && res.data !== undefined && <p role="status">Could not check the network locations. The states below are from the last check and may have changed.</p>}
    {failed && !denied && <p className="om-note om-tone-bad" role="status">{failed}</p>}
    {denied ? <p role="status">Only an owner can see and connect network locations.</p> : <Load res={res} what="Loading network locations">{(v) => <>
      {v.message && <p role="status">{v.message}</p>}
      {v.locations.length === 0 ? <p>No network location is connected.</p> : <ul>{v.locations.map((l) => {
        const s = res.error ? STATES.unknown! : STATES[l.state]!;
        return <li key={l.id}>
          <strong>{place(l)}</strong> · {PROTOCOLS[l.protocol]} · read-only <StatusPill tone={s.tone} label={s.label} />
          <p>{res.error ? 'The state is not known until the box answers again.' : l.message}</p>
          {l.state !== 'connected' && l.confirmedAt && <p>Last confirmed: {l.confirmedAt}</p>}
          {l.canDisconnect && (confirming === l.id
            ? <><Button variant="danger" busy={busy} onClick={() => void disconnect(l)}>Confirm disconnect {place(l)}</Button>{' '}
              <Button variant="ghost" onClick={() => setConfirming(undefined)}>Keep it</Button></>
            : <Button onClick={() => setConfirming(l.id)}>Disconnect {place(l)}</Button>)}
        </li>;
      })}</ul>}
      {/* Kept while a check fails: what was typed and its request key must survive a hub that does not answer. */}
      {v.available && <AddLocation client={client} usable={v.usable} />}
      {!v.available && !v.message && <>
        <ul>{(Object.keys(PROTOCOLS) as Protocol[]).map((protocol) =>
          <li key={protocol}>{PROTOCOLS[protocol]}: {v.usable[protocol] ?? 'Availability unknown'}</li>)}</ul>
        <p>To connect, wait until this box can verify the named NAS, then check network locations again.</p>
      </>}
      {v.limits.length > 0 && <><h3>What is not possible yet</h3><ul>{v.limits.map((x) => <li key={x}>{x}</li>)}</ul></>}
    </>}</Load>}
    <Button onClick={() => void read.reload()}>Check network locations</Button>
  </Card>;
}

function AddLocation({ client, usable }: { client: OneMind; usable: View['usable'] }) {
  const id = useId();
  const [protocol, setProtocol] = useState<Protocol>(usable.smb === undefined ? 'smb' : 'nfs');
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState('');
  const [filed, setFiled] = useState('');
  const attempt = useRef(uuidv4()); // one key per filled-in form: pressing again after a lost answer files nothing twice
  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form); // read once, so what is sealed and what is sent belong together
    const field = (name: string) => String(data.get(name) ?? '');
    if (busy || usable[protocol] !== undefined) return;
    void (async () => {
      let sent = false;
      setBusy(true); setFailed(''); setFiled('');
      try {
        const target = { protocol, host: field('host').trim(), share: field('share').trim() };
        const sealed = protocol === 'smb'
          ? await sealValues(await client.call<SecretsPublicKey>({ method: 'GET', path: '/v1/secrets/public-key' }),
            'storage:network', { smb: { user: field('user').trim(), password: field('password') } })
          : undefined;
        sent = true;
        const action = record(await client.call<unknown>({
          method: 'POST', path: '/v1/storage/network', body: { ...target, ...(sealed ? { sealed } : {}) }, headers: { 'Idempotency-Key': attempt.current },
        }));
        const actionId = str(action.id, '');
        if (!actionId) throw new Error('The hub returned an invalid request.');
        form.reset(); attempt.current = uuidv4(); setFiled(actionId);
      } catch (e) {
        const answered = e instanceof OneMindError && e.status > 0;
        if (e instanceof OneMindError && e.reason === 'request_over') attempt.current = uuidv4(); // the next press asks anew
        setFailed(!sent ? `Nothing was asked: ${why(e)}` : answered ? why(e) : 'The hub did not confirm the request. Press the button again: the same request is never filed twice.');
      } finally { setBusy(false); }
    })();
  };
  return <section aria-label="Add network location">
    <h3>Add network location</h3>
    {filed && <p role="status">Nothing is connected yet. <Link to={href.approval(filed)}>Review and approve the request</Link> with your passkey.</p>}
    {failed && <p className="om-note om-tone-bad" role="status">{failed}</p>}
    <form className="dash-form" autoComplete="off" onSubmit={submit} onChange={() => { attempt.current = uuidv4(); }}>
      <label htmlFor={`${id}-protocol`}>Protocol</label>
      <select id={`${id}-protocol`} value={protocol} onChange={(e) => setProtocol(protocolOf(e.target.value))}>
        {(['smb', 'nfs'] as const).map((p) => <option key={p} value={p} disabled={usable[p] !== undefined}>{PROTOCOLS[p]}</option>)}
      </select>
      {(['smb', 'nfs'] as const).map((p) => usable[p] !== undefined && <p key={p}>{PROTOCOLS[p]}: {usable[p]}</p>)}
      <label htmlFor={`${id}-host`}>NAS name or IPv4 address</label>
      <input id={`${id}-host`} name="host" required maxLength={254} autoCapitalize="none" spellCheck={false} />
      <label htmlFor={`${id}-share`}>{protocol === 'smb' ? 'Share name' : 'Export path'}</label>
      <input id={`${id}-share`} name="share" required maxLength={1024} autoCapitalize="none" spellCheck={false} placeholder={protocol === 'smb' ? 'Photos' : '/export/photos'} />
      {protocol === 'smb' && <>
        <label htmlFor={`${id}-user`}>NAS user name</label>
        <input id={`${id}-user`} name="user" required maxLength={129} autoComplete="off" autoCapitalize="none" spellCheck={false} />
        <label htmlFor={`${id}-password`}>NAS password</label>
        <input id={`${id}-password`} name="password" type="password" required maxLength={256} autoComplete="new-password" />
      </>}
      <Button type="submit" busy={busy}>Ask to connect read-only</Button>
    </form>
  </section>;
}
