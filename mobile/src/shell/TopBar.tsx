// SPDX-License-Identifier: Apache-2.0
// The top bar on the root of every tab (G1b, PHONE-AUDIT section 4): the box and how it is reached on the left, the
// mode chip and red Stop (G1d, G1c) and the person's avatar on the right, and the Needs you pill underneath only
// while something waits. The chip and Stop appear only when the box serves them, never as a stub. Search (G1g) joins
// the same row in its own change.
import { useNavigation, type NavigationProp } from '@react-navigation/native';
import { useState, type ReactNode } from 'react';
import { Modal, Pressable, ScrollView, Text, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { BoxesSection } from '../boxes/BoxesSection';
import { useHubData, useNow } from '../data';
import { connectionPath, hubReachability, type PathKind } from '../lib/path';
import { formatAgo } from '../lib/time';
import type { RootParams } from '../nav';
import { NeedsYouPill } from '../needs/NeedsYou';
import { useSession, useSignedIn } from '../session';
import { ModeChip } from './ModeChip';
import { StopButton } from './StopButton';
import { Button, H2, P } from '../ui/bits';
import { font, radius, space, touchTarget, useTheme, type Palette } from '../ui/theme';

/** Green on the home network, blue on the mesh, amber on the internet address, grey when unknown or unreachable. */
function dotColor(kind: PathKind, connected: boolean, t: Palette): string {
  if (!connected) return t.muted;
  return { lan: t.ok, mesh: t.info, outside: t.warn, unknown: t.muted }[kind];
}

export function BoxButton() {
  const t = useTheme();
  const now = useNow();
  const { connection } = useSignedIn();
  const { boxes } = useSession();
  const { instance, lastSeenBox, error, fetchedAt } = useHubData();
  const [open, setOpen] = useState(false);
  const path = connectionPath(connection.hubUrl);
  const reachability = hubReachability(error !== undefined, fetchedAt);
  const offline = reachability === 'offline';
  const here = boxes.find((b) => { try { return new URL(b.hubUrl).origin === new URL(connection.hubUrl).origin; } catch { return false; } });
  const name = lastSeenBox?.name ?? instance?.name ?? here?.label ?? 'Your box';
  const seenAt = lastSeenBox?.at ?? fetchedAt;
  const lastSeen = offline && seenAt !== undefined ? formatAgo(Math.max(0, Math.floor((now - seenAt) / 1000))) : undefined;
  const state = offline
    ? `not reachable${lastSeen ? `, last seen ${lastSeen}` : ''}`
    : reachability === 'checking' ? 'checking connection' : path.label;
  return (
    <>
      <Pressable
        testID="box-button"
        accessibilityRole="button"
        accessibilityLabel={`${name}, ${state}. Switch or add a box`}
        onPress={() => setOpen(true)}
        style={{ minHeight: touchTarget, flexDirection: 'row', alignItems: 'center', gap: space.sm, flexShrink: 1 }}
      >
        <View testID="path-dot" style={{ width: 10, height: 10, borderRadius: 5, backgroundColor: dotColor(path.kind, reachability === 'connected', t) }} />
        <View style={{ flexShrink: 1 }}>
          <Text numberOfLines={1} style={{ color: t.text, fontSize: font.md, fontWeight: font.semibold }}>{name}</Text>
          {lastSeen && <Text style={{ color: t.muted, fontSize: font.xs }}>Last seen {lastSeen}</Text>}
        </View>
        <Text style={{ color: t.muted, fontSize: font.sm }}>▾</Text>
      </Pressable>
      <Modal visible={open} transparent animationType="slide" onRequestClose={() => setOpen(false)}>
        <Pressable accessibilityLabel="Close boxes" onPress={() => setOpen(false)} style={{ flex: 1, backgroundColor: '#00000066' }} />
        <View testID="box-sheet" style={{ maxHeight: '75%', backgroundColor: t.bg, padding: space.lg, gap: space.md, borderTopLeftRadius: radius, borderTopRightRadius: radius }}>
          <H2>Your boxes</H2>
          <P muted small>{reachability === 'connected' ? `${path.label}. ${path.detail}` : `This box is ${state}.`}</P>
          <ScrollView contentContainerStyle={{ gap: space.md }}>
            <BoxesSection canAdd />
          </ScrollView>
          <Button label="Close" variant="secondary" onPress={() => setOpen(false)} />
        </View>
      </Modal>
    </>
  );
}

export function AvatarButton() {
  const t = useTheme();
  const nav = useNavigation<NavigationProp<RootParams>>();
  const { me } = useSignedIn();
  const profile = me && 'display_name' in me && typeof me.display_name === 'string' ? me.display_name.trim() : '';
  const name = profile || me?.principal.display_name?.trim();
  return (
    <Pressable
      testID="avatar"
      accessibilityRole="button"
      accessibilityLabel={name ? `${name}: you and your box` : 'You and your box'}
      onPress={() => nav.navigate('Tabs', { screen: 'Me' })}
      style={{ width: touchTarget, minHeight: touchTarget, alignItems: 'center', justifyContent: 'center' }}
    >
      <View style={{ backgroundColor: t.raised, borderRadius: 18, width: 36, height: 36, alignItems: 'center', justifyContent: 'center' }}>
        <Text style={{ color: t.text, fontWeight: font.bold, fontSize: font.sm }}>{name ? Array.from(name)[0]?.toLocaleUpperCase() : '♙'}</Text>
      </View>
    </Pressable>
  );
}

export function TopBar({ children }: { children?: ReactNode }) {
  const t = useTheme();
  const nav = useNavigation<NavigationProp<RootParams>>();
  const insets = useSafeAreaInsets();
  return (
    <View testID="top-bar" style={{ backgroundColor: t.card, paddingTop: insets.top }}>
      <View style={{ minHeight: touchTarget, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingLeft: space.lg, paddingRight: space.sm, borderBottomWidth: 1, borderBottomColor: t.border }}>
        {children}
        <BoxButton />
        <View style={{ flex: 1 }} />
        <ModeChip />
        <StopButton />
        <AvatarButton />
      </View>
      <NeedsYouPill review={(id) => nav.navigate('Tabs', { screen: 'Approvals', params: id ? { id, reviewKey: Date.now() } : undefined })} />
    </View>
  );
}
