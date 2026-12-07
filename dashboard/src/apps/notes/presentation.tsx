// SPDX-License-Identifier: Apache-2.0
import { useState } from 'react';
import type { components } from '@onemind/sdk';
import { Button } from '@onemind/ui';
import { viaSdk } from '../../lib/gateway';
import { usePoll } from '../../lib/hooks';
import type { BuiltinRecordPresentation } from '../BuiltinAppScreen';
import { recordingNoteAttachment } from '../recorder/attachment';
import { useBuiltinClient, type BuiltinRecord } from '../registry';
import { previewLine } from '../preview';
import { Markdown } from './Markdown';
import { Attachments } from './Attachments';
import './notes.css';

function useSites() {
  const client = useBuiltinClient();
  return usePoll(() => viaSdk(() => client.call<components['schemas']['GeoSite'][]>({ method: 'GET', path: '/v1/sites' })), 0);
}

function NotePlace({ placeId }: { placeId: string }) {
  const places = useSites();
  const place = places.data?.find((site) => site.id === placeId);
  return <p>Place · {place?.name ?? placeId}</p>;
}

function NotePlaceField({ id, value, label = 'Place' }: { id: string; value?: string | null; label?: string }) {
  const places = useSites();
  const [placeId, setPlaceId] = useState(value ?? '');
  const sites = places.data ?? [];
  const unresolved = placeId && !sites.some((site) => site.id === placeId);
  return <>
    <label htmlFor={id}>{label}</label>
    <select id={id} className="om-input" name="place" value={placeId} onChange={(event) => setPlaceId(event.target.value)}>
      <option value="">No linked place</option>
      {unresolved && <option value={placeId}>{placeId}</option>}
      {sites.map((site) => <option key={site.id} value={site.id}>{site.name}</option>)}
    </select>
    {places.error && <p className="om-hint" role="status">Could not load places. <Button size="sm" variant="ghost" onClick={() => void places.reload()}>Retry</Button></p>}
  </>;
}

function NoteBody({ record }: { record: BuiltinRecord }) {
  // A Recorder note ends with the gateway's attachment marker. Markdown would turn it into an in-app
  // link; playback needs a freshly loaded document, so it is drawn as the same full-document link
  // the plain record body uses.
  const audio = record.tags?.includes('recording') ? recordingNoteAttachment(record.body) : undefined;
  if (!audio) return <Markdown source={record.body} />;
  return <>
    <Markdown source={audio.text} />
    <p><a href={audio.href} target="_self">Play recording</a></p>
  </>;
}

function NoteBodyField({ id, record }: { id: string; record?: BuiltinRecord }) {
  const [source, setSource] = useState(record?.body ?? '');
  const [preview, setPreview] = useState(false);
  return <>
    <div className="dash-row">
      <Button aria-pressed={!preview} onClick={() => setPreview(false)}>Write</Button>
      <Button aria-pressed={preview} onClick={() => setPreview(true)}>Preview</Button>
    </div>
    <label htmlFor={id} hidden={preview}>Markdown</label>
    <textarea id={id} className="om-input" name="body" rows={10} value={source} maxLength={65_536}
      hidden={preview} onChange={(event) => setSource(event.target.value)} />
    {preview && <div aria-label="Markdown preview" role="region">
      {source ? <Markdown source={source} /> : <p className="om-hint">Nothing to preview.</p>}
    </div>}
  </>;
}

const presentation: BuiltinRecordPresentation = {
  label: 'note',
  subtitle: (record) => previewLine(record.body),
  badge: (record) => record.tags?.includes('recording') ? 'Recording' : undefined,
  empty: { icon: 'apps', title: 'No notes yet', hint: 'Notes are written in Markdown and kept on this box. Link one to a place or add tags to find it later.', action: 'Write your first note' },
  Body: NoteBody,
  BodyField: NoteBodyField,
  Place: NotePlace,
  PlaceField: NotePlaceField,
  filterByPlaceAndTag: true,
  Detail: Attachments,
};

export default presentation;
