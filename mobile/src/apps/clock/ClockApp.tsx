// SPDX-License-Identifier: Apache-2.0
import { useFocusEffect } from '@react-navigation/native';
import type { components } from '@onemind/sdk';
import { useCallback, useEffect, useState } from 'react';
import { TextInput, View } from 'react-native';
import { Notifications } from '../../device/notifications';
import { scheduleClockNotification } from '../../notify';
import { uuidv4 } from '../../lib/uuid';
import { useSignedIn } from '../../session';
import { Button, Card, H2, Loading, P } from '../../ui/bits';

const APP = 'clock';
type RecordRow = components['schemas']['BuiltinRecord'];

function timeIn(zone: string, instant: number) {
  return new Intl.DateTimeFormat(undefined, { hour: '2-digit', minute: '2-digit', second: '2-digit', timeZone: zone }).format(instant);
}

export function ClockApp() {
  const { api } = useSignedIn();
  const [items, setItems] = useState<RecordRow[] | null>();
  const [label, setLabel] = useState('');
  const [value, setValue] = useState('');
  const [notice, setNotice] = useState<string>();
  const [busy, setBusy] = useState(false);
  const [now, setNow] = useState(Date.now());

  const load = useCallback(async () => {
    if (!api.builtinRecords) return;
    const records: RecordRow[] = [];
    let cursor: string | undefined;
    do {
      const page = await api.builtinRecords(APP, cursor);
      records.push(...page.records);
      cursor = page.next;
    } while (cursor);
    return records;
  }, [api]);
  useFocusEffect(useCallback(() => {
    let active = true;
    void Promise.resolve(load()).then((rows) => { if (active) setItems(rows ?? null); }, () => { if (active) setItems(null); });
    return () => { active = false; };
  }, [load]));
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);

  const save = async (kind: 'zone' | 'timer' | 'alarm') => {
    if (!api.createBuiltinRecord || busy) return;
    setBusy(true);
    setNotice(undefined);
    try {
      const input = value.trim();
      let body = input;
      let due: Date | undefined;
      if (kind === 'zone') timeIn(input, now);
      else {
        const date = kind === 'alarm' ? Date.parse(input) : Date.now() + Number(input) * 60_000;
        if (!Number.isFinite(date) || date <= Date.now() || date > Date.now() + 31_536_000_000) {
          throw new Error('Choose a future alarm or a positive timer of up to one year.');
        }
        due = new Date(date);
        body = due.toISOString();
      }
      const row = await api.createBuiltinRecord(APP, { kind, title: label.trim(), body }, uuidv4());
      if (due) {
        try {
          const scheduled = await scheduleClockNotification(row.id, due, kind === 'alarm' ? 'Alarm' : 'Timer finished', row.title);
          setNotice(scheduled ? 'Saved and scheduled on this phone.' : 'Saved to the box. This phone could not schedule a sound.');
        } catch {
          setNotice('Saved to the box. This phone could not schedule a sound.');
        }
      } else setNotice('World clock saved.');
      setLabel('');
      setValue('');
      setItems(await load() ?? null);
    } catch (err) {
      setNotice(err instanceof Error ? err.message : 'Could not save this clock item.');
    } finally {
      setBusy(false);
    }
  };
  function display(row: RecordRow) {
    if (row.kind === 'zone') {
      try { return timeIn(row.body, now); } catch { return 'Unknown time zone'; }
    }
    const due = Date.parse(row.body);
    if (!Number.isFinite(due)) return 'Unknown time';
    if (now >= due) return 'Finished';
    return row.kind === 'timer' ? `${Math.ceil((due - now) / 1000)} seconds remaining` : new Date(due).toLocaleString();
  }

  if (items === undefined) return <Loading what="clock items" />;
  if (items === null) return <P>Could not read Clock on this box.</P>;
  return <>
    <Card>
      <H2>Add a clock item</H2>
      <TextInput accessibilityLabel="Name" value={label} maxLength={160} onChangeText={setLabel} />
      <TextInput accessibilityLabel="Time zone, minutes, or local date and time" value={value} maxLength={80}
        placeholder="Europe/Paris, 10, or local date and time" onChangeText={setValue} autoCapitalize="none" />
      <Button label="Add world clock" disabled={busy || !label.trim() || !value.trim()} onPress={() => void save('zone')} />
      <Button label="Start timer" disabled={busy || !label.trim() || !value.trim()} onPress={() => void save('timer')} />
      <Button label="Set alarm" disabled={busy || !label.trim() || !value.trim()} onPress={() => void save('alarm')} />
      <P muted>Timers and alarms created on this phone use its notification settings.</P>
      {notice && <View accessibilityLiveRegion="polite"><P>{notice}</P></View>}
    </Card>
    {items.length === 0 && <P>No world clocks, timers, or alarms are saved yet.</P>}
    {items.map((row) => <Card key={row.id}>
      <H2>{row.title}</H2><P>{display(row)}</P>
      <Button label={`Remove ${row.title}`} variant="secondary" disabled={busy || !api.deleteBuiltinRecord} onPress={async () => {
        if (!api.deleteBuiltinRecord) return;
        setBusy(true);
        try {
          await api.deleteBuiltinRecord(APP, row.id, row.version);
          setItems(await load() ?? null);
          if (row.kind !== 'zone') await Notifications.cancelScheduledNotificationAsync('onemind-clock-' + row.id);
          setNotice('Clock item removed.');
        } catch {
          setNotice('Could not remove the clock item or cancel its notification. Refresh Clock to check.');
        } finally {
          setBusy(false);
        }
      }} />
    </Card>)}
  </>;
}
