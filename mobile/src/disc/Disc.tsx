// SPDX-License-Identifier: Apache-2.0
// P1: the disc itself. A white disc with the OneMind mark inside a thin ring; the ring is how the box breathes.
// Shape plus colour, never a number. Motion is calm (nothing faster than once a second, nothing bounces), runs only
// while the app is in front, and stops with the OS reduced-motion setting and in low-power mode, when the shape
// cue and the word under the disc carry the state instead.
import { useEffect, useMemo, useRef, useState } from 'react';
import { AccessibilityInfo, Animated, AppState, Easing, Image, Pressable, Text, Vibration, View, type GestureResponderEvent } from 'react-native';
import Svg, { Circle, Rect } from 'react-native-svg';
import { font, useIsDark, useTheme, type Palette } from '../ui/theme';

const MARK = { light: require('../../assets/brand/mark-color-256.png'), dark: require('../../assets/brand/mark-on-dark-256.png') };
import { DISC_INFO, discCaption, discLabel, discOpacity, type DiscDetail, type DiscMode, type DiscState, type DiscTone } from './discState';

export const DISC_SIZE = 56;
const RING = 4;

function toneColor(t: Palette, tone: DiscTone): string {
  switch (tone) {
    case 'danger': return t.danger;
    case 'warn': return t.warn;
    case 'agent': return t.agent;
    case 'accent': return t.accent;
    case 'neutral': return t.borderStrong;
  }
}

/** True while the OS asks for reduced motion or low-power mode is on. Both stop every animation. */
export function useCalmOnly(): { reducedMotion: boolean; animate: boolean } {
  const [reduced, setReduced] = useState(false);
  const [lowPower, setLowPower] = useState(false);
  const [active, setActive] = useState(AppState.currentState !== 'background');
  useEffect(() => {
    let live = true;
    void AccessibilityInfo.isReduceMotionEnabled().then((v) => live && setReduced(v), () => undefined);
    const sub = AccessibilityInfo.addEventListener('reduceMotionChanged', setReduced);
    const app = AppState.addEventListener('change', (s) => setActive(s === 'active'));
    let battery: { remove?: () => void } | undefined;
    try {
      // eslint-disable-next-line @typescript-eslint/no-require-imports
      const Battery = require('expo-battery') as typeof import('expo-battery');
      void Battery.isLowPowerModeEnabledAsync().then((v) => live && setLowPower(v), () => undefined);
      battery = Battery.addLowPowerModeListener(({ lowPowerMode }) => setLowPower(lowPowerMode));
    } catch {
      // No battery module (a test, or a platform without it): animation follows reduced motion only.
    }
    return () => {
      live = false;
      sub.remove();
      app.remove();
      battery?.remove?.();
    };
  }, []);
  return { reducedMotion: reduced, animate: !reduced && !lowPower && active };
}

export interface DiscProps {
  state: DiscState;
  detail?: DiscDetail;
  mode?: DiscMode;
  /** 0..1, for Moving in. */
  progress?: number;
  /** 0..1 voice level, for Listening. */
  level?: number;
  /** Set false to draw the shape only (tests, previews). The OS settings can also turn it off. */
  animated?: boolean;
  /** One light tick when the state becomes Something waits or Stopped. Off from You > Accessibility. */
  haptics?: boolean;
  onPress?: (e: GestureResponderEvent) => void;
  onLongPress?: (e: GestureResponderEvent) => void;
  testID?: string;
  selected?: boolean;
}

/** The ring, drawn from the state's shape cue. */
function Ring({ state, color, size, progress, level }: { state: DiscState; color: string; size: number; progress: number; level: number }) {
  const t = useTheme();
  const info = DISC_INFO[state];
  const r = (size - RING) / 2;
  const c = size / 2;
  const len = 2 * Math.PI * r;
  const common = { cx: c, cy: c, r, fill: 'none', stroke: color, strokeWidth: RING, strokeLinecap: 'round' as const };
  // Everything starts at the top: rotate -90 degrees so dashes begin at 12 o'clock.
  const top = `rotate(-90 ${c} ${c})`;
  switch (info.shape) {
    case 'gap':
      return <Circle {...common} strokeDasharray={`${len * 0.82} ${len * 0.18}`} transform={`rotate(110 ${c} ${c})`} />;
    case 'travelling-arc':
      return (
        <>
          <Circle {...common} strokeOpacity={0.25} />
          <Circle {...common} strokeDasharray={`${len * 0.2} ${len * 0.8}`} transform={top} />
        </>
      );
    case 'dotted-ring':
      return <Circle {...common} strokeDasharray={`0.1 ${len / 14}`} strokeWidth={RING + 1} transform={top} />;
    case 'partial-arc':
      return (
        <>
          <Circle {...common} strokeOpacity={0.2} />
          <Circle {...common} strokeDasharray={`${len * Math.min(1, Math.max(0.04, progress))} ${len}`} transform={top} />
        </>
      );
    case 'swelling':
      return <Circle {...common} strokeWidth={RING + Math.round(Math.min(1, Math.max(0, level)) * 4)} />;
    case 'square-notch':
      return (
        <>
          <Circle {...common} />
          {/* The notch: a square at 12 o'clock, cut in the disc's own colour so the shape reads without colour. */}
          <Rect x={c - 3} y={0} width={6} height={RING + 3} fill={t.card} />
        </>
      );
    case 'dot':
      return (
        <>
          <Circle {...common} strokeOpacity={0.55} />
          <Circle cx={c} cy={RING / 2} r={RING} fill={color} />
        </>
      );
    case 'plain':
      return <Circle {...common} />;
  }
}

