// SPDX-License-Identifier: Apache-2.0
// Notifications: your inbox (GET /v1/notifications, mark read) and your channels
// (GET/POST/DELETE /v1/notifications/channels, POST …/test). Channels cover the two kinds that need
// one address (a push topic or a webhook) and SMS (#869: your number, the provider's HTTPS send URL,
// its token and a daily cap the hub counts). Email uses the existing STARTTLS gateway channel.
// A test shows the provider's receipt or its plain error.
// Notification text comes from the hub and is rendered as text, never as HTML.
import { useState, type FormEvent } from 'react';
import { Button, Card, Dialog, PageHeader, StatusPill, type Tone } from '@onemind/ui';
import type { ChannelInfo, ChannelTestResult, NotificationItem, Severity } from '../api/wiring';
import { useHub } from '../data/hub';
import { t } from '../i18n';
import { usePoll } from '../lib/hooks';
import { formatAgo, secondsSince } from '../lib/time';
import { toRoute } from '../shell/routes';
import { useSignedIn } from '../session';
import { Link } from 'react-router';
import { Load, TextField, useRun } from './parts';
import { TopicDeliverySettings } from './TopicDeliverySettings';
import { ChannelEdit, NotificationDetail, NotificationSources, NotificationTest } from './NotificationExtras';
import { useGateway } from '../lib/gateway';
import { notificationHubAvailable, useNotificationScope } from '../data/notificationPrivacy';

const TONE: Record<Severity, Tone> = { info: 'info', warning: 'warn', critical: 'bad' };
const KINDS = [
  { id: 'unifiedpush', label: 'Push topic (ntfy, UnifiedPush)' },
  { id: 'webhook', label: 'Webhook' },
  { id: 'email', label: 'Email (SMTP)' },
  { id: 'sms', label: 'Text message (SMS)' },
] as const;
const PHONE = /^\+[1-9]\d{6,14}$/;

function capOf(c: ChannelInfo): number | null {
  const v = c.config.daily_cap;
  return typeof v === 'number' ? v : null;
}

