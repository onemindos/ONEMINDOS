// SPDX-License-Identifier: Apache-2.0
// Owner screen for Settings > Permissions > By person: a person's family controls (FAM-01): the highest app
// age rating, blocked tags, which apps they may open and the hours they may use the box. It reads
// GET /v1/family/editor and replaces the profile with PUT /v1/family/profiles/{id}; the hub asks for the step-up
// (the shared SDK helper asks for the key). Family controls only narrow what sharing allows, never widen it.
// The birth date and time zone are kept as the hub has them. The CLI twin is `onemind family profile set`.
import { useState } from 'react';
import type { components } from '@onemind/sdk';
import { Button, Card } from '@onemind/ui';
import { usePoll } from '../lib/hooks';
import { sessionLapsed, useGateway, viaSdk } from '../lib/gateway';
import { keyErrorText } from '../lib/keyErrors';
import { useSignedIn } from '../session';
import { Load } from './parts';

type Editor = components['schemas']['FamilyEditor'];
type Profile = components['schemas']['FamilyProfile'];
type Window = components['schemas']['Window'];

const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
const pad = (n: number) => String(n).padStart(2, '0');
// 24:00 (end of day) shows as 00:00; 00:00 as an end saves as 1440, the same moment.
const toTime = (m: number) => `${pad(Math.floor((m % 1440) / 60))}:${pad(m % 60)}`;
const toMinute = (t: string) => { const [h, m] = t.split(':').map(Number); return (h ?? 0) * 60 + (m ?? 0); };
type Row = { days: number[]; start: string; end: string };
const rowOf = (w: Window): Row => ({ days: w.days, start: toTime(w.start_minute), end: toTime(w.end_minute) });
const windowOf = (r: Row): Window => { const start = toMinute(r.start); const end = toMinute(r.end); return { days: [...r.days].sort(), start_minute: start, end_minute: end === 0 ? 1440 : end }; };
const rowOk = (r: Row) => r.days.length > 0 && r.start !== '' && r.end !== '' && r.start !== r.end;

export function FamilyEditor({ personId }: { personId: string }) {
  const { token, signOut } = useSignedIn();
  const client = useGateway(token);
  const editor = usePoll(() => viaSdk(() => client.call<Editor>({ method: 'GET', path: '/v1/family/editor' })), 0);
  const [note, setNote] = useState<{ tone: 'ok' | 'bad'; text: string }>();
  const save = async (body: Profile) => {
    setNote(undefined);
    try {
      await viaSdk(() => client.call<Profile>({ method: 'PUT', path: `/v1/family/profiles/${encodeURIComponent(personId)}`, body }));
      setNote({ tone: 'ok', text: 'Saved.' });
      void editor.reload();
    } catch (e) {
      if (sessionLapsed(e)) signOut(); else setNote({ tone: 'bad', text: `Family controls were not changed: ${keyErrorText(e)}` });
    }
  };
  return <Card title="Family controls" subtitle="Limits for this person. They only narrow what app sharing already allows.">
    <Load res={editor} what="Loading family controls">
      {(e) => {
        const person = e.people.find((p) => p.id === personId);
        if (!person) return <p className="om-hint">Family controls are for the people you manage, not owners.</p>;
        return <Form key={JSON.stringify(person.profile)} person={person} apps={e.apps} save={save} />;
      }}
    </Load>
    {note && <p role="status" className={`om-note om-tone-${note.tone}`}>{note.text}</p>}
  </Card>;
}

