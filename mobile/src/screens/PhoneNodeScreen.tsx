// SPDX-License-Identifier: Apache-2.0
// G8: "This phone as a node". What the box is told, the sensors this phone may lend, and who asked for one.
import { useState } from 'react';
import { Switch, Text, View } from 'react-native';
import { useSignedIn } from '../session';
import { loadThisPhone } from '../lib/install';
import { SENSORS, reportNow } from '../lib/phoneNode';
import { usePhoneNodeSettings } from '../lib/usePhoneNode';
import { useLoad } from '../lib/useLoad';
import { OP } from '../api/client';
import { Badge, Button, Card, H2, Notice, P, Row, s } from '../ui/bits';
import { useTheme } from '../ui/theme';
import { ScreenFrame } from './ScreenFrame';

const gb = (b: number | null) => (b == null ? 'unknown' : `${(b / 1e9).toFixed(1)} GB`);
const frame = { testID: 'phone-node', title: 'This phone as a node' };

function Toggle({ id, label, detail, value, onChange }: { id: string; label: string; detail: string; value: boolean; onChange: (v: boolean) => void }) {
  const t = useTheme();
  return (
    <View style={[s.row, { marginVertical: 6 }]}>
      <View style={{ flex: 1, paddingRight: 12 }}>
        <Text style={{ color: t.text, fontWeight: '600' }}>{label}</Text>
        <P muted small>{detail}</P>
      </View>
      <Switch testID={`phonenode-${id}`} accessibilityLabel={label} value={value} onValueChange={onChange} />
    </View>
  );
}

export function PhoneNodeScreen() {
  const { api, features } = useSignedIn();
  const [settings, save] = usePhoneNodeSettings();
  const [note, setNote] = useState<{ text: string; tone: 'ok' | 'bad' }>();
  const served = features.has(OP.phoneNodeReport);
  const mine = useLoad(async () => (served ? api.phoneNodes().catch(() => []) : []), [api, served, note]);
  const waiting = useLoad(async () => (served ? api.phoneNodeRequests().catch(() => []) : []), [api, served, note]);
  if (!settings) return <ScreenFrame {...frame} loading="phone node settings" />;
  const now = async () => {
    try {
      const label = (await loadThisPhone()).name;
      const v = await reportNow(api, label, settings);
      setNote({ text: `The box has this phone: battery ${v.battery_pct ?? 'unknown'}%, ${v.network}.`, tone: 'ok' });
    } catch (e) {
      setNote({ text: e instanceof Error ? e.message : 'Could not reach the box.', tone: 'bad' });
    }
  };
  const lend = (id: (typeof SENSORS)[number]['id'], on: boolean) =>
    save({ ...settings, lends: on ? [...settings.lends, id] : settings.lends.filter((x) => x !== id) });
  return (
    <ScreenFrame {...frame}>
      <P muted>Your box can see this phone like a small machine. It only runs while OneMind is open, it runs nothing for the box, and you choose each part.</P>
      {!served && <Notice tone="warn" text="This box does not have phone nodes yet, so nothing is sent." />}
      <Card>
        <Toggle id="report" label="Tell my box about this phone" detail="Battery, free storage, whether it is online, and when it was last seen." value={settings.report}
          onChange={(v) => save(v ? { ...settings, report: true } : { report: false, sharePosition: false, lends: [] })} />
        <Toggle id="position" label="Share where it is" detail="Your box and Find see this phone's position. Off clears it from the box at the next report." value={settings.sharePosition}
          onChange={(v) => save({ ...settings, report: true, sharePosition: v })} />
        <Button label="Report now" variant="secondary" disabled={!served || !settings.report} onPress={() => void now()} testID="phonenode-now" />
        {note && <Notice tone={note.tone} text={note.text} />}
      </Card>
      <H2>Sensors this phone may lend</H2>
      <P muted small>Switching one on only lets your box ask. Every use shows a request here that you allow or deny at that moment; allowing lends it for five minutes.</P>
      <Card>
        {SENSORS.map((x) => (
          <Toggle key={x.id} id={x.id} label={x.label} detail={x.detail} value={settings.lends.includes(x.id)} onChange={(v) => void lend(x.id, v)} />
        ))}
        {!settings.report && <P muted small>Turn on "Tell my box about this phone" first.</P>}
      </Card>
      <H2>How your box sees it</H2>
      {mine.data && mine.data.length === 0 && <P muted>Nothing yet. Turn reporting on to see this phone here.</P>}
      {(mine.data ?? []).map((n) => (
        <Card key={n.id} testID={`phone-${n.id}`}>
          <View style={s.row}>
            <Text style={{ fontWeight: '600' }}>{n.label}</Text>
            <Badge label={n.status} tone={n.status === 'online' ? 'ok' : n.status === 'stale' ? 'warn' : 'bad'} />
          </View>
          <Row label="Battery" value={n.battery_pct == null ? 'unknown' : `${n.battery_pct}%${n.charging ? ' charging' : ''}`} />
          <Row label="Storage free" value={`${gb(n.storage_free_bytes)} of ${gb(n.storage_total_bytes)}`} />
          <Row label="Network" value={n.network} />
          <Row label="Position" value={n.position ? `${n.position.latitude.toFixed(4)}, ${n.position.longitude.toFixed(4)}` : 'not shared'} />
          <Row label="Lent now" value={n.grants.length ? n.grants.map((g) => g.sensor).join(', ') : 'nothing'} />
        </Card>
      ))}
      {(waiting.data ?? []).length > 0 && <Notice tone="info" text={`${waiting.data!.length} request(s) waiting for you. They open as a prompt while OneMind is open.`} />}
    </ScreenFrame>
  );
}
