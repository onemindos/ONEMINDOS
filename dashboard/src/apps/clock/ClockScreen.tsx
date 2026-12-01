// SPDX-License-Identifier: Apache-2.0
import { useEffect, useRef, useState } from 'react';
import { uuid4 } from '@onemind/sdk';
import { Button, Card, PageHeader } from '@onemind/ui';
import { createRecord, deleteRecord, listRecords, useBuiltinClient } from '../registry';
import { usePoll } from '../../lib/hooks';
import { Load } from '../../pages/parts';

const APP = 'clock';
const MINUTE_MS = 60_000;

function timeAt(zone: string, time: number) {
  return new Intl.DateTimeFormat(undefined, { hour: '2-digit', minute: '2-digit', second: '2-digit', timeZone: zone }).format(time);
}

function sound(ctx: AudioContext) {
  const osc = ctx.createOscillator();
  const volume = ctx.createGain();
  osc.frequency.value = 700;
  volume.gain.setValueAtTime(0.12, ctx.currentTime);
  volume.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.9);
  osc.connect(volume).connect(ctx.destination);
  osc.start();
  osc.stop(ctx.currentTime + 1);
}

export default function ClockScreen() {
  const client = useBuiltinClient();
  const records = usePoll(async () => {
    const items = [];
    let cursor: string | undefined;
    do {
      const page = await listRecords(client, APP, '', cursor);
      items.push(...page.records);
      cursor = page.next;
    } while (cursor);
    return items;
  }, 15_000);
  const [now, setNow] = useState(Date.now());
  const [notice, setNotice] = useState<string>();
  const [audioEnabled, setAudioEnabled] = useState(false);
  const [busy, setBusy] = useState(false);
  const audio = useRef<AudioContext | undefined>(undefined);
  const sounded = useRef(new Set<string>());

  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), 1000);
    return () => { clearInterval(id); };
  }, []);
  useEffect(() => () => { if (audio.current) void audio.current.close(); }, []);
  useEffect(() => {
    if (!audioEnabled || !audio.current || audio.current.state !== 'running') return;
    const due = records.data?.filter((record) => {
      const time = Date.parse(record.body);
      return record.kind !== 'zone' && time <= now && time >= now - MINUTE_MS && !sounded.current.has(record.id);
    });
    if (due?.length) {
      due.forEach((record) => sounded.current.add(record.id));
      sound(audio.current);
      setNotice(due.map((record) => record.title).join(', ') + ' finished.');
    }
  }, [audioEnabled, now, records.data]);

  const save = async (form: HTMLFormElement) => {
    const data = new FormData(form);
    const kind = String(data.get('kind'));
    const name = String(data.get('name')).trim();
    const value = String(data.get('value')).trim();
    setBusy(true);
    setNotice(undefined);
    try {
      let body: string;
      if (kind === 'zone') {
        timeAt(value, now); // Validate the IANA zone before saving it.
        body = value;
      } else {
        const time = kind === 'timer' ? Date.now() + Number(value) * MINUTE_MS : Date.parse(value);
        if (!Number.isFinite(time) || time <= Date.now() || time > Date.now() + MINUTE_MS * 525_600) {
          throw new Error('Enter a future time or a timer of at most one year.');
        }
        body = new Date(time).toISOString();
      }
      await createRecord(client, APP, { kind, title: name, body }, uuid4());
      form.reset();
      await records.reload();
    } catch (err) {
      setNotice(err instanceof Error ? err.message : 'Could not save clock item.');
    } finally {
      setBusy(false);
    }
  };

  function display(kind: string, value: string) {
    if (kind === 'zone') {
      try { return timeAt(value, now); } catch { return 'Unknown time zone'; }
    }
    const due = Date.parse(value);
    if (!Number.isFinite(due)) return 'Invalid time';
    if (due <= now) return 'Finished';
    if (kind === 'timer') return `${Math.ceil((due - now) / 1000)} seconds remaining`;
    return new Date(due).toLocaleString();
  }

  return <div className="dash-stack">
    <PageHeader title="Clock" />
    <Card title="Sound">
      <Button disabled={audioEnabled} onClick={async () => {
        try {
          audio.current ??= new AudioContext();
          await audio.current.resume();
          setAudioEnabled(audio.current.state === 'running');
        } catch {
          setNotice('This browser could not enable sound.');
        }
      }}>{audioEnabled ? 'Sound enabled' : 'Enable sound on this box'}</Button>
      <p>Keep Clock open for browser alarms to sound.</p>
    </Card>
    {notice && <p role="status">{notice}</p>}
    <Card title="Add a clock item">
      <form className="dash-stack" onSubmit={(e) => { e.preventDefault(); void save(e.currentTarget); }}>
        <label>Type <select name="kind" className="om-input"><option value="zone">World clock</option>
          <option value="timer">Timer</option><option value="alarm">Alarm</option></select></label>
        <label>Name <input name="name" className="om-input" maxLength={160} required /></label>
        <label>Time zone, minutes, or local date and time <input name="value" className="om-input" maxLength={80} required
          placeholder="Europe/Paris, 10, or 2026-12-01T18:30" /></label>
        <Button type="submit" disabled={busy}>Save</Button>
      </form>
    </Card>
    <Load res={records} what="clock items">{(items) => items.length ? <ul className="dash-stack">
      {items.map((record) => <li key={record.id}><strong>{record.title}</strong> · {display(record.kind, record.body)}
        <Button disabled={busy} onClick={async () => {
          setBusy(true);
          try { await deleteRecord(client, APP, record.id, record.version); await records.reload(); }
          catch { setNotice('Could not remove this clock item.'); }
          finally { setBusy(false); }
        }}>Remove</Button>
      </li>)}
    </ul> : <p>No world clocks, timers, or alarms are saved yet.</p>}</Load>
  </div>;
}
