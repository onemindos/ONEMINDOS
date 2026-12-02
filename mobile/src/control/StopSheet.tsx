// SPDX-License-Identifier: Apache-2.0
// G1c: the red Stop in the top bar and its sheet. Applying a Stop is a two-second hold (HoldButton), never a tap or
// a gesture. Releasing one is a tap plus a confirm, and the box asks the owner for a passkey before it lets go.
// Everything shown comes from the box: the places are the box's own sites, and each active Stop lists how many of
// its targets the box confirmed.
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Modal, Pressable, ScrollView, Text, View } from 'react-native';
import { OP } from '../api/client';
import type { StopDuration, StopLevel, StopView } from '../api/types';
import { requestError } from '../lib/manage';
import { useLoad } from '../lib/useLoad';
import { uuidv4 } from '../lib/uuid';
import { useSignedIn } from '../session';
import { Badge, Button, H2, Notice, P } from '../ui/bits';
import { HoldButton } from '../ui/HoldButton';
import { BRAND_RED, font, radius, radiusControl, space, touchTarget, useTheme } from '../ui/theme';
import { useControls } from './Controls';
import {
  confirmation, consequence, DURATIONS, EVERYTHING, kindChoices, LEVELS, placeChoices, scopeLabel, stopRequest,
  type StopChoice,
} from './stop';

/** The red Stop in the top bar. It opens the sheet; it never stops anything by itself. */
export function StopButton() {
  const { openStop, active } = useControls();
  const n = active.length;
  return (
    <Pressable
      testID="top-stop"
      accessibilityRole="button"
      accessibilityLabel={n ? `Stop, ${n} active` : 'Stop'}
      accessibilityHint="Opens Stop. Nothing stops until you hold the button in the sheet."
      onPress={openStop}
      hitSlop={4}
      style={({ pressed }) => ({
        minHeight: touchTarget, minWidth: touchTarget, paddingHorizontal: space.md, borderRadius: radiusControl,
        alignItems: 'center', justifyContent: 'center', flexDirection: 'row', gap: space.xs,
        backgroundColor: BRAND_RED, opacity: pressed ? 0.85 : 1,
      })}
    >
      <View style={{ width: 10, height: 10, borderRadius: 2, backgroundColor: '#FFFFFF' }} />
      <Text style={{ color: '#FFFFFF', fontSize: font.sm, fontWeight: font.bold }}>{n ? `Stopped · ${n}` : 'Stop'}</Text>
    </Pressable>
  );
}

function Chip({ label, selected, onPress, testID, hint }: { label: string; selected: boolean; onPress: () => void; testID: string; hint?: string }) {
  const t = useTheme();
  return (
    <Pressable
      testID={testID}
      accessibilityRole="radio"
      accessibilityState={{ selected, checked: selected }}
      accessibilityLabel={hint ? `${label}. ${hint}` : label}
      onPress={onPress}
      style={{
        minHeight: touchTarget, paddingHorizontal: space.md, paddingVertical: space.xs, borderRadius: radiusControl,
        justifyContent: 'center', borderWidth: 1,
        borderColor: selected ? t.accent : t.borderStrong, backgroundColor: selected ? t.accentSoft : t.card,
      }}
    >
      <Text style={{ color: selected ? t.accent : t.text, fontSize: font.sm, fontWeight: font.semibold }}>{label}</Text>
      {hint && <Text style={{ color: t.muted, fontSize: font.xs }}>{hint}</Text>}
    </Pressable>
  );
}

function Label({ children }: { children: string }) {
  const t = useTheme();
  return <Text style={{ color: t.muted, fontSize: font.xs, fontWeight: font.semibold, textTransform: 'uppercase' }}>{children}</Text>;
}

