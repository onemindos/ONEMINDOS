// SPDX-License-Identifier: Apache-2.0
// The top bar on the root of every tab (founder decision 2026-12-02, PHONE-AUDIT §4): mode chip on the left, the red
// Stop on the right, so both are one tap away from everywhere. The box and path dot, search and the avatar join this
// bar in G1b; this file is the bar they slot into.
import { View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { space, touchTarget, useTheme } from '../ui/theme';
import { ModeChip, ModeSheet } from './ModeSheet';
import { StopButton, StopSheet } from './StopSheet';

export function TopBar() {
  const t = useTheme();
  const insets = useSafeAreaInsets();
  return (
    <View
      testID="top-bar"
      style={{
        paddingTop: insets.top, paddingHorizontal: space.lg, paddingBottom: space.xs, backgroundColor: t.card,
        borderBottomWidth: 1, borderBottomColor: t.border,
      }}
    >
      <View style={{ minHeight: touchTarget, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: space.sm }}>
        <ModeChip />
        <View style={{ flex: 1 }} />
        <StopButton />
      </View>
    </View>
  );
}

/** The two sheets the top bar opens. Mounted once, beside the tabs, so every tab shares them. */
export function ControlSheets() {
  return (
    <>
      <StopSheet />
      <ModeSheet />
    </>
  );
}
