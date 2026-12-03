// SPDX-License-Identifier: Apache-2.0
import * as QuickActions from 'expo-quick-actions';
import { useEffect } from 'react';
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
    return () => sub.remove();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
}
