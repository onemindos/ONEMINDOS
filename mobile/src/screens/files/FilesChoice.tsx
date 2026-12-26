// SPDX-License-Identifier: Apache-2.0
import { Pressable, Text } from 'react-native';
import { s } from '../../ui/bits';
import { font, useTheme } from '../../ui/theme';

/** One choice in the Files management sections, trash scopes or app password grants. */
export function FilesChoice({ label, selected, onPress, testID }: {
  label: string;
  selected: boolean;
  onPress: () => void;
  testID: string;
}) {
  const t = useTheme();
  return (
    <Pressable
      testID={testID}
      accessibilityRole="button"
      accessibilityState={{ selected }}
      onPress={onPress}
      style={({ pressed }) => [s.btn, {
        backgroundColor: selected ? t.accentSoft : t.card,
        borderColor: selected ? t.accent : t.borderStrong,
        borderWidth: selected ? 2 : 1,
        opacity: pressed ? 0.85 : 1,
      }]}
    >
      <Text style={{ color: t.text, fontSize: font.sm, fontWeight: selected ? font.bold : font.semibold }}>{label}</Text>
    </Pressable>
  );
}
