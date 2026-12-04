// SPDX-License-Identifier: Apache-2.0
// Phones on the Nodes screen (#1661, G8): your joined phones as light nodes, from GET /v1/phone-nodes, and the
// sensors each one lends right now. "Ask for a sensor" is POST /v1/phone-nodes/{id}/sensor-requests. It only ASKS:
// nothing is used until the phone's person allows it on the phone, and an allowed sensor is lent for five minutes.
import { useState } from 'react';
import type { components } from '@onemind/sdk';
import { Button, Card, StatusPill, Table } from '@onemind/ui';
import { ApiError } from '../api/types';
import { useGateway, viaSdk } from '../lib/gateway';
import { usePoll } from '../lib/hooks';
import { formatAgo, secondsSince } from '../lib/time';
import { uuidv4 } from '../lib/uuid';
import { useSignedIn } from '../session';
import { Load } from './parts';

type Phone = components['schemas']['PhoneNode'];
type Sensor = components['schemas']['SensorAsk']['sensor'];
type Asked = components['schemas']['SensorRequest'];

const TONE: Record<Phone['status'], 'ok' | 'warn' | 'bad'> = { online: 'ok', stale: 'warn', offline: 'bad' };

function askError(e: unknown): string {
  if (e instanceof ApiError) {
    if (e.status === 409) return 'This phone is not lending that sensor right now, or it already has too many requests waiting.';
    if (e.status === 404) return 'That phone is no longer joined.';
    if (e.status === 403) return 'Only the owner of the phone can ask it for a sensor.';
    if (e.code === 'network') return 'The box did not answer. Nothing was asked; try again.';
    return e.message;
  }
  return e instanceof Error ? e.message : String(e);
}

export function PhonesCard() {
  const { token, mock } = useSignedIn();
  if (mock) return null;
  return <LivePhones token={token} />;
}

function LivePhones({ token }: { token: string }) {
  const sdk = useGateway(token);
  const phones = usePoll(() => viaSdk(() => sdk.call<Phone[]>({ method: 'GET', path: '/v1/phone-nodes' })), 30_000);
  const [asking, setAsking] = useState<{ phone: string; sensor: Sensor }>();
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ tone: 'ok' | 'bad'; text: string }>();
  const now = Date.now();

  const ask = async (p: Phone) => {
    if (!asking || !reason.trim()) return;
    setBusy(true);
    setMsg(undefined);
    try {
      const r = await viaSdk(() => sdk.call<Asked>({ method: 'POST', path: `/v1/phone-nodes/${encodeURIComponent(p.id)}/sensor-requests`, retry: true,
        headers: { 'Idempotency-Key': uuidv4() }, body: { sensor: asking.sensor, reason: reason.trim() } }));
      setMsg({ tone: 'ok', text: `Asked ${p.label} for its ${r.sensor}. Nothing is used until its person allows it on the phone.` });
      setAsking(undefined);
      setReason('');
    } catch (e) {
      setMsg({ tone: 'bad', text: askError(e) });
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card title="Phones" subtitle="Phones joined to this box. A phone lends a sensor only while its person allows it.">
      {msg && <p className={`om-note om-tone-${msg.tone}`} role={msg.tone === 'bad' ? 'alert' : 'status'}>{msg.text}</p>}
      <Load res={phones} what="Loading your phones">
        {(list) => list.length === 0
          ? <p className="om-hint">No phone has joined this box yet. Open the phone app and join it from there.</p>
          : <Table caption="Phones" hideCaption rows={list} rowKey={(p) => p.id} columns={[
            { key: 'phone', header: 'Phone', render: (p) => <span className="dash-actions"><span>{p.label}</span><StatusPill tone={TONE[p.status]} label={p.status} /></span> },
            { key: 'seen', header: 'Last seen', secondary: true, render: (p) => formatAgo(secondsSince(p.last_seen, now)) },
            { key: 'bat', header: 'Battery', secondary: true, render: (p) => (p.battery_pct === null ? 'unknown' : `${p.battery_pct}%${p.charging ? ' (charging)' : ''}`) },
            { key: 'net', header: 'Network', secondary: true, render: (p) => p.network },
            { key: 'lend', header: 'Sensors', render: (p) => p.lends.length === 0 ? 'None lent' : (
              <span className="dash-actions">{p.lends.map((s) => (
                <Button key={s} size="sm" variant="ghost" disabled={busy || p.status === 'offline'} aria-label={`Ask ${p.label} for ${s}`}
                  onClick={() => { setMsg(undefined); setAsking({ phone: p.id, sensor: s }); setReason(''); }}>Ask for {s}</Button>))}
              </span>) },
            { key: 'form', header: 'Ask', render: (p) => asking?.phone !== p.id ? null : (
              <form className="dash-actions" aria-label={`Ask ${p.label} for ${asking.sensor}`} onSubmit={(e) => { e.preventDefault(); void ask(p); }}>
                <label>Why, in a sentence the phone's person will read
                  <input className="om-input" value={reason} maxLength={200} onChange={(e) => setReason(e.target.value)} />
                </label>
                <Button size="sm" variant="primary" type="submit" disabled={busy || !reason.trim()}>{busy ? 'Asking…' : `Ask for ${asking.sensor}`}</Button>
                <Button size="sm" variant="ghost" disabled={busy} onClick={() => setAsking(undefined)}>Cancel</Button>
              </form>) },
          ]} />}
      </Load>
    </Card>
  );
}
