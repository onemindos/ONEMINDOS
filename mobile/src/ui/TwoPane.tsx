// SPDX-License-Identifier: Apache-2.0
// N3: a list on the left and the chosen item's detail on the right, like the hub. Each pane scrolls with the
// page (the parent screen already scrolls), so a screen reader reads the list first and then the detail, in
// that order. Callers render the single-column layout themselves when `useTwoPane()` is false.
import type { ReactNode } from 'react';
import { View } from 'react-native';
import { space } from './theme';

export function TwoPane({ list, detail, testID }: { list: ReactNode; detail: ReactNode; testID?: string }) {
  return (
    <View testID={testID} style={{ flexDirection: 'row', alignItems: 'flex-start', gap: space.lg }}>
      <View testID={testID && `${testID}-list`} style={{ flexBasis: 300, flexGrow: 1, flexShrink: 1, maxWidth: 400, gap: space.sm }}>{list}</View>
      <View testID={testID && `${testID}-detail`} style={{ flexBasis: 0, flexGrow: 2, flexShrink: 1, minWidth: 0, gap: space.md }}>{detail}</View>
    </View>
  );
}