export function Disc({ state, detail, mode, progress = 0, level = 0, animated = true, haptics = true, onPress, onLongPress, testID = 'disc', selected }: DiscProps) {
  const t = useTheme();
  const dark = useIsDark();
  const { reducedMotion, animate } = useCalmOnly();
  const info = DISC_INFO[state];
  const color = toneColor(t, info.tone);
  const spin = useRef(new Animated.Value(0)).current;
  const breath = useRef(new Animated.Value(1)).current;
  const going = animated && animate;

  // The sweep (Answering) and the orbit (AI working) turn slowly; Something waits breathes every 4 seconds.
  useEffect(() => {
    spin.setValue(0);
    breath.setValue(1);
    if (!going) return;
    let anim: Animated.CompositeAnimation | undefined;
    if (state === 'answering' || state === 'ai-working') {
      anim = Animated.loop(Animated.timing(spin, { toValue: 1, duration: state === 'answering' ? 2400 : 9000, easing: Easing.linear, useNativeDriver: true }));
    } else if (state === 'waits') {
      anim = Animated.loop(Animated.sequence([
        Animated.timing(breath, { toValue: 0.45, duration: 2000, easing: Easing.inOut(Easing.ease), useNativeDriver: true }),
        Animated.timing(breath, { toValue: 1, duration: 2000, easing: Easing.inOut(Easing.ease), useNativeDriver: true }),
      ]));
    }
    anim?.start();
    return () => anim?.stop();
  }, [state, going, spin, breath]);

  // One light tick when the state turns into Something waits or Stopped while the app is open, never repeated.
  const prev = useRef<DiscState | undefined>(undefined);
  useEffect(() => {
    const was = prev.current;
    prev.current = state;
    if (haptics && was !== undefined && was !== state && (state === 'waits' || state === 'stopped')) Vibration.vibrate(10);
  }, [state, haptics]);

  const rotate = useMemo(() => spin.interpolate({ inputRange: [0, 1], outputRange: ['0deg', '360deg'] }), [spin]);
  const caption = discCaption(state, reducedMotion);
  return (
    <Pressable
      testID={testID}
      accessibilityRole="button"
      accessibilityLabel={discLabel(state, detail)}
      accessibilityState={{ selected }}
      onPress={onPress}
      onLongPress={onLongPress}
      delayLongPress={450}
      style={{ alignItems: 'center', justifyContent: 'center', minWidth: 64, minHeight: 48 }}
    >
      <View style={{ width: DISC_SIZE, height: DISC_SIZE, opacity: discOpacity(mode) }}>
        <View
          style={{
            position: 'absolute', left: RING + 2, top: RING + 2, right: RING + 2, bottom: RING + 2, borderRadius: DISC_SIZE,
            backgroundColor: t.card, alignItems: 'center', justifyContent: 'center', borderWidth: 1, borderColor: t.border,
          }}
        >
          <Image accessible={false} source={dark ? MARK.dark : MARK.light} style={{ width: 26, height: 26 }} />
        </View>
        <Animated.View style={{ position: 'absolute', left: 0, top: 0, right: 0, bottom: 0, opacity: breath, transform: [{ rotate }] }} pointerEvents="none">
          <Svg width={DISC_SIZE} height={DISC_SIZE} accessible={false}>
            <Ring state={state} color={color} size={DISC_SIZE} progress={progress} level={level} />
          </Svg>
        </Animated.View>
        {/* Omni adds a thin red tick on the outer edge (the hub's mode chip does the same). */}
        {mode === 'omni' && <View testID={`${testID}-omni`} style={{ position: 'absolute', top: -2, left: DISC_SIZE / 2 - 1, width: 2, height: 5, backgroundColor: t.danger }} />}
      </View>
      <Text accessible={false} style={{ color: t.muted, fontSize: font.xs }} testID={`${testID}-caption`}>{caption}</Text>
    </Pressable>
  );
}
