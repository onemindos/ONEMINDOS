// SPDX-License-Identifier: Apache-2.0
import { useId, useState, type FormEvent } from 'react';
import { decodeWellnessBody, encodeWellnessBody, parseWellnessDay } from '@onemind/sdk';
import { Button, Card } from '@onemind/ui';
import { useBusy, useRun } from '../../pages/parts';
import { useSignedIn } from '../../session';
import { BuiltinRecordList, type BuiltinRecordPresentation } from '../BuiltinAppScreen';
import { dayLine, EMPTY } from './summary';
import { createRecord, useBuiltinClient, type BuiltinApp } from '../registry';

const listPresentation: BuiltinRecordPresentation = {
  subtitle: dayLine,
  empty: EMPTY,
  recordDate: record => decodeWellnessBody(record.body).entry?.date,
  badge: () => 'Wellness record',
};
const MAX_BYTES = 256 * 1024;
const MAX_DAYS = 100;

async function readDays(file: File) {
  if (file.size > MAX_BYTES) throw new Error('Choose a JSON file no larger than 256 KiB.');
  let rows: unknown;
  try {
    rows = JSON.parse((await file.text()).replace(/^\uFEFF/, ''));
  } catch {
    throw new Error('Could not read a JSON file.');
  }
  if (!Array.isArray(rows) || !rows.length || rows.length > MAX_DAYS) {
    throw new Error(`Use a JSON array with between 1 and ${MAX_DAYS} daily entries.`);
  }
  const dates = new Set<string>();
  return rows.map((row: unknown, i) => {
    try {
      const day = parseWellnessDay(row);
      if (dates.has(day.date)) throw new Error('Each date can appear once per file.');
      dates.add(day.date);
      const body = encodeWellnessBody(day);
      if ([...body].length > 65_536) throw new Error('This entry is too long after encoding.');
      return { date: day.date, body };
    } catch (error) {
      throw new Error(`Entry ${i + 1}. ${error instanceof Error ? error.message : 'Invalid daily entry.'}`);
    }
  });
}

export function WellnessList({ app, onNew }: { app: BuiltinApp; onNew?: () => void }) {
  const { account, principal } = useSignedIn();
  const who = account ?? principal;
  const canImport = who?.kind === 'person' && who.role !== 'guest';
  const client = useBuiltinClient();
  const [busy, withBusy] = useBusy();
  const run = useRun();
  const id = useId();
  const [file, setFile] = useState<File>();
  const [revision, setRevision] = useState(0);
  const [result, setResult] = useState('');

  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!file || busy) return;
    setResult('');
    void withBusy(async () => {
      const days = await run(() => readDays(file), 'Could not read wellness entries');
      if (!days) return;
      let done = 0;
      for (const { date, body } of days) {
        const saved = await run(() => createRecord(client, app.id, {
          kind: 'daily', title: date, body, shared_roles: [], shared_agents: [],
        }, `wellness-import:${date}`), `Could not import ${date}`);
        if (!saved) break;
        done += 1;
      }
      if (done) setRevision((value) => value + 1);
      setResult(done === days.length ? `Processed ${done} of ${days.length} entries.`
        : `Processed ${done} of ${days.length} entries. Retry the same file. For an existing date with different values, edit that record and leave it out of the retry file.`);
    });
  };

  return <>
    {canImport && <Card title="Import wellness entries" as="section">
      <form className="dash-form" onSubmit={submit}>
        <label htmlFor={id}>JSON file</label>
        <input id={id} name="file" className="om-input" type="file" accept=".json,application/json" disabled={busy}
          onChange={(event) => { setFile(event.currentTarget.files?.[0]); setResult(''); }} />
        <details>
          <summary>File format</summary>
          <p>Use a JSON array of at most {MAX_DAYS} entries, each with a <code>date</code> in YYYY-MM-DD format.
            The optional fields are <code>sleep_minutes</code>, <code>steps</code>, <code>heart_rate_bpm</code> and <code>notes</code>.
            Measurements use whole numbers.</p>
          <p>Imported entries start private. Reimporting the same data for a date reuses the existing entry.</p>
        </details>
        <div><Button type="submit" disabled={!file} busy={busy}>Import entries</Button></div>
        {result && <p role="status">{result}</p>}
      </form>
    </Card>}
    <BuiltinRecordList key={revision} app={app} label="daily record" presentation={listPresentation} onNew={onNew} />
  </>;
}