function Form({ person, apps, save }: { person: Editor['people'][number]; apps: Editor['apps']; save: (p: Profile) => Promise<void> }) {
  const p = person.profile;
  const [rating, setRating] = useState(p.max_age_rating == null ? '' : String(p.max_age_rating));
  const [tags, setTags] = useState((p.blocked_tags ?? []).join(', '));
  const [limitApps, setLimitApps] = useState(p.allowed_apps != null);
  const [allowed, setAllowed] = useState<string[]>(p.allowed_apps ?? []);
  const [limitHours, setLimitHours] = useState(p.windows != null);
  const [rows, setRows] = useState<Row[]>((p.windows ?? []).map(rowOf));
  const [busy, setBusy] = useState(false);
  const ratingOk = rating.trim() === '' || (/^\d+$/.test(rating.trim()) && Number(rating) <= 21);
  const valid = ratingOk && (!limitHours || rows.every(rowOk));
  const patch = (i: number, r: Partial<Row>) => setRows(rows.map((x, j) => (j === i ? { ...x, ...r } : x)));
  const go = async () => {
    setBusy(true);
    await save({
      ...p,
      max_age_rating: rating.trim() === '' ? null : Number(rating),
      blocked_tags: [...new Set(tags.split(',').map((t) => t.trim()).filter(Boolean))],
      allowed_apps: limitApps ? allowed : null,
      windows: limitHours ? rows.map(windowOf) : null,
    });
    setBusy(false);
  };
  return <>
    <p>{person.display_name} ({person.role}){person.disabled ? ', disabled' : ''}</p>
    <label>Highest app age rating (empty for no limit){' '}
      <input inputMode="numeric" value={rating} disabled={busy} aria-invalid={!ratingOk} onChange={(e) => setRating(e.target.value)} /></label>
    {!ratingOk && <p role="alert" className="om-hint">Type a whole number from 0 to 21, or leave it empty.</p>}
    {rating.trim() !== '' && ratingOk && <p className="om-hint">Apps with no age rating are hidden while a limit is set.</p>}
    <label>Blocked tags, comma separated{' '}<input value={tags} disabled={busy} onChange={(e) => setTags(e.target.value)} /></label>
    <fieldset><legend>Apps</legend>
      <label><input type="checkbox" checked={limitApps} disabled={busy} onChange={(e) => setLimitApps(e.target.checked)} /> Only the apps I tick</label>
      {limitApps && (apps.length === 0 ? <p className="om-hint">No apps are in the catalog yet, so none can be allowed.</p>
        : apps.map((a) => <label key={a.id}><input type="checkbox" checked={allowed.includes(a.id)} disabled={busy}
          onChange={(e) => setAllowed(e.target.checked ? [...allowed, a.id] : allowed.filter((x) => x !== a.id))} /> {a.name}</label>))}
      {limitApps && allowed.length === 0 && apps.length > 0 && <p className="om-hint">Nothing ticked: this person can open no apps.</p>}
    </fieldset>
    <fieldset><legend>Hours ({p.timezone})</legend>
      <label><input type="checkbox" checked={limitHours} disabled={busy} onChange={(e) => setLimitHours(e.target.checked)} /> Only during these times</label>
      {limitHours && rows.length === 0 && <p className="om-hint">No time added: this person can use the box at no time.</p>}
      {limitHours && rows.map((r, i) => <div key={i} role="group" aria-label={`Time window ${i + 1}`}>
        {DAYS.map((d, n) => <label key={d}><input type="checkbox" checked={r.days.includes(n)} disabled={busy}
          onChange={(e) => patch(i, { days: e.target.checked ? [...r.days, n] : r.days.filter((x) => x !== n) })} /> {d}</label>)}
        <label>From <input type="time" value={r.start} disabled={busy} onChange={(e) => patch(i, { start: e.target.value })} /></label>
        <label>Until <input type="time" value={r.end} disabled={busy} onChange={(e) => patch(i, { end: e.target.value })} /></label>
        <Button size="sm" variant="ghost" disabled={busy} aria-label={`Remove time window ${i + 1}`} onClick={() => setRows(rows.filter((_, j) => j !== i))}>Remove</Button>
        {!rowOk(r) && <span role="alert" className="om-hint"> Pick at least one day and two different times.</span>}
      </div>)}
      {limitHours && <Button size="sm" variant="secondary" disabled={busy} onClick={() => setRows([...rows, { days: [0, 1, 2, 3, 4], start: '08:00', end: '20:00' }])}>Add a time</Button>}
    </fieldset>
    <p className="om-hint">Saving asks for your proven key. An end time earlier than the start runs past midnight.</p>
    <div className="dash-actions"><Button variant="primary" disabled={busy || !valid} onClick={() => void go()}>{busy ? 'Saving…' : 'Save family controls'}</Button></div>
  </>;
}
