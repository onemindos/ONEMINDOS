// SPDX-License-Identifier: Apache-2.0
// The moments rail on Home (#1661, X3a): what the box thinks you should see now, at most five cards, from
// GET /v1/me/moments, with the written rule behind each one ("why"). Hide a card, "Fewer like this" or "Not from
// this app" is POST /v1/me/moments/{id}/dismiss; the push limit and the muted list are /v1/me/moments/settings.
// A card's action is only a link inside the dashboard: it never changes anything by itself. An empty rail says so.
import { useState } from 'react';
import { Link } from 'react-router';
import type { components } from '@onemind/sdk';
import { Button, Card, StatusPill } from '@onemind/ui';
import { useGateway, viaSdk } from '../lib/gateway';
import { usePoll } from '../lib/hooks';
import { useSignedIn } from '../session';
import { useRun, Load } from './parts';

type MomentList = components['schemas']['MomentList'];
type Moment = components['schemas']['Moment'];
type Settings = components['schemas']['MomentSettingsView'];
type Scope = components['schemas']['Dismiss']['scope'];

const CLASS_LABEL: Record<Moment['class'], string> = { attention: 'Needs you', timely: 'Soon', info: 'For your info' };

export function HomeMoments() {
  const { token, mock } = useSignedIn();
  if (mock) return null;
  return <LiveMoments token={token} />;
}

function LiveMoments({ token }: { token: string }) {
  const sdk = useGateway(token);
  const run = useRun();
  const moments = usePoll(() => viaSdk(() => sdk.call<MomentList>({ method: 'GET', path: '/v1/me/moments' })), 60_000);
  const settings = usePoll(() => viaSdk(() => sdk.call<Settings>({ method: 'GET', path: '/v1/me/moments/settings' })), 0);
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);

  const dismiss = async (m: Moment, scope: Scope) => {
    setBusy(true);
    const ok = await run(() => viaSdk(() => sdk.call<Settings>({ method: 'POST', path: `/v1/me/moments/${encodeURIComponent(m.id)}/dismiss`, body: { scope } })), 'Could not hide that moment');
    setBusy(false);
    if (ok) await Promise.all([moments.reload(), settings.reload()]);
  };
  const save = async (next: { muted: string[]; push_limit: number }) => {
    setBusy(true);
    const ok = await run(() => viaSdk(() => sdk.call<Settings>({ method: 'PUT', path: '/v1/me/moments/settings', body: next })), 'Could not save moment settings');
    setBusy(false);
    if (ok) await settings.reload();
  };

  // The box says whether anything offers moments at all; when nothing does, an empty rail is not "calm", so say why
  // and offer no settings for a feed that cannot fill (alpha truth batch). An older hub without the field reads as before.
  const off = moments.data?.available === false;
  return (
    <Card title="Moments" level={2} subtitle="What matters now. Nothing here changes anything by itself."
      aside={off ? undefined : <Button size="sm" variant="ghost" aria-expanded={open} onClick={() => setOpen(!open)}>{open ? 'Hide settings' : 'Moment settings'}</Button>}>
      <Load res={moments} what="Loading your moments">
        {(v) => v.available === false ? <p className="om-hint">{v.reason ?? 'Moments are not available on this box yet.'}</p> : (
          <>
            {v.moments.length === 0
              ? <p className="om-hint">Nothing needs you right now ({v.mode} mode).</p>
              : <ul className="dash-moments">{v.moments.map((m) => (
                <li key={m.id}>
                  <div className="dash-actions">
                    <strong>{m.title}</strong>
                    <StatusPill tone={m.class === 'attention' ? 'warn' : 'neutral'} label={CLASS_LABEL[m.class]} />
                  </div>
                  <p>{m.line}{m.place ? ` · ${m.place}` : ''}</p>
                  <details><summary>Why am I seeing this?</summary><p className="om-hint">{m.why}</p></details>
                  <div className="dash-actions">
                    {m.actions.map((a) => <Link key={a.href + a.label} to={a.href}>{a.label}</Link>)}
                    <Button size="sm" variant="ghost" disabled={busy} aria-label={`Hide ${m.title}`} onClick={() => void dismiss(m, 'this')}>Hide</Button>
                    <Button size="sm" variant="ghost" disabled={busy} aria-label={`Fewer like ${m.title}`} onClick={() => void dismiss(m, 'kind')}>Fewer like this</Button>
                    <Button size="sm" variant="ghost" disabled={busy} aria-label={`Nothing from ${m.app}`} onClick={() => void dismiss(m, 'app')}>Not from this app</Button>
                  </div>
                </li>
              ))}</ul>}
            {(v.held > 0 || v.more > 0) && <p className="om-hint">{v.held > 0 ? `${v.held} held back by ${v.mode} mode. ` : ''}{v.more > 0 ? `${v.more} more not shown.` : ''}</p>}
          </>
        )}
      </Load>
      {open && !off && (
        <Load res={settings} what="Loading moment settings">
          {(s) => (
            <section aria-label="Moment settings">
              <label>Pushes a day from things that need you{' '}
                <select className="om-input" value={s.push_limit ?? 3} disabled={busy}
                  onChange={(e) => void save({ muted: s.muted ?? [], push_limit: Number(e.target.value) })}>
                  {[0, 1, 2, 3].map((n) => <option key={n} value={n}>{n}</option>)}
                </select>
              </label>
              <p className="om-hint">Used today: {s.pushes_used} of {s.push_limit ?? 3}. The box never pushes more than three a day.</p>
              {(s.muted ?? []).length === 0
                ? <p className="om-hint">Nothing is muted.</p>
                : <ul>{(s.muted ?? []).map((m) => (
                  <li key={m} className="dash-actions"><span>{m.includes(':') ? `${m.replace(':', ' · ')} (this kind)` : `${m} (whole app)`}</span>
                    <Button size="sm" variant="ghost" disabled={busy} aria-label={`Stop muting ${m}`} onClick={() => void save({ muted: (s.muted ?? []).filter((x) => x !== m), push_limit: s.push_limit ?? 3 })}>Stop muting</Button>
                  </li>
                ))}</ul>}
            </section>
          )}
        </Load>
      )}
    </Card>
  );
}
