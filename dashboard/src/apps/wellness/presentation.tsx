// SPDX-License-Identifier: Apache-2.0
import {
  decodeWellnessBody, encodeWellnessBody, parseWellnessDay, WELLNESS_METRICS, WELLNESS_NOTES_LIMIT,
} from '@onemind/sdk';
import type { BuiltinRecordPresentation } from '../BuiltinAppScreen';
import type { BuiltinRecord } from '../registry';
import { WellnessList } from './WellnessList';
import { dayLine, EMPTY } from './summary';

function DailyBody({ record }: { record: BuiltinRecord }) {
  const { entry, notes } = decodeWellnessBody(record.body);
  return <>
    {entry && <dl>
      <div><dt>Date</dt><dd><time dateTime={entry.date}>{entry.date}</time></dd></div>
      {WELLNESS_METRICS.map(({ key, label, unit }) => entry[key] != null
        ? <div key={key}><dt>{label}</dt><dd>{entry[key]}{unit && ` ${unit}`}</dd></div>
        : null)}
    </dl>}
    {notes && <p style={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>{notes}</p>}
  </>;
}

function DailyFields({ id, record }: { id: string; record?: BuiltinRecord }) {
  const { entry, notes } = decodeWellnessBody(record?.body);
  return <>
    <label htmlFor={`${id}-date`}>Date</label>
    <input id={`${id}-date`} className="om-input" type="date" name="date" min="0001-01-01" max="9999-12-31" defaultValue={entry?.date} required />
    {WELLNESS_METRICS.map(({ key, label, unit, min, max }) => <div key={key}>
      <label htmlFor={`${id}-${key}`}>{label}{unit && ` (${unit})`}</label>
      <input id={`${id}-${key}`} className="om-input" type="number" name={key} min={min} max={max} step={1} defaultValue={entry?.[key]} />
    </div>)}
    <label htmlFor={`${id}-notes`}>Notes</label>
    <textarea id={`${id}-notes`} className="om-input" name="notes" rows={4} maxLength={WELLNESS_NOTES_LIMIT} defaultValue={notes} />
  </>;
}

function encodeBody(fields: FormData) {
  const measurements: Record<string, unknown> = { date: fields.get('date'), notes: fields.get('notes') ?? '' };
  for (const { key } of WELLNESS_METRICS) {
    const value = fields.get(key);
    if (value !== null && value !== '') measurements[key] = Number(value);
  }
  return encodeWellnessBody(parseWellnessDay(measurements));
}

export default {
  subtitle: dayLine,
  empty: EMPTY,
  label: 'daily record', titleLabel: 'Entry title', Body: DailyBody, BodyField: DailyFields, encodeBody, List: WellnessList,
} satisfies BuiltinRecordPresentation;
