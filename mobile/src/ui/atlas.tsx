// SPDX-License-Identifier: Apache-2.0
// The shared Atlas phone pieces for built-in app screens (G6): an empty state, a search field, a list row and a
// labelled text field. Every app's list, detail and edit screen is made of these, so Notes, Calendar, Contacts,
// Boards and the rest look and behave alike.
import type { ReactNode } from 'react';
import { Pressable, Text, TextInput, View } from 'react-native';
import { Card, P } from './bits';
import { font, radiusControl, space, touchTarget, useTheme } from './theme';

/** Says what is missing and what to do about it. Never shows sample content. */
export function EmptyState({ title, hint, children, testID }: { title: string; hint?: string; children?: ReactNode; testID?: string }) {
  const t = useTheme();
  return (
    <View testID={testID} accessibilityRole="summary" style={{ alignItems: 'center', gap: space.sm, paddingVertical: space.xl }}>
      <Text style={{ color: t.text, fontSize: font.lg, fontWeight: font.semibold, textAlign: 'center' }}>{title}</Text>
      {hint ? <Text style={{ color: t.muted, fontSize: font.md, textAlign: 'center' }}>{hint}</Text> : null}
      {children}
    </View>
  );
}

export function useInputStyle() {
  const t = useTheme();
  return { color: t.text, borderColor: t.border, borderWidth: 1, borderRadius: radiusControl, paddingHorizontal: space.md, paddingVertical: space.sm, minHeight: touchTarget, fontSize: font.md };
}

export function SearchField({ value, onChangeText, label = 'Search' }: { value: string; onChangeText: (v: string) => void; label?: string }) {
  const t = useTheme();
  return (
    <TextInput accessibilityLabel={label} placeholder={label} placeholderTextColor={t.muted} value={value} onChangeText={onChangeText}
      autoCapitalize="none" autoCorrect={false} returnKeyType="search" clearButtonMode="while-editing" style={useInputStyle()} />
  );
}

export function Field({ label, value, onChangeText, multiline, maxLength, hint }: {
  label: string; value: string; onChangeText: (v: string) => void; multiline?: boolean; maxLength?: number; hint?: string;
}) {
  const t = useTheme();
  const base = useInputStyle();
  return (
    <View style={{ gap: space.xs }}>
      <Text style={{ color: t.text, fontWeight: font.semibold }}>{label}</Text>
      <TextInput accessibilityLabel={label} value={value} onChangeText={onChangeText} multiline={multiline} maxLength={maxLength}
        textAlignVertical={multiline ? 'top' : 'center'} style={[base, multiline ? { minHeight: 160 } : null]} />
      {hint ? <P muted small>{hint}</P> : null}
    </View>
  );
}

/** One tappable record in a list: a title, an optional second line and optional trailing text. */
export function ListRow({ title, detail, trailing, onPress, testID }: { title: string; detail?: string; trailing?: ReactNode; onPress: () => void; testID?: string }) {
  return (
    <Pressable testID={testID} accessibilityRole="button" accessibilityLabel={title} onPress={onPress}>
      <Card>
        <View style={{ flexDirection: 'row', alignItems: 'center', gap: space.sm }}>
          <View style={{ flex: 1, gap: 2 }}>
            <P>{title}</P>
            {detail ? <P muted small>{detail}</P> : null}
          </View>
          {trailing}
        </View>
      </Card>
    </Pressable>
  );
}
