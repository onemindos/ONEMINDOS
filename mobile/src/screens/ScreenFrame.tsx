// SPDX-License-Identifier: Apache-2.0
import type { ReactNode } from 'react';
import { View } from 'react-native';
import { H1, Loading, Screen } from '../ui/bits';

/** Keep the destination's surface and heading mounted while its content is loading. */
export function ScreenFrame({ title, testID, loading, children }: {
  title: string;
  testID: string;
  loading?: string;
  children?: ReactNode;
}) {
  return (
    <Screen testID={testID}>
      <H1>{title}</H1>
      {loading ? (
        <View accessible accessibilityRole="progressbar" accessibilityLabel={`Loading ${loading}`} accessibilityLiveRegion="polite">
          <Loading what={loading} />
        </View>
      ) : children}
    </Screen>
  );
}
