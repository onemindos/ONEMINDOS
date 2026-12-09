// SPDX-License-Identifier: Apache-2.0
// Settings > Permissions > By app, for an owner: the family rating of one app (FAM-01): the youngest age it is for and
// its tags, read with GET /v1/family/apps/{id} and replaced with PUT. A person's family controls (age limit, blocked
// tags) are matched against this, so a rating here can hide the app from a child. Saving asks for the proven key.
import { useState } from 'react';
import type { components } from '@onemind/sdk';
import { Button, Card } from '@onemind/ui';
import { sessionLapsed, useGateway, viaSdk } from '../lib/gateway';
import { keyErrorText } from '../lib/keyErrors';
import { usePoll } from '../lib/hooks';
import { useSignedIn } from '../session';
import { Load } from './parts';

type Rating = components['schemas']['AppClassification'];

export function FamilyAppRating({ appId, appName }: { appId: string; appName: string }) {
  const { token, signOut } = useSignedIn();
  const client = useGateway(token);
  const id = encodeURIComponent(appId);
  const rating = usePoll(() => viaSdk(() => client.call<Rating>({ method: 'GET', path: `/v1/family/apps/${id}` })), 0);
  const [note, setNote] = useState<{ tone: 'ok' | 'bad'; text: string }>();
  const save = async (body: Rating) => {
    setNote(undefined);
    try {
      await viaSdk(() => client.call<Rating>({ method: 'PUT', path: `/v1/family/apps/${id}`, body }));
      setNote({ tone: 'ok', text: 'Saved.' });
      void rating.reload();
    } catch (e) {
      if (sessionLapsed(e)) signOut(); else setNote({ tone: 'bad', text: `The rating was not changed: ${keyErrorText(e)}` });
    }
  };
  return <Card title={`Family rating of ${appName}`} subtitle="Family controls compare this with each person's age limit and blocked tags.">
    <Load res={rating} what="Loading the rating">
      {(r) => <Form key={JSON.stringify(r)} rating={r} save={save} />}
    </Load>
    {note && <p role="status" className={`om-note om-tone-${note.tone}`}>{note.text}</p>}
  </Card>;
}

function Form({ rating, save }: { rating: Rating; save: (r: Rating) => Promise<void> }) {
  const [age, setAge] = useState(rating.min_age == null ? '' : String(rating.min_age));
  const [tags, setTags] = useState((rating.tags ?? []).join(', '));
  const [busy, setBusy] = useState(false);
  const ageOk = age.trim() === '' || (/^\d+$/.test(age.trim()) && Number(age) <= 21);
  const go = async () => {
    setBusy(true);
    await save({ min_age: age.trim() === '' ? null : Number(age), tags: [...new Set(tags.split(',').map((t) => t.trim()).filter(Boolean))] });
    setBusy(false);
  };
  return <>
    <label>Youngest suitable age (empty for not rated){' '}<input inputMode="numeric" value={age} disabled={busy} aria-invalid={!ageOk} onChange={(e) => setAge(e.target.value)} /></label>
    {!ageOk && <p role="alert" className="om-hint">Type a whole number from 0 to 21, or leave it empty.</p>}
    {age.trim() === '' && <p className="om-hint">An app with no rating is hidden from anyone who has an age limit.</p>}
    <label>Tags, comma separated{' '}<input value={tags} disabled={busy} onChange={(e) => setTags(e.target.value)} /></label>
    <p className="om-hint">Saving asks for your proven key.</p>
    <div className="dash-actions"><Button variant="primary" disabled={busy || !ageOk} onClick={() => void go()}>{busy ? 'Saving…' : 'Save rating'}</Button></div>
  </>;
}
