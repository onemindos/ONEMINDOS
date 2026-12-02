// SPDX-License-Identifier: Apache-2.0
// G1d: the mode chip in the top bar and its sheet, with the hub's modes and one line each. Anyone signed in sees the
// mode; only the owner changes it. Omni (the emergency display for thirty minutes) is confirmed first, and the box
// asks the owner for a passkey before it turns Omni on.
import { useEffect, useState } from 'react';
import { Modal, Pressable, ScrollView, Text, View } from 'react-native';
import type { HubMode } from '../api/types';
import { useNow } from '../data';
import { Button, H2, Notice, P } from '../ui/bits';
import { font, radius, radiusControl, space, touchTarget, useTheme } from '../ui/theme';
import { useControls } from './Controls';
import { effectiveMode, MODE_HINTS, MODE_LABELS, MODES, omniMinutesLeft } from './modes';

/** The current mode as a chip. A box without modes shows no chip rather than a made-up one. */
export function ModeChip() {
  const t = useTheme();
  const { modeAccess, mode, openModes } = useControls();
  const now = useNow(30_000);
  if (modeAccess === 'unsupported') return null;
  const current = effectiveMode(mode, now);
  const label = current ? MODE_LABELS[current] : 'Mode';
  return (
    <Pressable
      testID="top-mode"
      accessibilityRole="button"
      accessibilityLabel={current ? `Mode: ${label}` : 'Mode: not read yet'}
      onPress={openModes}
      style={({ pressed }) => ({
        minHeight: touchTarget, paddingHorizontal: space.md, borderRadius: radiusControl, borderWidth: 1,
        flexDirection: 'row', alignItems: 'center', gap: space.xs, opacity: pressed ? 0.85 : 1,
        borderColor: current === 'omni' ? t.bad : t.borderStrong,
        backgroundColor: current === 'omni' ? t.badBg : t.card,
      })}
    >
      <Text style={{ color: current === 'omni' ? t.bad : t.text, fontSize: font.sm, fontWeight: font.semibold }}>{label}</Text>
      <Text style={{ color: t.muted, fontSize: font.xs }}>▾</Text>
    </Pressable>
  );
}

export function ModeSheet() {
  const t = useTheme();
  const { modesOpen, close, modeAccess, mode, modeError, modeBusy, modeMessage, setMode } = useControls();
  const [confirmOmni, setConfirmOmni] = useState(false);
  const now = useNow(1000);
  const current = effectiveMode(mode, now);
  const minutes = omniMinutesLeft(mode, now);
  const owner = modeAccess === 'owner';

  useEffect(() => {
    if (!modesOpen) setConfirmOmni(false);
  }, [modesOpen]);

  const choose = (m: HubMode) => {
    if (!owner || modeBusy || m === current) return;
    if (m === 'omni') return setConfirmOmni(true);
    void setMode(m);
  };

  return (
    <Modal visible={modesOpen} transparent animationType="slide" onRequestClose={close}>
      <Pressable accessibilityLabel="Close modes" onPress={close} style={{ flex: 1, backgroundColor: '#00000066' }} />
      <View testID="modes-sheet" style={{ maxHeight: '80%', backgroundColor: t.bg, borderTopLeftRadius: radius, borderTopRightRadius: radius }}>
        <ScrollView contentContainerStyle={{ padding: space.lg, gap: space.md }}>
          <H2>Mode</H2>
          <P muted small>The mode is shared across the box. It changes how screens look, not what anyone may do.</P>
          {!owner && current && <P muted small>Only the box owner can change the mode.</P>}
          {modeError && mode && <Notice tone="warn" text="Could not refresh the mode. Showing the last answer from the box." />}
          {!mode && <P muted>{modeError ? 'The box did not answer, so the phone cannot show the mode.' : 'Reading the mode…'}</P>}
          {modeMessage && <Notice testID="mode-message" tone="bad" text={modeMessage} />}
          {mode && (
            <View accessibilityRole="radiogroup" style={{ gap: space.sm }}>
              {MODES.map((m) => {
                const selected = current === m;
                return (
                  <Pressable
                    key={m}
                    testID={`mode-${m}`}
                    accessibilityRole="radio"
                    accessibilityState={{ selected, checked: selected, disabled: !owner || modeBusy }}
                    accessibilityLabel={`${MODE_LABELS[m]}. ${MODE_HINTS[m]}`}
                    disabled={!owner || modeBusy}
                    onPress={() => choose(m)}
                    style={{
                      minHeight: touchTarget, paddingHorizontal: space.md, paddingVertical: space.sm, borderRadius: radiusControl,
                      borderWidth: 1, justifyContent: 'center',
                      borderColor: selected ? t.accent : m === 'omni' ? t.badBorder : t.border,
                      backgroundColor: selected ? t.accentSoft : t.card, opacity: !owner && !selected ? 0.7 : 1,
                    }}
                  >
                    <Text style={{ color: m === 'omni' ? t.bad : selected ? t.accent : t.text, fontSize: font.md, fontWeight: font.semibold }}>
                      {selected ? `✓ ${MODE_LABELS[m]}` : MODE_LABELS[m]}
                    </Text>
                    <Text style={{ color: t.muted, fontSize: font.xs }}>
                      {m === 'omni' && selected && minutes !== undefined ? `${minutes} min left` : MODE_HINTS[m]}
                    </Text>
                  </Pressable>
                );
              })}
            </View>
          )}
          {confirmOmni && (
            <View testID="omni-confirm" style={{ gap: space.sm }}>
              <Notice tone="bad" text="Omni highlights every screen for 30 minutes. The box records when you turn it on and asks for your passkey." />
              <Button testID="omni-activate" label="Turn on Omni" variant="danger" disabled={modeBusy}
                onPress={() => { setConfirmOmni(false); void setMode('omni'); }} />
              <Button label="Cancel" variant="secondary" onPress={() => setConfirmOmni(false)} />
            </View>
          )}
          {owner && current === 'omni' && (
            <Button testID="omni-end" label="End Omni" variant="danger" disabled={modeBusy} onPress={() => void setMode('end-omni')} />
          )}
          <Button label="Close" variant="secondary" onPress={close} />
        </ScrollView>
      </View>
    </Modal>
  );
}