function ActiveStop({ stop, places, busy, onResume }: { stop: StopView; places: StopChoice[]; busy: boolean; onResume: (stop: StopView) => void }) {
  const t = useTheme();
  const c = confirmation(stop);
  const name = `${scopeLabel(stop.scope, places)} · ${LEVELS[stop.level]?.label ?? stop.level}`;
  const until = stop.expires_at ? `Until ${new Date(stop.expires_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}` : 'Until resumed';
  return (
    <View testID={`stop-active-${stop.id}`} style={{ gap: space.xs, paddingVertical: space.sm, borderTopWidth: 1, borderTopColor: t.border }}>
      <Text style={{ color: t.text, fontSize: font.md, fontWeight: font.semibold }}>{name}</Text>
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: space.sm, alignItems: 'center' }}>
        <Badge label={`${c.confirmed} of ${c.total} confirmed`} tone={c.all ? 'bad' : 'warn'} />
        <Text style={{ color: t.muted, fontSize: font.xs }}>{until}</Text>
      </View>
      {!c.all && <P muted small>The box could not confirm every target. Work already running may continue.</P>}
      <Button testID={`stop-resume-${stop.id}`} label="Resume" variant="secondary" disabled={busy} onPress={() => onResume(stop)} />
    </View>
  );
}

