// SPDX-License-Identifier: Apache-2.0
import { useState } from 'react';
import { Linking, Platform, ScrollView, Text } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import type { UpdateNeeded } from '../lib/protocol';
import { Button, Notice, P } from '../ui/bits';
import { font, space, useTheme } from '../ui/theme';

const ANDROID_RELEASES = 'https://github.com/onemindos/ONEMINDOS/releases';

/** Shown instead of every screen when the hub no longer serves this app's protocol generation. */
export function UpdateNeededScreen({ state }: { state: UpdateNeeded }) {
  const t = useTheme();
  const [details, setDetails] = useState(false);
  const [linkFailed, setLinkFailed] = useState(false);
  const supported = state.min === state.max ? state.min : `${state.min}–${state.max}`;

  return (
    <SafeAreaView testID="update-needed" accessibilityRole="alert" style={{ flex: 1, backgroundColor: t.bg }}>
      <ScrollView contentContainerStyle={{ flexGrow: 1, justifyContent: 'center', padding: space.xl, gap: space.md }}>
        <Text accessibilityRole="header" style={{ color: t.text, fontSize: font.xl, fontWeight: font.semibold }}>Update needed</Text>
        <P>Update the OneMind app to connect to this box.</P>
        {Platform.OS === 'android' ? (
          <>
            <P muted>If you installed an APK, use your APK updater or download a newer APK signed with the same key from OneMind releases.</P>
            <Button label="Open OneMind releases" onPress={() => {
              setLinkFailed(false);
              void Linking.openURL(ANDROID_RELEASES).catch(() => setLinkFailed(true));
            }} />
            {linkFailed && <Notice text="Open github.com/onemindos/ONEMINDOS/releases in your browser." />}
            <P muted>If you installed OneMind from an app store, update it there. Then reopen OneMind.</P>
          </>
        ) : (
          <P muted>Update OneMind from the App Store or the source you installed it from, then reopen it.</P>
        )}
        <Button label={details ? 'Hide support details' : 'Show support details'} variant="secondary" onPress={() => setDetails(!details)} />
        {details && <P muted small>App protocol {state.sent}. Box supports protocol {supported}.</P>}
      </ScrollView>
    </SafeAreaView>
  );
}
