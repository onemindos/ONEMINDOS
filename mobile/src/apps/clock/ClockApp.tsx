// SPDX-License-Identifier: Apache-2.0
import { useFocusEffect } from '@react-navigation/native';
import type { components } from '@onemind/sdk';
import { useCallback, useEffect, useMemo, useState } from 'react';
import { Pressable, Text, View } from 'react-native';
import { Notifications } from '../../device/notifications';
import { scheduleClockNotification } from '../../notify';
import { uuidv4 } from '../../lib/uuid';
import { useSignedIn } from '../../session';
import { Field } from '../../ui/atlas';
import { radiusControl, space, touchTarget, useTheme } from '../../ui/theme';
import { Button, Card, H2, Loading, P } from '../../ui/bits';

const APP = 'clock';
type RecordRow = components['schemas']['BuiltinRecord'];

function timeIn(zone: string, instant: number) {
  return new Intl.DateTimeFormat(undefined, { hour: '2-digit', minute: '2-digit', second: '2-digit', timeZone: zone }).format(instant);
}

const forms = {
  zone: { name: 'World clock', field: 'Time zone', hint: 'Use a time zone such as Europe/Paris.', submit: 'Add world clock' },
  timer: { name: 'Timer', field: 'Minutes', hint: 'Enter the duration in minutes, such as 10.', submit: 'Start timer' },
  alarm: { name: 'Alarm', field: 'Local date and time', hint: 'Enter a year-month-day and 24-hour time, for example 2027-01-15 09:30.', submit: 'Set alarm' },
} as const;
type Kind = keyof typeof forms;
const yearMs = 365 * 24 * 60 * 60 * 1000;

function alarmTime(input: string) {
  const local = /^(\d{4})-(\d{2})-(\d{2})[ T](\d{2}):(\d{2})$/.exec(input);
  if (!local) {
    const iso = /^(\d{4}-\d{2}-\d{2})T\d{2}:\d{2}(?::\d{2}(?:\.\d{1,3})?)?(?:Z|[+-]\d{2}:\d{2})$/i.exec(input);
    if (!iso) return NaN;
    const day = new Date(iso[1] + 'T00:00:00Z');
    return Number.isFinite(day.getTime()) && day.toISOString().slice(0, 10) === iso[1] ? Date.parse(input) : NaN;
  }
  const [year, month, day, hour, minute] = local.slice(1).map(Number) as [number, number, number, number, number];
  const date = new Date(year, month - 1, day, hour, minute);
  // JavaScript normalizes invalid dates and skipped local times. Ask for another time instead.
  return date.getFullYear() === year && date.getMonth() === month - 1 && date.getDate() === day
    && date.getHours() === hour && date.getMinutes() === minute ? date.getTime() : NaN;
}

function valueError(kind: Kind, input: string, now: number) {
  if (!input) return forms[kind].hint;
  if (kind === 'zone') {
    try { timeIn(input, 0); } catch { return 'This time zone is unknown. Try Europe/Paris.'; }
  } else if (kind === 'timer') {
    const duration = Number(input) * 60_000;
    if (!Number.isFinite(duration) || duration < 1 || duration > yearMs) {
      return 'Enter a positive duration of up to 525,600 minutes.';
    }
  } else {
    const due = alarmTime(input);
    if (!Number.isFinite(due)) return forms.alarm.hint;
    if (due <= now || due > now + yearMs) return 'Choose a time in the next 365 days.';
  }
  return undefined;
}

export function ClockApp() {
  const theme = useTheme();
  const [kind, setKind] = useState<Kind>('zone');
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

  const input = value.trim();
  const alarmNow = kind === 'alarm' ? now : 0;
  const error = useMemo(() => valueError(kind, input, alarmNow), [kind, input, alarmNow]);

  const save = async () => {
    if (!api.createBuiltinRecord || busy) return;
    setBusy(true);
    setNotice(undefined);
    try {
      const at = Date.now();
      if (!label.trim() || valueError(kind, input, at)) { setNow(at); return; }
      const due = kind === 'zone' ? undefined
        : new Date(kind === 'alarm' ? alarmTime(input) : at + Number(input) * 60_000);
      const body = due ? due.toISOString() : input;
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
      <View accessibilityRole="radiogroup" accessibilityLabel="Clock item type"
        style={{ flexDirection: 'row', flexWrap: 'wrap', gap: space.sm }}>
        {(Object.keys(forms) as Kind[]).map((type) => (
          <Pressable key={type} accessibilityRole="radio" accessibilityLabel={forms[type].name}
            accessibilityState={{ checked: kind === type, disabled: busy }} disabled={busy}
            onPress={() => { if (kind !== type) { setKind(type); setValue(''); setNotice(undefined); } }}
            style={{ minHeight: touchTarget, justifyContent: 'center', paddingHorizontal: space.md,
              paddingVertical: space.sm, borderWidth: kind === type ? 2 : 1, borderRadius: radiusControl,
              borderColor: kind === type ? theme.accent : theme.borderStrong,
              backgroundColor: kind === type ? theme.accentSoft : theme.card }}>
            <Text style={{ color: theme.text }}>{forms[type].name}</Text>
          </Pressable>
        ))}
      </View>
      <Field label="Name" value={label} onChangeText={setLabel} maxLength={160}
        hint={!label.trim() ? 'Enter a name for this item.' : undefined} />
      <Field label={forms[kind].field} value={value} onChangeText={setValue} maxLength={80}
        hint={error ?? forms[kind].hint} />
      <Button label={forms[kind].submit} disabled={busy || !api.createBuiltinRecord || !label.trim() || !!error}
        onPress={() => void save()} />
      {!api.createBuiltinRecord && <P muted>This box supports viewing clock items only.</P>}
      {kind !== 'zone' && <P muted>Timers and alarms created on this phone use its notification settings.</P>}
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