export function Inbox({ preferences = false }: { preferences?: boolean }) {
  const { api, person, mock, token } = useSignedIn();
  const sdk = useGateway(token);
  const hub = useHub();
  const scope = useNotificationScope(notificationHubAvailable(hub));
  const run = useRun();
  const inbox = usePoll(() => api.notifications({ limit: 100, signal: scope ?? undefined }), 30_000, scope);
  const channels = usePoll(() => api.channels(), 0);
  const [adding, setAdding] = useState(false);
  const [kind, setKind] = useState<string>('unifiedpush');
  const [label, setLabel] = useState('');
  const [url, setUrl] = useState('');
  const [secret, setSecret] = useState('');
  const [phone, setPhone] = useState('');
  const [cap, setCap] = useState('20');
  const [mail, setMail] = useState({ host: '', from: '', to: '', username: '' });
  const [editing, setEditing] = useState<ChannelInfo>();
  const [detail, setDetail] = useState<{ id: string; scope: AbortSignal }>();
  const [tested, setTested] = useState<{ label: string; result: ChannelTestResult } | null>(null);
  const urlOk = /^https?:\/\/[^\s/@]+(\/\S*)?$/.test(url.trim());
  const sms = kind === 'sms';
  const email = kind === 'email';
  const capN = Number(cap);
  const smsOk = !sms || (PHONE.test(phone.trim()) && Number.isInteger(capN) && capN >= 1 && capN <= 500);
  const canAdd = label.trim() && (email ? mail.host.trim() && mail.from.includes('@') && mail.to.includes('@') : urlOk && smsOk);

  const add = (e: FormEvent) => {
    e.preventDefault();
    if (!canAdd) return;
    void run(async () => {
      const config = sms ? { url: url.trim(), to: phone.trim(), daily_cap: capN } : { url: url.trim() };
      if (email) {
        const { host, from, to, username } = mail;
        await sdk.notifications.createChannel({ kind, label: label.trim(),
          config: { host, from, to, security: 'starttls', ...(username ? { username } : {}) }, ...(secret ? { secret } : {}) });
      } else {
        await api.createChannel({ kind, label: label.trim(), config, ...(secret ? { secret } : {}) });
      }
      setAdding(false);
      setLabel('');
      setUrl('');
      setSecret('');
      setPhone('');
      setMail({ host: '', from: '', to: '', username: '' });
      await channels.reload();
    }, t('inbox.channels.add'));
  };
  // An approval.auto notice's Revoke rule button (gateway permissions PR 13): one tap, no passkey (it only narrows).
  const [revoked, setRevoked] = useState<Record<string, true>>({});
  const revoke = (policyId: string) => {
    void run(async () => {
      await sdk.call({ method: 'POST', path: `/v1/approval-policies/${encodeURIComponent(policyId)}/revoke` });
      setRevoked((r) => ({ ...r, [policyId]: true }));
    }, 'Revoke rule');
  };
  const open = (n: NotificationItem) => {
    void run(async () => {
      if (!n.read_at) await api.markRead(n.id);
      await inbox.reload();
    }, 'Mark as read');
  };

  return (
    <div className="dash-stack">
      <PageHeader title={t('inbox.title')} lede={t('inbox.lede')} actions={scope && inbox.data && <Button size="sm" variant="secondary" onClick={() => void run(async () => { await api.markAllRead(); await inbox.reload(); }, t('inbox.readAll'))}>{t('inbox.readAll')}</Button>} />
      {preferences && <Card title="Notification privacy">
        <p className="om-hint">Private previews are hidden while your OneMind page is locked or disconnected. On the box’s shared desktop, read private messages here after signing in.</p>
      </Card>}
      {preferences && !mock && <TopicDeliverySettings key={person} channels={channels.data ?? []} />}
      {scope ? <Load res={inbox} what="Loading notifications">
        {(rows) =>
          rows.length === 0 ? (
            <p className="om-hint">{t('inbox.none')}</p>
          ) : (
            <ul className="dash-list" aria-label={t('inbox.title')}>
              {rows.map((n) => {
                const to = n.link ? toRoute(n.link) : undefined;
                return (
                  <li key={n.id}>
                    <Card as="article" title={n.title} level={3} variant={n.read_at ? 'default' : 'attention'} aside={<StatusPill tone={TONE[n.severity]} label={n.severity} />}>
                      {n.body && <p>{n.body}</p>}
                      <p className="om-hint">
                        {n.topic} · {formatAgo(secondsSince(n.created_at, hub.now))}
                      </p>
                      <div className="dash-actions">
                        {to && <Link to={to}>Open</Link>}
                        {!mock && <Button size="sm" variant="ghost" aria-label={`Details: ${n.title}`} onClick={() => setDetail({ id: n.id, scope })}>Details</Button>}
                        {(n.actions ?? []).filter((a) => a.kind === 'revoke' && a.policy_id).map((a) => revoked[a.policy_id!]
                          ? <span key={a.id} role="status">{t('inbox.ruleRevoked')}</span>
                          : <Button key={a.id} size="sm" variant="secondary" aria-label={`${a.label}: ${n.title}`} onClick={() => revoke(a.policy_id!)}>{a.label}</Button>)}
                        {!n.read_at && (
                          <Button size="sm" variant="ghost" aria-label={t('inbox.markRead', { title: n.title })} onClick={() => open(n)}>
                            {t('inbox.markRead.short')}
                          </Button>
                        )}
                      </div>
                    </Card>
                  </li>
                );
              })}
            </ul>
          )
        }
      </Load> : <p role="status" className="om-hint">Notifications are hidden until OneMind can refresh them.</p>}
      {preferences && !mock && <NotificationTest token={token} />}
      {preferences && !mock && <NotificationSources token={token} />}
      {preferences && <Card title={t('inbox.mail.title')} aside={
        <Button size="sm" onClick={() => { setKind('email'); setAdding(true); }}>{t('inbox.mail.setup')}</Button>
      }>
        <p className="om-hint">{t('inbox.mail.hint')}</p>
      </Card>}
      <Card title={t('inbox.channels')} aside={<Button size="sm" icon="plus" onClick={() => { setKind('unifiedpush'); setAdding(true); }}>{t('inbox.channels.add')}</Button>}>
        <Load res={channels} what="Loading channels">
          {(rows) =>
            rows.length === 0 ? (
              <p className="om-hint">{t('inbox.channels.none')}</p>
            ) : (
              <ul className="dash-list" aria-label={t('inbox.channels')}>
                {rows.map((c) => (
                  <li key={c.id} className="dash-actions">
                    <strong>{c.label}</strong>
                    <StatusPill tone={c.last_error ? 'bad' : c.verified ? 'ok' : 'neutral'} label={c.last_error ? 'Failing' : c.verified ? 'Verified' : 'Not tested'} detail={c.kind} />
                    {capOf(c) !== null && <span className="om-hint">{t('inbox.channels.capShown', { n: String(capOf(c)) })}</span>}
                    <Button size="sm" variant="ghost" aria-label={t('inbox.channels.test', { label: c.label })} onClick={() => void run(async () => { setTested({ label: c.label, result: await api.testChannel(c.id) }); await channels.reload(); }, t('inbox.channels.test', { label: c.label }))}>
                      {t('inbox.channels.testShort')}
                    </Button>
                    {!mock && <Button size="sm" variant="ghost" aria-label={`Edit ${c.label}`} onClick={() => setEditing(c)}>Edit</Button>}
                    <Button size="sm" variant="danger" aria-label={t('inbox.channels.remove', { label: c.label })} onClick={() => void run(async () => { await api.deleteChannel(c.id); await channels.reload(); }, t('inbox.channels.remove', { label: c.label }))}>
                      Remove
                    </Button>
                  </li>
                ))}
              </ul>
            )
          }
        </Load>
        {tested && (
          <p className="om-hint" role="status">
            {tested.result.delivered
              ? t('inbox.channels.testSent', { label: tested.label, receipt: tested.result.receipt?.provider_id ?? '-' })
              : t('inbox.channels.testFailed', { label: tested.label, error: tested.result.error ?? '-' })}
          </p>
        )}
      </Card>
      {!mock && scope && detail?.scope === scope && inbox.data && <NotificationDetail token={token} id={detail.id} onClose={() => setDetail(undefined)} />}
      {!mock && editing && <ChannelEdit key={editing.id} token={token} channel={editing} onClose={() => setEditing(undefined)} onSaved={() => void channels.reload()} />}
      <Dialog open={adding} onClose={() => setAdding(false)} title={t('inbox.channels.add')} actions={<><Button variant="ghost" onClick={() => setAdding(false)}>{t('common.cancel')}</Button><Button variant="primary" onClick={add} disabled={!canAdd}>{t('common.save')}</Button></>}>
        <form className="dash-form" onSubmit={add}>
          <label htmlFor="chan-kind">{t('inbox.channels.kind')}</label>
          <select id="chan-kind" value={kind} onChange={(e) => setKind(e.target.value)}>
            {KINDS.map((k) => (
              <option key={k.id} value={k.id}>{k.label}</option>
            ))}
          </select>
          <TextField id="chan-label" label={t('inbox.channels.label')} value={label} onChange={setLabel} />
          {sms && <TextField id="chan-phone" label={t('inbox.channels.phone')} value={phone} onChange={setPhone} type="tel" />}
          {email ? <>
            <TextField id="chan-smtp" label="SMTP host (STARTTLS)" value={mail.host} onChange={(host) => setMail({ ...mail, host })} />
            <TextField id="chan-from" label="Sender address" value={mail.from} onChange={(from) => setMail({ ...mail, from })} type="email" />
            <TextField id="chan-to" label="Recipient address" value={mail.to} onChange={(to) => setMail({ ...mail, to })} type="email" />
            <TextField id="chan-user" label="SMTP username" value={mail.username} onChange={(username) => setMail({ ...mail, username })} />
          </> : <TextField id="chan-url" label={sms ? t('inbox.channels.providerUrl') : t('inbox.channels.url')} value={url} onChange={setUrl} type="url" />}
          <TextField id="chan-secret" label={sms ? t('inbox.channels.providerToken') : email ? 'SMTP password' : t('inbox.channels.secret')} value={secret} onChange={setSecret} type="password" />
          {sms && <TextField id="chan-cap" label={t('inbox.channels.cap')} value={cap} onChange={setCap} type="number" />}
          {sms && <p className="om-hint">{t('inbox.channels.smsHint')}</p>}
        </form>
      </Dialog>
    </div>
  );
}

export function NotificationSettings() {
  return <Inbox preferences />;
}
