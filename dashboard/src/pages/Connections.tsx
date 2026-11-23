// SPDX-License-Identifier: Apache-2.0
// Settings → Accounts & connections (#775): a person's own API-key connections, through @onemind/sdk.
// A key is sealed in this browser to the box key (GET /v1/secrets/public-key) before it is sent, is
// stored encrypted and is never shown again. States come from the gateway: live (a check worked in the
// last day), stale, needs sign-in (the provider refused the key). Agents cannot see or add these.
import { useMemo, useState, type FormEvent } from 'react';
import { OneMind, OneMindError, type components } from '@onemind/sdk';
import { Button, Card, StatusPill, sealConnectionKey, type SecretsPublicKey } from '@onemind/ui';
import { ApiError } from '../api/types';
import { usePoll } from '../lib/hooks';
import { uuidv4 } from '../lib/uuid';
import { useSignedIn } from '../session';
import { Load, useRun } from './parts';

type Connection = components['schemas']['Connection'];
type Listing = components['schemas']['Connections'];

const STATE = {
  live: { tone: 'ok', label: 'Live' },
  stale: { tone: 'warn', label: 'Stale' },
  'needs-sign-in': { tone: 'bad', label: 'Needs sign-in' },
} as const;

/** Plain words for the gateway's last_error codes (connections/service.py). */
export function errorWords(code: string | null): string | null {
  if (!code) return null;
  if (code === 'unreachable') return 'The provider could not be reached at the last check.';
  if (code === 'key_refused') return 'The provider refused this key. Disconnect it and connect a new key.';
  if (code.startsWith('provider_status_')) return `The provider answered with an error (${code.slice('provider_status_'.length)}).`;
  return 'The last check did not work.';
}

const NO_X25519 = 'This browser cannot seal keys (it lacks X25519 in WebCrypto). Nothing was sent.';

async function call<T>(client: OneMind, method: 'GET' | 'POST' | 'DELETE', path: string, body?: unknown, headers?: Record<string, string>): Promise<T> {
  try { return await client.call<T>({ method, path, body, headers }); }
  catch (e) {
    if (e instanceof OneMindError) throw new ApiError(e.status, e.status === 401 ? 'unauthenticated' : e.status === 403 ? 'permission_denied' : e.status === 404 ? 'not_found' : 'conflict', e.message, e.reason);
    throw e;
  }
}

const when = (iso: string | null) => (iso ? new Date(iso).toLocaleString() : 'never');

export function Connections() {
  const { token, person, mock } = useSignedIn();
  return mock
    ? <p role="status">Connect to a real hub to manage your accounts. Demo mode has no connections.</p>
    : <LiveConnections key={person} token={token} />;
}

function LiveConnections({ token }: { token: string }) {
  const { principal } = useSignedIn();
  const run = useRun();
  const client = useMemo(() => new OneMind({ baseUrl: window.location.origin, token, retries: 1 }), [token]);
  const listing = usePoll(() => call<Listing>(client, 'GET', '/v1/connections'), 60_000);
  const [provider, setProvider] = useState('');
  const [label, setLabel] = useState('');
  const [key, setKey] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  const mayConnect = !principal || principal.role === 'owner' || principal.role === 'adult';

  const connect = async (e: FormEvent, providers: Listing['providers']) => {
    e.preventDefault();
    const chosen = provider || providers[0]?.id;
    if (!chosen || key.length < 8) { setError('Paste the whole key (at least 8 characters).'); return; }
    setBusy(true);
    setError(undefined);
    try {
      const pk = await call<SecretsPublicKey>(client, 'GET', '/v1/secrets/public-key');
      let sealed;
      try { sealed = await sealConnectionKey(pk, chosen, key); } catch { throw new Error(NO_X25519); }
      await call<Connection>(client, 'POST', '/v1/connections', { provider: chosen, ...(label.trim() ? { label: label.trim() } : {}), sealed }, { 'Idempotency-Key': uuidv4() });
      setKey('');
      setLabel('');
      await listing.reload();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };
  const check = async (c: Connection) => { await run(() => call(client, 'POST', `/v1/connections/${c.id}/check`), 'Could not check the connection'); await listing.reload(); };
  const disconnect = async (c: Connection) => { await run(() => call(client, 'DELETE', `/v1/connections/${c.id}`), 'Could not disconnect'); await listing.reload(); };

  return (
    <div className="dash-stack">
      <p className="om-hint">Your own accounts on outside services. A key you add is sealed in this browser, stored encrypted and never shown again. Agents cannot see or add your connections.</p>
      <Load res={listing} what="Loading your connections">{(l) => <>
        <Card title="Your connections" level={2}>
          {l.connections.length === 0 ? <p className="om-hint">No connections yet.</p> : (
            <ul className="dash-list" aria-label="Your connections">
              {l.connections.map((c) => (
                <li key={c.id}>
                  <strong>{c.label}</strong> <span className="om-hint">{c.provider_name}</span>{' '}
                  <StatusPill tone={STATE[c.state].tone} label={STATE[c.state].label} detail={`last sync ${when(c.last_sync_at)}`} />
                  {errorWords(c.last_error) && <p className="om-hint">{errorWords(c.last_error)}</p>}
                  <Button size="sm" onClick={() => void check(c)}>Check now</Button>{' '}
                  <Button size="sm" variant="danger" onClick={() => void disconnect(c)} aria-label={`Disconnect ${c.label}`}>Disconnect</Button>
                </li>
              ))}
            </ul>
          )}
        </Card>
        <Card title="Connect an account" level={2}>
          {!mayConnect ? <p className="om-note" role="status">Only an owner or adult can connect accounts.</p> : (
            <form className="dash-form" aria-label="Connect an account" onSubmit={(e) => void connect(e, l.providers)}>
              <label htmlFor="con-provider">Service</label>
              <select id="con-provider" value={provider || l.providers[0]?.id || ''} onChange={(e) => setProvider(e.target.value)}>
                {l.providers.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
              </select>
              <label htmlFor="con-label">Name (optional)</label>
              <input id="con-label" value={label} maxLength={80} onChange={(e) => setLabel(e.target.value)} />
              <label htmlFor="con-key">API key</label>
              <input id="con-key" type="password" autoComplete="off" spellCheck={false} value={key} onChange={(e) => setKey(e.target.value)} />
              {error && <p className="om-note om-tone-bad" role="alert">{error}</p>}
              <Button type="submit" variant="primary" busy={busy}>Connect</Button>
            </form>
          )}
        </Card>
      </>}</Load>
    </div>
  );
}
