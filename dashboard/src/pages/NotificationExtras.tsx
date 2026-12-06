// SPDX-License-Identifier: Apache-2.0
// Settings > Notifications, the parts that reach four more gateway operations (#1232, s3-notifications):
//   - "Send a test notification" (POST /v1/notifications/test): a labelled test to your inbox, every channel and every phone;
//   - Notification sources (GET /v1/notifications/sources, PUT …/sources/{id}): which apps and plugins may notify you; owners mute;
//   - Edit a channel (PATCH /v1/notifications/channels/{id}): its name and how much of a message it may carry;
//   - One notification in full (GET /v1/notifications/{id}).
// Posting a notification (POST /v1/notifications/send) is an agent's call under its own topic, not a person's: it has no screen.
import { useState } from 'react';
import { Button, Card, Dialog, StatusPill } from '@onemind/ui';
import type { components } from '@onemind/sdk';
import type { ChannelInfo, NotificationItem } from '../api/wiring';
import { useGateway } from '../lib/gateway';
import { usePoll } from '../lib/hooks';
import { useShell } from '../shell/Shell';
import { Load, TextField, useRun } from './parts';
import { asApiError, record, records, str } from './records';

type Source = components['schemas']['NotificationSource'];
const LEVELS = [
  ['opaque', 'Only that something happened'],
  ['title', 'The title, not the text'],
  ['full', 'The whole message'],
] as const;

export function NotificationTest({ token }: { token: string }) {
  const sdk = useGateway(token);
  const run = useRun();
  const [results, setResults] = useState<Record<string, unknown>[]>();
  const [busy, setBusy] = useState(false);
  const send = () => {
    setBusy(true);
    void run(async () => {
      const out = record(await sdk.call<unknown>({ method: 'POST', path: '/v1/notifications/test' }).catch((e) => { throw asApiError(e); }));
      setResults(records(out.results));
    }, 'Could not send the test').finally(() => setBusy(false));
  };
  return <Card title="Send a test notification" aside={<Button size="sm" disabled={busy} onClick={send}>{busy ? 'Sending…' : 'Send a test notification'}</Button>}>
    <p className="om-hint">Sends one labelled test to your inbox, to every channel below and to every phone signed in as you, and says which ones got it.</p>
    {results && <ul aria-label="Test results">{results.map((r, i) => <li key={i} className="dash-actions">
      <strong>{str(r.label, 'A place')}</strong>
      <StatusPill tone={r.delivered === true ? 'ok' : 'bad'} label={r.delivered === true ? 'Delivered' : 'Not delivered'} />
      {typeof r.error === 'string' && r.error && <span className="om-hint">{r.error}</span>}
    </li>)}</ul>}
  </Card>;
}

export function NotificationSources({ token }: { token: string }) {
  const sdk = useGateway(token);
  const run = useRun();
  const owner = useShell().role === 'owner';
  const sources = usePoll(() => sdk.call<Source[]>({ method: 'GET', path: '/v1/notifications/sources' }).catch((e) => { throw asApiError(e); }), 60_000);
  const set = (s: Source, muted: boolean) => void run(async () => {
    await sdk.call<Source>({ method: 'PUT', path: `/v1/notifications/sources/${encodeURIComponent(s.id)}`, body: { muted } });
    await sources.reload();
  }, muted ? `Could not mute ${s.name}` : `Could not unmute ${s.name}`);
  return <Card title="Who may notify you">
    <p className="om-hint">Every app and plugin that can post here. Muting one stops its messages reaching anyone; nothing is deleted.{owner ? '' : ' Only the owner can mute or unmute.'}</p>
    <Load res={sources} what="Loading notification sources">{(rows) => rows.length === 0
      ? <p className="om-hint">Nothing has posted yet. Apps and plugins appear here the first time they do.</p>
      : <ul className="dash-list" aria-label="Notification sources">{rows.map((s) => <li key={s.id} className="dash-actions">
        <strong>{s.name}</strong>
        <StatusPill tone={s.muted ? 'warn' : 'ok'} label={s.muted ? (s.muted_reason === 'flood' ? 'Muted: posted too much' : 'Muted') : 'Allowed'} />
        <span className="om-hint">{s.kind === 'plugin' ? 'Plugin' : 'App'} · {s.posts_last_hour} in the last hour{s.topics.length > 0 ? ` · ${s.topics.map((x) => x.title ?? x.topic).join(', ')}` : ''}</span>
        {owner && <Button size="sm" variant={s.muted ? 'secondary' : 'ghost'} aria-label={`${s.muted ? 'Unmute' : 'Mute'} ${s.name}`} onClick={() => set(s, !s.muted)}>{s.muted ? 'Unmute' : 'Mute'}</Button>}
      </li>)}</ul>}</Load>
  </Card>;
}

export function ChannelEdit({ token, channel, onClose, onSaved }: { token: string; channel: ChannelInfo | undefined; onClose: () => void; onSaved: () => void }) {
  const sdk = useGateway(token);
  const run = useRun();
  const [label, setLabel] = useState(channel?.label ?? '');
  const [level, setLevel] = useState<string>(channel?.content_level ?? 'title');
  const save = () => {
    if (!channel || !label.trim()) return;
    void run(async () => {
      await sdk.call<unknown>({ method: 'PATCH', path: `/v1/notifications/channels/${encodeURIComponent(channel.id)}`, body: { label: label.trim(), content_level: level } });
      onSaved();
      onClose();
    }, 'Could not save the channel');
  };
  return <Dialog open={!!channel} onClose={onClose} title={`Edit ${channel?.label ?? 'channel'}`}
    actions={<><Button variant="ghost" onClick={onClose}>Cancel</Button><Button variant="primary" disabled={!label.trim()} onClick={save}>Save</Button></>}>
    <form className="dash-form" onSubmit={(e) => { e.preventDefault(); save(); }}>
      <TextField id="chan-edit-label" label="Name" value={label} onChange={setLabel} />
      <label htmlFor="chan-edit-level">What it may carry</label>
      <select id="chan-edit-level" value={level} onChange={(e) => setLevel(e.target.value)}>{LEVELS.map(([v, w]) => <option key={v} value={v}>{w}</option>)}</select>
      <p className="om-hint">Outside services see what you let through here. To change the address or password, remove the channel and add it again.</p>
    </form>
  </Dialog>;
}

export function NotificationDetail({ token, id, onClose }: { token: string; id: string | undefined; onClose: () => void }) {
  return <Dialog open={!!id} onClose={onClose} title="Notification" actions={<Button onClick={onClose}>Close</Button>}>
    {id && <DetailBody key={id} token={token} id={id} />}
  </Dialog>;
}

function DetailBody({ token, id }: { token: string; id: string }) {
  const sdk = useGateway(token);
  const one = usePoll(() => sdk.call<NotificationItem>({ method: 'GET', path: `/v1/notifications/${encodeURIComponent(id)}` }).catch((e) => { throw asApiError(e); }), 0);
  return <Load res={one} what="Loading the notification">{(n) => <div>
    <h3>{n.title}</h3>
    {n.body && <p>{n.body}</p>}
    <p className="om-hint">{n.severity} · {n.topic}{n.source ? ` · from ${n.source}` : ''} · {new Date(n.created_at).toLocaleString()}{n.read_at ? ` · read ${new Date(n.read_at).toLocaleString()}` : ' · not read yet'}</p>
  </div>}</Load>;
}
