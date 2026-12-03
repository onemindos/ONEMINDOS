// SPDX-License-Identifier: Apache-2.0
import { useNavigation } from '@react-navigation/native';
import { Pressable, Text, View } from 'react-native';
import { radiusControl, space, useTheme } from '../ui/theme';
import { useSyncOptional, type SyncState } from './SyncProvider';

/** The one line every screen shows when the phone and the box are not in step; nothing when they are. */
export function SyncBanner() {
  const sync = useSyncOptional();
  return sync?.ready ? <Line sync={sync} /> : null;
}

function Line({ sync }: { sync: SyncState }) {
  const t = useTheme();
  const nav = useNavigation();
  const decide = sync.conflicts.length + sync.rejected.length;
  if (sync.online && decide === 0) return null;
  const parts: string[] = [];
  if (!sync.online) parts.push(sync.waiting ? `Offline. ${sync.waiting} ${sync.waiting === 1 ? 'change is' : 'changes are'} saved on this phone and will go to your box when it is reachable.` : 'Offline. What you see is saved on this phone.');
  if (sync.conflicts.length) parts.push(`${sync.conflicts.length} ${sync.conflicts.length === 1 ? 'change needs' : 'changes need'} your decision.`);
  if (sync.rejected.length) parts.push(`${sync.rejected.length} ${sync.rejected.length === 1 ? 'change was' : 'changes were'} refused by the box.`);
  return (
    <Pressable testID="sync-banner" accessibilityRole="button" accessibilityLabel={parts.join(' ')} onPress={() => nav.navigate('Sync' as never)}>
      <View style={{ padding: space.md, borderRadius: radiusControl, borderWidth: 1, gap: 2, backgroundColor: t.warnBg, borderColor: t.warnBorder }}>
        <Text style={{ color: t.warn }}>{parts.join(' ')}</Text>
        <Text style={{ color: t.warn, fontWeight: '600' }}>Open sync</Text>
      </View>
    </Pressable>
  );
}
