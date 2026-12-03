// SPDX-License-Identifier: Apache-2.0
// UMB-P07 + "theme from the box": the look the person chose, kept on the hub and shared with their desktop, plus
// this phone's own override (dark mode, larger text) that never leaves the phone.
import { useState } from 'react';
import { View } from 'react-native';
import { usePrefs } from '../prefs';
import { Button, Card, H2, Notice, P, Row, s } from '../ui/bits';
import { TEXT_SCALES, type DeviceScheme } from '../ui/theme';

const CHOICES = [
  { id: 'system', label: 'Match phone' },
  { id: 'light', label: 'Light' },
  { id: 'dark', label: 'Dark' },
] as const;

const THIS_PHONE: { id: DeviceScheme; label: string }[] = [
  { id: 'box', label: 'Follow my box' },
  { id: 'system', label: 'Follow phone dark mode' },
  { id: 'light', label: 'Always light' },
  { id: 'dark', label: 'Always dark' },
];

const SIZES: Record<(typeof TEXT_SCALES)[number], string> = { 1: 'Standard', 1.15: 'Large', 1.3: 'Larger' };

export function AppearanceSection() {
  const { served, theme, setTheme, appearance, device, setDevice } = usePrefs();
  const [error, setError] = useState<string>();
  return (
    <>
      <H2>Appearance</H2>
      {served ? (
        <Card>
          <P muted small>Kept on your box, so your phone and your desktop look the same.</P>
          <View style={s.wrap}>
            {CHOICES.map((c) => (
              <Button
                key={c.id}
                testID={`theme-${c.id}`}
                selected={theme === c.id}
                variant={theme === c.id ? 'primary' : 'secondary'}
                label={c.label}
                onPress={() => void setTheme(c.id).then(setError)}
              />
            ))}
          </View>
          {appearance ? (
            <Row label="Accent from your box" value={appearance.accent.source === 'chosen' ? appearance.accent.name : `${appearance.accent.name} (box default)`} />
          ) : null}
          {error ? <Notice tone="bad" text={error} /> : null}
        </Card>
      ) : null}
      <Card>
        <P muted small>Only on this phone. Your box and your other devices keep their own look.</P>
        <View style={s.wrap}>
          {THIS_PHONE.map((c) => (
            <Button
              key={c.id}
              testID={`device-scheme-${c.id}`}
              selected={device.scheme === c.id}
              variant={device.scheme === c.id ? 'primary' : 'secondary'}
              label={c.label}
              onPress={() => setDevice({ scheme: c.id })}
            />
          ))}
        </View>
        <P muted small>Text size in OneMind</P>
        <View style={s.wrap}>
          {TEXT_SCALES.map((n) => (
            <Button
              key={n}
              testID={`text-scale-${n}`}
              selected={device.textScale === n}
              variant={device.textScale === n ? 'primary' : 'secondary'}
              label={SIZES[n]}
              onPress={() => setDevice({ textScale: n })}
            />
          ))}
        </View>
      </Card>
    </>
  );
}
