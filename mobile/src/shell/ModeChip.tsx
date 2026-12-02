// SPDX-License-Identifier: Apache-2.0
// The mode chip in the top bar (G1d): the box's mode (`GET /v1/instance/mode`) with one line on what each means, the
// same words as the hub's. The owner may change it; everyone else reads it. Omni lasts 30 minutes and the box asks
// for a passkey, which the client's step-up handles. Shown only when the box serves modes.
import { useState } from 'react';
import { Modal, Pressable, Text, View } from 'react-native';
import { OP } from '../api/client';
import { ApiError, type HubMode, type HubModeState } from '../api/types';
import { useLoad } from '../lib/useLoad';
import { useSignedIn } from '../session';
import { Button, H2, Notice, P } from '../ui/bits';
import { font, radius, space, touchTarget, useTheme } from '../ui/theme';

export const MODES: ReadonlyArray<{ id: HubMode; label: string; hint: string }> = [
  { id: 'calm', label: 'Calm', hint: 'Everyday view' },
  { id: 'focus', label: 'Focus', hint: 'Focused work' },
  { id: 'away', label: 'Away', hint: 'Away from your place' },
  { id: 'night', label: 'Night', hint: 'Dim the desktop' },
  { id: 'ops', label: 'Ops', hint: 'Operations view' },
  { id: 'omni', label: 'Omni', hint: 'Emergency display, 30 minutes' },
];

/** An Omni that has run out is the mode before it, as on the hub. */
export function effectiveMode(s: HubModeState, now: number): HubMode {
  if (s.mode === 'omni' && s.expires_at && Date.parse(s.expires_at) <= now) return s.previous_mode ?? 'calm';
  return s.mode;
}

export function ModeChip() {
  const t = useTheme();
  const { api, features, principal } = useSignedIn();
  const offered = features.has(OP.modeGet);
  const state = useLoad(() => (offered ? api.hubMode() : Promise.resolve(undefined)).catch(() => undefined), [api, offered]);
  const [open, setOpen] = useState(false);
  const [confirmOmni, setConfirmOmni] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  if (!offered || !state.data) return null;
  const owner = principal?.role === 'owner' && features.has(OP.modeSet);
  const current = effectiveMode(state.data, Date.now());
  const label = MODES.find((m) => m.id === current)?.label ?? current;

  async function choose(mode: HubMode | 'end-omni') {
    setBusy(true);
    setError(undefined);
    setConfirmOmni(false);
    try {
      await api.setHubMode(mode);
      await state.reload();
    } catch (e) {
      setError(e instanceof ApiError ? `The box refused: ${e.message}` : String(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <Pressable
        testID="mode-chip"
        accessibilityRole="button"
        accessibilityLabel={`Mode: ${label}. ${owner ? 'Change mode' : 'See modes'}`}
        onPress={() => { setError(undefined); setOpen(true); }}
        style={{ minHeight: touchTarget, justifyContent: 'center' }}
      >
        <View style={{ borderWidth: 1, borderColor: t.border, borderRadius: 999, paddingHorizontal: space.md, paddingVertical: space.xs, backgroundColor: t.raised }}>
          <Text style={{ color: t.text, fontSize: font.sm, fontWeight: font.semibold }}>{label} ▾</Text>
        </View>
      </Pressable>
      <Modal visible={open} transparent animationType="slide" onRequestClose={() => setOpen(false)}>
        <Pressable accessibilityLabel="Close modes" onPress={() => setOpen(false)} style={{ flex: 1, backgroundColor: '#00000066' }} />
        <View testID="mode-sheet" style={{ backgroundColor: t.bg, padding: space.lg, gap: space.sm, borderTopLeftRadius: radius, borderTopRightRadius: radius }}>
          <H2>Mode</H2>
          {!owner && <P muted small>Only the owner changes the mode.</P>}
          {error && <Notice tone="bad" text={error} />}
          {MODES.map((m) => {
            const on = m.id === current;
            return (
              <Pressable
                key={m.id}
                testID={`mode-${m.id}`}
                accessibilityRole="button"
                accessibilityState={{ selected: on, disabled: !owner || busy }}
                accessibilityLabel={`${m.label}. ${m.hint}${on ? '. Current' : ''}`}
                disabled={!owner || busy || on}
                onPress={() => (m.id === 'omni' ? setConfirmOmni(true) : void choose(m.id))}
                style={{ minHeight: touchTarget, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: space.sm }}
              >
                <View style={{ flexShrink: 1 }}>
                  <Text style={{ color: t.text, fontSize: font.md, fontWeight: font.semibold }}>{m.label}</Text>
                  <Text style={{ color: t.muted, fontSize: font.sm }}>{m.hint}</Text>
                </View>
                {on && <Text style={{ color: t.accent, fontSize: font.sm, fontWeight: font.semibold }}>Current</Text>}
              </Pressable>
            );
          })}
          {confirmOmni && owner && (
            <View testID="omni-confirm" style={{ gap: space.sm }}>
              <P>Omni highlights the desktop for 30 minutes. The box records when you turn it on and asks you to verify it is you.</P>
              <Button testID="omni-go" label="Activate Omni" disabled={busy} onPress={() => void choose('omni')} />
            </View>
          )}
          {owner && current === 'omni' && <Button testID="omni-end" label="End Omni" variant="secondary" disabled={busy} onPress={() => void choose('end-omni')} />}
          <Button label="Close" variant="secondary" onPress={() => setOpen(false)} />
        </View>
      </Modal>
    </>
  );
}
