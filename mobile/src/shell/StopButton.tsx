// SPDX-License-Identifier: Apache-2.0
// The red Stop in the top bar (G1c, C9 software Stop). Stopping only tightens, so any sign-in may do it; it needs a
// two-second hold so a pocket cannot trigger it, and it never approves anything. Releasing a hold is the owner's and
// asks for a passkey (the client's step-up). This first version stops everything for a level and a duration; stopping
// one place or one machine comes with the Places picker. Shown only when the box serves /v1/stop.
import { useEffect, useRef, useState } from 'react';
import { Modal, Pressable, ScrollView, Text, View } from 'react-native';
import { OP } from '../api/client';
import { ApiError, type StopDuration, type StopLevel, type StopView } from '../api/types';
import { formatAgo, secondsSince } from '../lib/time';
import { useDiscBus } from '../disc/discBus';
import { useLoad } from '../lib/useLoad';
import { uuidv4 } from '../lib/uuid';
import { useSignedIn } from '../session';
import { Badge, Button, H2, Notice, P } from '../ui/bits';
import { HoldButton } from '../ui/HoldButton';
import { font, radius, space, touchTarget, useTheme } from '../ui/theme';

export const LEVELS: ReadonlyArray<{ id: StopLevel; label: string; hint: string }> = [
  { id: 'pause', label: 'Pause', hint: 'Agents stop proposing; rules hold' },
  { id: 'freeze', label: 'Freeze', hint: 'Running and waiting actions halt' },
  { id: 'safe_state', label: 'Safe state', hint: 'Devices go to their safe spot' },
];
export const DURATIONS: ReadonlyArray<{ id: StopDuration; label: string }> = [
  { id: '15m', label: '15 minutes' },
  { id: '1h', label: '1 hour' },
  { id: 'until_resumed', label: 'Until I resume' },
];

const levelLabel = (l: StopLevel) => LEVELS.find((x) => x.id === l)?.label ?? l;

export function StopButton() {
  const t = useTheme();
  const { api, features, principal } = useSignedIn();
  const offered = features.has(OP.stopApply);
  const owner = principal?.role === 'owner' && features.has(OP.stopList);
  const [open, setOpen] = useState(false);
  const [level, setLevel] = useState<StopLevel>('pause');
  const [duration, setDuration] = useState<StopDuration>('until_resumed');
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ text: string; ok: boolean }>();
  const stops = useLoad(() => (owner && open ? api.stops() : Promise.resolve([] as StopView[])).catch(() => [] as StopView[]), [api, owner, open]);
  // The talk view asks for this sheet when it hears a stop word; the hold to confirm stays here.
  const { stopRequest } = useDiscBus();
  const seenRequest = useRef(stopRequest);
  useEffect(() => {
    if (stopRequest !== undefined && stopRequest !== seenRequest.current) {
      seenRequest.current = stopRequest;
      if (offered) { setMsg(undefined); setOpen(true); }
    }
  }, [stopRequest, offered]);
  if (!offered) return null;
  const active = (stops.data ?? []).filter((s) => s.active);

  async function run(fn: () => Promise<string>) {
    setBusy(true);
    setMsg(undefined);
    try {
      setMsg({ text: await fn(), ok: true });
    } catch (e) {
      setMsg({ text: e instanceof ApiError ? `The box refused: ${e.message}` : String(e), ok: false });
    } finally {
      await stops.reload();
      setBusy(false);
    }
  }

  const stop = () => void run(async () => {
    const v = await api.applyStop({ scope: { kind: 'everything' }, level, duration }, uuidv4());
    return `${levelLabel(v.level)} is on for everything.`;
  });
  const resume = (s: StopView) => void run(async () => {
    await api.resumeStop(s.id, uuidv4());
    return 'Released. Work can start again; every request still waits for approval.';
  });

  return (
    <>
      <Pressable
        testID="stop-button"
        accessibilityRole="button"
        accessibilityLabel="Stop"
        onPress={() => { setMsg(undefined); setOpen(true); }}
        style={{ minHeight: touchTarget, minWidth: touchTarget, alignItems: 'center', justifyContent: 'center' }}
      >
        <View style={{ backgroundColor: t.danger, borderRadius: 6, paddingHorizontal: space.sm, paddingVertical: space.xs }}>
          <Text style={{ color: t.dangerText, fontSize: font.sm, fontWeight: font.bold }}>Stop</Text>
        </View>
      </Pressable>
      <Modal visible={open} transparent animationType="slide" onRequestClose={() => setOpen(false)}>
        <Pressable accessibilityLabel="Close Stop" onPress={() => setOpen(false)} style={{ flex: 1, backgroundColor: '#00000066' }} />
        <View testID="stop-sheet" style={{ maxHeight: '85%', backgroundColor: t.bg, padding: space.lg, gap: space.sm, borderTopLeftRadius: radius, borderTopRightRadius: radius }}>
          <H2>Stop</H2>
          <ScrollView contentContainerStyle={{ gap: space.sm }}>
            <P muted small>Place: everything on this box.</P>
            {LEVELS.map((l) => (
              <Pressable key={l.id} testID={`stop-level-${l.id}`} accessibilityRole="radio" accessibilityState={{ selected: level === l.id }}
                accessibilityLabel={`${l.label}. ${l.hint}`} onPress={() => setLevel(l.id)}
                style={{ minHeight: touchTarget, justifyContent: 'center' }}>
                <Text style={{ color: level === l.id ? t.accent : t.text, fontSize: font.md, fontWeight: font.semibold }}>{level === l.id ? '● ' : '○ '}{l.label}</Text>
                <Text style={{ color: t.muted, fontSize: font.sm }}>{l.hint}</Text>
              </Pressable>
            ))}
            <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: space.sm }}>
              {DURATIONS.map((d) => (
                <Button key={d.id} testID={`stop-for-${d.id}`} label={`${duration === d.id ? '● ' : ''}${d.label}`} variant="secondary" onPress={() => setDuration(d.id)} />
              ))}
            </View>
            {msg && <Notice tone={msg.ok ? 'ok' : 'bad'} text={msg.text} />}
            <HoldButton testID="stop-hold" label={`Hold to ${levelLabel(level).toLowerCase()} everything`} disabled={busy}
              hint="Hold for two seconds to stop. With a screen reader, double-tap and hold." onComplete={stop} />
            {owner && active.length > 0 && <H2>Active stops</H2>}
            {owner && active.map((s) => (
              <View key={s.id} testID={`stop-active-${s.id}`} style={{ gap: space.xs }}>
                <View style={{ flexDirection: 'row', alignItems: 'center', gap: space.sm }}>
                  <Badge label={levelLabel(s.level)} tone="warn" />
                  <P small>{s.scope.kind === 'everything' ? 'Everything' : `${s.scope.kind} ${s.scope.id ?? ''}`.trim()}</P>
                </View>
                <P muted small>
                  Since {formatAgo(secondsSince(s.created_at, Date.now()))}
                  {s.expires_at ? ` · ends ${new Date(s.expires_at).toLocaleTimeString()}` : ' · until you resume'}
                </P>
                <Button testID={`stop-resume-${s.id}`} label="Resume" variant="secondary" disabled={busy} onPress={() => resume(s)} />
              </View>
            ))}
            {!owner && <P muted small>Only the owner can release a Stop.</P>}
          </ScrollView>
          <Button label="Close" variant="secondary" onPress={() => setOpen(false)} />
        </View>
      </Modal>
    </>
  );
}
