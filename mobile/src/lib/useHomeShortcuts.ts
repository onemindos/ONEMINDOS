// SPDX-License-Identifier: Apache-2.0
import * as QuickActions from 'expo-quick-actions';
import { useEffect } from 'react';
import { Linking } from 'react-native';
import { parseIntentLink, parseLegacySpaceLink } from './intents';
import { publishShortcuts, targetFor, type Target } from './homeScreen';

/** Publish the app shortcuts once, and open the one that launched the app or is tapped while it runs. */
export function useHomeShortcuts(open: (t: Target) => void) {
  useEffect(() => { void publishShortcuts(); }, []);
  useEffect(() => {
    const first = targetFor(QuickActions.initial?.id);
    if (first) open(first);
    const sub = QuickActions.addListener((a) => {
      const t = targetFor(a?.id);
      if (t) open(t);
    });
    // Tile, notification and assistant links (N2): open the hold sheet, the Ask tab or the review list.
    const intent = (url: string | null | undefined) => {
      const space = parseLegacySpaceLink(url);
      if (space) {
        open({ name: 'Tabs', params: { screen: 'Spaces', params: { space } } });
        return;
      }
      const kind = parseIntentLink(url);
      const t = kind === 'stop' ? targetFor('stop') : kind === 'ask' ? { name: 'Tabs', params: { screen: 'Ask' } } as const
        : kind === 'needs-you' ? targetFor('needs-you') : undefined;
      if (t) open(t);
    };
    void Linking.getInitialURL().then(intent).catch(() => undefined);
    const link = Linking.addEventListener('url', (e) => intent(e.url));
    return () => { sub.remove(); link.remove(); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
}