export function StopSheet() {
  const t = useTheme();
  const { api, features } = useSignedIn();
  const { stopOpen, close, stopAccess, stops, stopsError, active, reloadStops } = useControls();
  const owner = stopAccess === 'owner';
  const [choice, setChoice] = useState<StopChoice>(EVERYTHING);
  const [level, setLevel] = useState<StopLevel>('pause');
  const [duration, setDuration] = useState<StopDuration>('until_resumed');
  // One key per Stop the person holds for: a retry after a lost answer replays it, never applies a second one.
  const [key, setKey] = useState(uuidv4);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ text: string; tone: 'ok' | 'bad' | 'warn' }>();
  const [resume, setResume] = useState<{ stop: StopView; key: string }>();
  const inFlight = useRef(false);

  const sites = useLoad(
    () => (stopOpen && owner && features.has(OP.sites) ? api.sites() : Promise.resolve(undefined)).catch(() => undefined),
    [api, features, owner, stopOpen],
  );
  const places = useMemo(() => placeChoices(sites.data), [sites.data]);
  const kinds = useMemo(kindChoices, []);

  const pick = useCallback(<T,>(set: (v: T) => void) => (v: T) => {
    set(v);
    setKey(uuidv4());
    setMsg(undefined);
  }, []);
  const pickChoice = pick(setChoice);
  const pickLevel = pick(setLevel);
  const pickDuration = pick(setDuration);

  useEffect(() => {
    if (!stopOpen) {
      setResume(undefined);
      setMsg(undefined);
    }
  }, [stopOpen]);

  async function apply() {
    if (!owner || !api.applyStop || inFlight.current) return;
    inFlight.current = true;
    setBusy(true);
    setMsg(undefined);
    try {
      const view = await api.applyStop(stopRequest(choice, level, duration), key);
      const c = confirmation(view);
      setMsg(c.all
        ? { text: `Stop is on. The box confirmed all ${c.total} targets.`, tone: 'ok' }
        : { text: `Stop is on. The box confirmed ${c.confirmed} of ${c.total} targets; the rest may still be running.`, tone: 'warn' });
      setKey(uuidv4());
    } catch (e) {
      setMsg({ text: requestError(e, 'the Stop').text, tone: 'bad' });
    } finally {
      await reloadStops();
      setBusy(false);
      inFlight.current = false;
    }
  }

  async function release(r: { stop: StopView; key: string }) {
    if (!owner || !api.resumeStop || inFlight.current) return;
    inFlight.current = true;
    setResume(undefined);
    setBusy(true);
    setMsg(undefined);
    try {
      await api.resumeStop(r.stop.id, r.key);
      setMsg({ text: `${scopeLabel(r.stop.scope, places)} can run again.`, tone: 'ok' });
    } catch (e) {
      setMsg({ text: requestError(e, 'resuming').text, tone: 'bad' });
    } finally {
      await reloadStops();
      setBusy(false);
      inFlight.current = false;
    }
  }

  const supported = owner && !!api.applyStop && features.has(OP.stopApply);
  const canResume = owner && !!api.resumeStop && features.has(OP.stopResume);

  return (
    <Modal visible={stopOpen} transparent animationType="slide" onRequestClose={close}>
      <Pressable accessibilityLabel="Close Stop" onPress={close} style={{ flex: 1, backgroundColor: '#00000066' }} />
      <View testID="stop-sheet" style={{ maxHeight: '88%', backgroundColor: t.bg, borderTopLeftRadius: radius, borderTopRightRadius: radius }}>
        <ScrollView contentContainerStyle={{ padding: space.lg, gap: space.md }}>
          <H2>Stop</H2>
          {stopAccess === 'unsupported' && (
            <Notice testID="stop-unsupported" tone="warn" text="This box does not have Stop yet, so the phone cannot stop anything on it. Update the box to use Stop from here." />
          )}
          {stopAccess === 'not-owner' && (
            <Notice testID="stop-not-owner" tone="info" text="Only the box owner can use Stop. If something looks wrong, tell the owner; they can stop it from their phone or the dashboard." />
          )}
          {supported && (
            <>
              <P muted small>Stop holds what you choose until you resume or the time runs out. You can see what the box confirmed below.</P>
              <Label>Stop what</Label>
              <View accessibilityRole="radiogroup" style={{ flexDirection: 'row', flexWrap: 'wrap', gap: space.sm }}>
                {[EVERYTHING, ...places, ...kinds].map((c) => (
                  <Chip key={c.key} testID={`stop-scope-${c.key}`} label={c.label} selected={choice.key === c.key} onPress={() => pickChoice(c)} />
                ))}
              </View>
              {features.has(OP.sites) && sites.data !== undefined && places.length === 0 && (
                <P muted small>The box has no places yet. Add a site on the map to stop one place.</P>
              )}
              <Label>For</Label>
              <View accessibilityRole="radiogroup" style={{ flexDirection: 'row', flexWrap: 'wrap', gap: space.sm }}>
                {(Object.keys(DURATIONS) as StopDuration[]).map((d) => (
                  <Chip key={d} testID={`stop-for-${d}`} label={DURATIONS[d]} selected={duration === d} onPress={() => pickDuration(d)} />
                ))}
              </View>
              <Label>How</Label>
              <View accessibilityRole="radiogroup" style={{ gap: space.sm }}>
                {(Object.keys(LEVELS) as StopLevel[]).map((l) => (
                  <Chip key={l} testID={`stop-level-${l}`} label={LEVELS[l].label} hint={LEVELS[l].hint} selected={level === l} onPress={() => pickLevel(l)} />
                ))}
              </View>
              <P muted small>{`${consequence(choice, level)} Work already dispatched may continue.`}</P>
              <HoldButton
                testID="stop-hold"
                label={`Hold to stop ${choice.key === EVERYTHING.key ? 'everything' : choice.label}`}
                hint="Hold for two seconds to apply this Stop. With a screen reader, double-tap and hold."
                disabled={busy}
                onComplete={() => void apply()}
              />
            </>
          )}
          {msg && <Notice testID="stop-message" tone={msg.tone} text={msg.text} />}
          {owner && (
            <View style={{ gap: space.xs }}>
              <Label>Active stops</Label>
              {stopsError && <Notice tone="bad" text={`The box did not answer, so the phone cannot say which Stops are active. ${requestError(stopsError, 'listing Stops').text}`} />}
              {!stopsError && stops === undefined && <P muted small>Asking the box…</P>}
              {stops !== undefined && active.length === 0 && <P muted small>No Stop is active.</P>}
              {active.map((stop) => (
                resume?.stop.id === stop.id ? (
                  <View key={stop.id} testID={`stop-confirm-${stop.id}`} style={{ gap: space.sm, paddingVertical: space.sm, borderTopWidth: 1, borderTopColor: t.border }}>
                    <P>{`${scopeLabel(stop.scope, places)} can run again. The box asks for your passkey first.`}</P>
                    <Button testID="stop-resume-confirm" label="Resume" onPress={() => void release(resume)} />
                    <Button label="Cancel" variant="secondary" onPress={() => setResume(undefined)} />
                  </View>
                ) : (
                  <ActiveStop key={stop.id} stop={stop} places={places} busy={busy || !canResume}
                    onResume={(s) => setResume({ stop: s, key: uuidv4() })} />
                )
              ))}
            </View>
          )}
          <Button label="Close" variant="secondary" onPress={close} />
        </ScrollView>
      </View>
    </Modal>
  );
}
