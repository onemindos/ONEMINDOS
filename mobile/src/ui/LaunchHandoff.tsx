// SPDX-License-Identifier: Apache-2.0
import * as SplashScreen from 'expo-splash-screen';
import { useEffect, useState, type ReactNode } from 'react';
import { AccessibilityInfo, ActivityIndicator, Image, StyleSheet, View } from 'react-native';

// Expo must receive this before the first React render.
const holdNativeSplash = SplashScreen.preventAutoHideAsync().catch(() => false);
const startedAt = performance.now();
export const NATIVE_SPLASH_LIMIT_MS = 2500;
export const APP_LAUNCH_LIMIT_MS = 10_000;
let dismissing: Promise<void> | undefined;
let launchFinished = false;

function dismissNativeSplash(): Promise<void> {
  return (dismissing ??= holdNativeSplash.then(() => SplashScreen.hideAsync()).catch(() => undefined));
}

/** Keep the centre mark in place while native startup hands off to React. */
export function LaunchHandoff({ waiting = false, children }: { waiting?: boolean; children?: ReactNode }) {
  const [finished, setFinished] = useState(() => launchFinished);
  useEffect(() => {
    if (finished) return;
    let active = true;
    const reveal = () => {
      if (!active) return;
      launchFinished = true;
      setFinished(true);
    };
    const elapsed = performance.now() - startedAt;
    const nativeTimer = setTimeout(() => { void dismissNativeSplash(); }, Math.max(0, NATIVE_SPLASH_LIMIT_MS - elapsed));
    const appTimer = setTimeout(() => {
      // Repeated refreshes can supersede each other. Navigation must work while the data is still loading.
      void dismissNativeSplash();
      reveal();
    }, Math.max(0, APP_LAUNCH_LIMIT_MS - elapsed));
    if (!waiting) void dismissNativeSplash().then(reveal);
    return () => {
      active = false;
      clearTimeout(nativeTimer);
      clearTimeout(appTimer);
    };
  }, [finished, waiting]);
  return finished ? <>{children}</> : <LaunchLoader />;
}

export function LaunchLoader() {
  const [reduceMotion, setReduceMotion] = useState(true);
  useEffect(() => {
    let active = true;
    let changed = false;
    const sub = AccessibilityInfo.addEventListener('reduceMotionChanged', (enabled) => {
      changed = true;
      setReduceMotion(enabled);
    });
    void AccessibilityInfo.isReduceMotionEnabled().then((enabled) => {
      if (active && !changed) setReduceMotion(enabled);
    }).catch(() => undefined);
    return () => {
      active = false;
      sub.remove();
    };
  }, []);

  return (
    <View testID="launch-loader" style={styles.frame} accessible accessibilityRole="progressbar" accessibilityLabel="Opening OneMind" accessibilityState={{ busy: true }}>
      <Image testID="launch-mark" source={require('../../assets/brand/mark-on-dark-256.png')} resizeMode="contain" style={styles.mark} />
      <View style={styles.indicator}>
        {reduceMotion ? <View testID="launch-still" style={styles.still} /> : <ActivityIndicator testID="launch-spinner" color="#A6A7AC" />}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  frame: { flex: 1, justifyContent: 'center', alignItems: 'center', backgroundColor: '#000000' },
  mark: { width: 88, height: 88 },
  indicator: { position: 'absolute', top: '50%', marginTop: 56, alignItems: 'center', justifyContent: 'center', width: 24, height: 24 },
  still: { width: 24, height: 2, borderRadius: 1, backgroundColor: '#A6A7AC' },
});
