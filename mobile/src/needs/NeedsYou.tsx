// SPDX-License-Identifier: Apache-2.0
// The "Needs you" pill and sheet (G1, G1b, D9): a slim pill under the top bar, shown only while something waits, so a
// quiet box costs no screen height. The sheet lists what is waiting; each row opens the full review (the Approvals screen).
import { useMemo, useState } from 'react';
import { Modal, Pressable, ScrollView, Text, View } from 'react-native';
import { useHubData } from '../data';
import { actionTitle, isPending, sortByRecent } from '../lib/approvals';
import { Badge, Button, H2, P } from '../ui/bits';
import { font, radius, space, touchTarget, useTheme } from '../ui/theme';

export function NeedsYouPill({ review }: { review: (id?: string) => void }) {
  const t = useTheme();
  const { pendingCount, actions } = useHubData();
  const [open, setOpen] = useState(false);
  const pending = useMemo(() => sortByRecent((actions ?? []).filter(isPending)), [actions]);
  const close = () => setOpen(false);
  const go = (id?: string) => { close(); review(id); };
  return (
    <>
      {pendingCount > 0 && (
        <Pressable
          testID="tab-needs-you"
          accessibilityRole="button"
          accessibilityLabel={`${pendingCount} need you. Review`}
          onPress={() => setOpen(true)}
          style={{
            minHeight: touchTarget, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between',
            paddingHorizontal: space.lg, backgroundColor: t.card, borderBottomWidth: 1, borderBottomColor: t.border,
          }}
        >
          <Text style={{ color: t.action, fontSize: font.md, fontWeight: font.semibold }}>
            {`${pendingCount} ${pendingCount === 1 ? 'needs' : 'need'} you`}
          </Text>
          <Text style={{ color: t.muted, fontSize: font.md }}>Review ›</Text>
        </Pressable>
      )}
      <Modal visible={open} transparent animationType="slide" onRequestClose={close}>
        <Pressable accessibilityLabel="Close Needs you" onPress={close} style={{ flex: 1, backgroundColor: '#00000066' }} />
        <View testID="needs-you-sheet" style={{
          maxHeight: '70%', backgroundColor: t.bg, padding: space.lg, gap: space.md,
          borderTopLeftRadius: radius, borderTopRightRadius: radius,
        }}>
          <H2>Needs you</H2>
          {actions === undefined && <P muted>Requests are not available to this sign-in.</P>}
          {actions !== undefined && pending.length === 0 && <P muted>Nothing is waiting for you.</P>}
          <ScrollView contentContainerStyle={{ gap: space.sm }}>
            {pending.map((a) => (
              <Pressable key={a.id} testID={`needs-you-${a.id}`} accessibilityRole="button"
                accessibilityLabel={`Review ${actionTitle(a)}`} onPress={() => go(a.id)}
                style={{ minHeight: touchTarget, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: space.sm }}>
                <Text style={{ color: t.text, fontSize: font.md, flexShrink: 1 }}>{actionTitle(a)}</Text>
                <Badge label="Review" tone="info" />
              </Pressable>
            ))}
          </ScrollView>
          <Button testID="needs-you-open" label="Open all requests" variant={pending.length ? 'primary' : 'secondary'} onPress={() => go()} />
          <Button label="Close" variant="secondary" onPress={close} />
        </View>
      </Modal>
    </>
  );
}
