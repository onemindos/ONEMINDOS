// SPDX-License-Identifier: Apache-2.0
// Me groups the person's settings, inbox, phone and box. The header avatar opens the same screen.
import { useNavigation } from '@react-navigation/native';
import { Pressable, Text, View } from 'react-native';
import { BoxesSection, PathBadge } from '../boxes/BoxesSection';
import { useHubData } from '../data';
import type { RootParams } from '../nav';
import { OP } from '../api/client';
import { useSignedIn } from '../session';
import { useSyncOptional } from '../sync/SyncProvider';
import { Card, H1, H2, P, Screen, s } from '../ui/bits';
import { font, touchTarget, useTheme } from '../ui/theme';
import { useInboxBadge } from './InboxTab';

type Target = Exclude<keyof RootParams, 'Tabs' | 'AppDetail' | 'BuiltinApp' | 'PhotoAlbums' | 'PhotoLibrary' | 'You' | 'Files' | 'FilesManage'> | 'Inbox' | 'Spaces';

function Item({ label, detail, to }: { label: string; detail: string; to: Target }) {
  const t = useTheme();
  const nav = useNavigation();
  const open = () => {
    if (to === 'Inbox' || to === 'Spaces') nav.navigate('Tabs', { screen: to }, { pop: true });
    else nav.navigate(to as never);
  };
  return (
    <Pressable testID={`you-${to}`} accessibilityRole="button" accessibilityLabel={label} onPress={open} style={{ minHeight: touchTarget }}>
      {({ pressed }) => (
        <Card>
          <View style={[s.row, { opacity: pressed ? 0.85 : 1 }]}>
            <View style={{ flexShrink: 1, gap: 2 }}>
              <Text style={{ color: t.text, fontSize: font.md, fontWeight: font.semibold }}>{label}</Text>
              <Text style={{ color: t.muted, fontSize: font.sm }}>{detail}</Text>
            </View>
            <Text style={{ color: t.muted, fontSize: font.lg }}>›</Text>
          </View>
        </Card>
      )}
    </Pressable>
  );
}

export function YouScreen() {
  const { features, connection, principal, me } = useSignedIn();
  const { error } = useHubData();
  const liveSpaces = features.has(OP.spaces);
  const sync = useSyncOptional();
  const savedSpaces = !!error && sync?.saved.spaces !== undefined;
  const inboxCount = useInboxBadge();
  const profile = me && 'display_name' in me && typeof me.display_name === 'string' ? me.display_name.trim() : '';
  const name = profile || me?.principal.display_name?.trim();
  const owner = principal?.role === 'owner';
  const box = [
    features.has(OP.osUpdates) && <Item key="u" to="OsUpdates" label="Updates" detail="Running version, update on offer, ask to install" />,
    <Item key="n" to="Nodes" label="Machines" detail="Every machine in your OneMind, and whether it is live" />,
    features.has(OP.backupStatus) && <Item key="b" to="Backups" label="Backups" detail="Is your box protected, and ask for a backup" />,
    features.has(OP.mesh) && <Item key="w" to="Network" label="Network" detail="Box names and HTTPS, read only" />,
    (features.has(OP.nodeMetrics) || features.has(OP.appMetrics) || features.has(OP.monitoringSummary)) &&
      <Item key="l" to="LiveUsage" label="Live usage" detail="CPU, memory and disk, per machine and per app" />,
    features.has(OP.systemPlan) && <Item key="s" to="SystemControls" label="System controls" detail="Restart, shut down or troubleshoot, as a request" />,
    features.has(OP.moveJobs) && principal?.role !== 'guest' && <Item key="v" to="MoveIn" label="Move to OneMind" detail="Bring photos, contacts, calendars and passwords; nothing is deleted at the source" />,
    features.has(OP.migratePlans) && <Item key="m" to="Migrate" label="Migration" detail="Plans to move apps from another cluster" />,
    <Item key="a" to="DeviceInfo" label="About this box" detail="Hardware, system version, uptime" />,
  ].filter(Boolean);
  const family = [
    features.has(OP.users) && <Item key="f" to="People" label="Family" detail="Roles: owner, adult, teen, child, guest" />,
    features.has(OP.killSwitch) && <Item key="g" to="Agents" label="Agents" detail="What AI agents may do, asked and the stop switch" />,
    features.has(OP.automationRules) && <Item key="r" to="Automation" label="Automation" detail="Rules, pause and what fired" />,
  ].filter(Boolean);
  return (
    <Screen testID="you">
      <View style={s.row}>
        <View style={{ flexShrink: 1 }}>
          <H1>{name ?? 'You'}</H1>
          {principal?.role && <P muted small>{principal.role}</P>}
        </View>
        <PathBadge hubUrl={connection.hubUrl} />
      </View>
      <H2>You</H2>
      <Item to="Settings" label="Settings" detail="Your account, sign-in keys, push and lock" />
      <Item to="Inbox" label="Inbox" detail={inboxCount ? `${inboxCount} waiting or unread` : 'Alerts and notifications'} />
      <Item to="Activity" label="Activity" detail="Requests and their decisions" />
      {(liveSpaces || savedSpaces) &&
        <Item to="Spaces" label="Spaces" detail={liveSpaces ? 'Your spaces and their panels' : 'Read the copy saved on this phone'} />}
      <H2>This phone</H2>
      <Item to="Permissions" label="Permissions" detail="What OneMind may use on this phone, and why" />
      <Item to="PhotoBackup" label="Photo backup" detail="This phone's photos to your box" />
      {features.has(OP.phoneNodeReport) && <Item to="PhoneNode" label="Phone as a node" detail="What your box sees of this phone, and the sensors it may lend" />}
      <Item to="Sync" label="Sync" detail="What is saved on this phone and what is waiting for your box" />
      <H2>Your boxes</H2>
      <BoxesSection canAdd />
      {box.length > 0 && <H2>Your box</H2>}
      {box}
      {family.length > 0 && <H2>People and AI</H2>}
      {family}
      {owner && features.has(OP.ssh) && (
        <>
          <H2>Owner tools</H2>
          <Item to="Terminal" label="Terminal" detail="A shell on your box, over the mesh, behind your fingerprint" />
        </>
      )}
      {(features.source !== 'openapi' || features.has(OP.tips)) && (
        <>
          <H2>Help</H2>
          <Item to="Tips" label="Tips" detail="Short guides to your OneMind" />
        </>
      )}
    </Screen>
  );
}
