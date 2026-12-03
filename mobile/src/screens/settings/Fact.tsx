// SPDX-License-Identifier: Apache-2.0
// One line of a hub page: a label and what the box says, read from one route. Never a guess: a route the box
// does not serve says "Not offered", and an owner-only one says "Owner only".
import { Text, View } from 'react-native';
import { useHubRead } from '../../lib/hubRead';
import { s } from '../../ui/bits';
import { font, useTheme } from '../../ui/theme';

export function Fact({ label, path, op, show }: { label: string; path: string; op?: string; show: (data: unknown) => string | undefined }) {
  const t = useTheme();
  const r = useHubRead(path, op);
  const text =
    r.state === 'loading' ? 'Checking…'
    : r.state === 'forbidden' ? 'Owner only'
    : r.state === 'absent' ? 'Not offered by this box'
    : r.state === 'error' ? 'Could not read'
    : (show(r.data) ?? 'Unknown');
  return (
    <View style={[s.row, { minHeight: 48, alignItems: 'center' }]} testID={`fact-${label}`}>
      <Text style={{ color: t.text, fontSize: font.md, flexShrink: 1 }}>{label}</Text>
      <Text style={{ color: t.muted, fontSize: font.sm, flexShrink: 1, textAlign: 'right' }}>{text}</Text>
    </View>
  );
}
