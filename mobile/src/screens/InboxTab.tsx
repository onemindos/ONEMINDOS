// SPDX-License-Identifier: Apache-2.0
// The Inbox tab (G1b): the one place for "the box needs or tells you something". Three segments: Needs you (waiting
// decisions), Alerts (open alerts and notifications) and Activity (every request and its result). The tab badge is
// what waits plus what is unread. Nothing here approves: a request opens its review, where holding and signing happen.
import { useNavigation, useRoute, type NavigationProp, type RouteProp } from '@react-navigation/native';
import { useMemo, useState } from 'react';
import { Pressable, Text, View } from 'react-native';
import { useHubData, useNow } from '../data';
import { actionTitle, isPending, principalLabel, sortByRecent } from '../lib/approvals';
import { formatAgo, secondsSince } from '../lib/time';
import type { InboxSegment, TabParams } from '../nav';
import { Badge, Button, Card, H1, P, Screen } from '../ui/bits';
import { font, space, touchTarget, useTheme } from '../ui/theme';
import { ActivityBody } from './ActivityScreen';
import { InboxBody } from './InboxScreen';

/** What waits in the Inbox: decisions plus unread notifications and open alerts. Undefined when nothing does. */
export function useInboxBadge(): number | undefined {
  const { pendingCount, unreadCount, alerts } = useHubData();
  const n = pendingCount + unreadCount + (alerts ?? []).filter((a) => a.state === 'open').length;
  return n || undefined;
}

function NeedsBody() {
  const t = useTheme();
  const nav = useNavigation<NavigationProp<TabParams>>();
  const now = useNow();
  const { actions, hubOffsetMs } = useHubData();
  const pending = useMemo(() => sortByRecent((actions ?? []).filter(isPending)), [actions]);
  const hubNow = now + (hubOffsetMs ?? 0);
  const review = (id?: string) => nav.navigate('Approvals', id ? { id, reviewKey: Date.now() } : undefined);
  if (actions === undefined) return <P muted>Requests are not available to this sign-in.</P>;
  if (pending.length === 0) return <P muted>Nothing is waiting for you.</P>;
  return (
    <>
      {pending.map((a) => (
        <Pressable key={a.id} testID={`inbox-needs-${a.id}`} accessibilityRole="button" accessibilityLabel={`Review ${actionTitle(a)}`} onPress={() => review(a.id)}>
          <Card>
            <View style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', gap: space.sm }}>
              <Text style={{ flexShrink: 1, fontSize: font.md, fontWeight: font.semibold, color: t.text }}>{actionTitle(a)}</Text>
              <Badge label="Review" tone="info" />
            </View>
            <P muted small>{principalLabel(a.requested_by)} · {formatAgo(secondsSince(a.created_at ?? '', hubNow))}</P>
          </Card>
        </Pressable>
      ))}
      <Button testID="inbox-needs-open" label="Open all requests" variant="secondary" onPress={() => review()} />
    </>
  );
}

export function InboxTab() {
  const t = useTheme();
  const params = useRoute<RouteProp<TabParams, 'Inbox'>>().params;
  const { pendingCount, unreadCount, alerts } = useHubData();
  const [picked, setPicked] = useState<{ segment: InboxSegment; from?: InboxSegment }>();
  const open = (alerts ?? []).filter((a) => a.state === 'open').length;
  // A link or a ping names its segment; otherwise show decisions first, then alerts, until the person picks one.
  const segment: InboxSegment =
    (picked && picked.from === params?.segment ? picked.segment : undefined) ??
    params?.segment ??
    (pendingCount > 0 || unreadCount + open === 0 ? 'needs' : 'alerts');
  const tabs: ReadonlyArray<{ id: InboxSegment; label: string; count: number }> = [
    { id: 'needs', label: 'Needs you', count: pendingCount },
    { id: 'alerts', label: 'Alerts', count: unreadCount + open },
    { id: 'activity', label: 'Activity', count: 0 },
  ];
  return (
    <Screen testID="inbox">
      <H1>Inbox</H1>
      <View accessibilityRole="tablist" style={{ flexDirection: 'row', gap: space.sm }}>
        {tabs.map((x) => {
          const on = x.id === segment;
          return (
            <Pressable
              key={x.id}
              testID={`inbox-seg-${x.id}`}
              accessibilityRole="tab"
              accessibilityState={{ selected: on }}
              accessibilityLabel={x.count ? `${x.label}, ${x.count}` : x.label}
              onPress={() => setPicked({ segment: x.id, from: params?.segment })}
              style={{
                minHeight: touchTarget, flex: 1, alignItems: 'center', justifyContent: 'center', borderRadius: 999, borderWidth: 1,
                borderColor: on ? t.accent : t.border, backgroundColor: on ? t.accentSoft : 'transparent',
              }}
            >
              <Text style={{ color: on ? t.accent : t.text, fontSize: font.sm, fontWeight: font.semibold }}>
                {x.count ? `${x.label} ${x.count}` : x.label}
              </Text>
            </Pressable>
          );
        })}
      </View>
      {segment === 'needs' && <NeedsBody />}
      {segment === 'alerts' && <InboxBody />}
      {segment === 'activity' && <ActivityBody />}
    </Screen>
  );
}
