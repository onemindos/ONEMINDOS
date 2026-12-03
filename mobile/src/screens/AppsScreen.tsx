// SPDX-License-Identifier: Apache-2.0
import { useNavigation, type NavigationProp } from '@react-navigation/native';
import { useMemo, useState } from 'react';
import { Linking, Pressable, Text, TextInput, View } from 'react-native';
import type { BuiltinApp } from '../api/client';
import { AppIcon } from '../apps/appIcon';
import { openBuiltinApp } from '../apps/launcher';
import { GROUPS, inGroup, launcherApps, searchApps, tagsFor, type Group, type Tag } from '../apps/launcherModel';
import type { AppTier, CatalogApp } from '../api/types';
import { useHubData } from '../data';
import { appOpenUrl } from '../lib/health';
import type { RootParams } from '../nav';
import { asksParent } from '../lib/people';
import { useSignedIn } from '../session';
import { formatDay, installBlockReason } from '../lib/scan';
import { Badge, Button, Card, H1, H2, Loading, P, Screen, s } from '../ui/bits';
import { font, radius, space, useTheme } from '../ui/theme';

export const TIER_TONE: Record<AppTier, 'ok' | 'neutral' | 'bad'> = { verified: 'ok', community: 'neutral', blocked: 'bad' };

export function scanLabel(app: CatalogApp): { text: string; tone: 'ok' | 'warn' | 'bad' } {
  if (!app.scan) return { text: 'not scanned', tone: 'warn' };
  if (app.scan.result !== 'pass') return { text: `scan failed ${formatDay(app.scan.scanned_at)}`, tone: 'bad' };
  return { text: `scanned ${formatDay(app.scan.scanned_at)}`, tone: 'ok' };
}

function AppRow({ app, hubNow }: { app: CatalogApp; hubNow: number }) {
  const t = useTheme();
  const nav = useNavigation();
  const scan = scanLabel(app);
  const blocked = !app.installed && installBlockReason(app, hubNow);
  const { connection } = useSignedIn();
  const openUrl = appOpenUrl(app, connection.mode === 'live' ? connection.hubUrl : undefined);
  return (
    <Pressable accessibilityRole="button" onPress={() => nav.navigate('AppDetail', { id: app.id })}>
      <Card testID={`app-${app.id}`}>
        <View style={s.row}>
          <Text style={{ color: t.text, fontSize: 17, fontWeight: '600' }}>{app.name}</Text>
          <Text style={{ color: t.muted }}>{app.version}</Text>
        </View>
        <P muted small>{app.description}</P>
        <View style={s.wrap}>
          {app.installed && <Badge label={app.status.replace(/_/g, ' ')} tone="info" />}
          <Badge label={app.tier ?? 'no tier'} tone={app.tier ? TIER_TONE[app.tier] : 'warn'} />
          <Badge label={scan.text} tone={scan.tone} />
          {app.min_age != null && <Badge label={`age ${app.min_age}+`} />}
          <Badge label={app.license} />
          {blocked ? <Badge label="cannot install yet" tone="warn" /> : null}
        </View>
        {openUrl ? <Button testID={`open-${app.id}`} label="Open" variant="secondary" onPress={() => void Linking.openURL(openUrl)} /> : null}
      </Card>
    </Pressable>
  );
}

export function MarketApps() {
  const { apps, hubOffsetMs, loading } = useHubData();
  const { principal } = useSignedIn();
  if (loading && !apps) return <Loading what="Market apps" />;
  if (!apps) return <P muted>The Market catalog is unavailable.</P>;
  const hubNow = Date.now() + (hubOffsetMs ?? 0);
  const installed = apps.filter((a) => a.installed);
  const available = apps.filter((a) => !a.installed);
  return (
    <>
      {asksParent(principal?.role) && <P muted small>The box only lists apps that fit your limits. For anything else, open an app and ask a parent.</P>}
      <P muted small>Only apps with a passing security scan from the last 7 days can be installed. Every install waits for an owner.</P>
      {installed.length > 0 && <H2>Installed</H2>}
      {installed.map((a) => (
        <AppRow key={a.id} app={a} hubNow={hubNow} />
      ))}
      <H2>Available</H2>
      {available.length === 0 ? <P muted>Everything in the catalog is installed.</P> : available.map((a) => <AppRow key={a.id} app={a} hubNow={hubNow} />)}
    </>
  );
}

const COLUMNS = 4;

function AppTile({ app, tags, onOpen }: { app: BuiltinApp; tags: Tag[]; onOpen: () => void }) {
  const t = useTheme();
  const dim = app.state === 'unavailable';
  return (
    <View style={{ width: `${100 / COLUMNS}%`, paddingVertical: 6, alignItems: 'center' }}>
      <Pressable testID={`builtin-app-${app.id}`} accessibilityRole="button" accessibilityLabel={app.name}
        accessibilityHint={tags.length ? tags.map(x => x.long).join('; ') : undefined} onPress={onOpen}
        style={{ width: '100%', minHeight: 48, alignItems: 'center', gap: 4, opacity: dim ? 0.55 : 1 }}>
        <View>
          <AppIcon name={app.name} icon={app.icon} color={app.color} />
          {tags[0] && <View style={{ position: 'absolute', top: -6, right: -10 }}><Badge label={tags[0].short} tone={tags[0].tone} /></View>}
        </View>
        <Text numberOfLines={2} style={{ color: t.text, fontSize: font.sm, textAlign: 'center' }}>{app.name}</Text>
      </Pressable>
    </View>
  );
}

function Chip({ label, on, onPress }: { label: string; on: boolean; onPress: () => void }) {
  const t = useTheme();
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={label} accessibilityState={{ selected: on }} onPress={onPress}
      style={{ minHeight: 48, paddingHorizontal: space.md, justifyContent: 'center', borderRadius: radius, borderWidth: 1,
        borderColor: on ? t.accent : t.borderStrong, backgroundColor: on ? t.accentSoft : t.card }}>
      <Text style={{ color: on ? t.accentText : t.text, fontWeight: font.semibold, fontSize: font.sm }}>{label}</Text>
    </Pressable>
  );
}

export function AppsScreen() {
  const { builtinApps, builtinAppsFailed, apps, status, pendingCount, loading } = useHubData();
  const nav = useNavigation<NavigationProp<RootParams>>();
  const t = useTheme();
  const [query, setQuery] = useState('');
  const [group, setGroup] = useState<Group | 'all'>('all');
  const { principal } = useSignedIn();
  const hubNow = Date.now();
  const registry = useMemo(() => launcherApps(builtinApps ?? []), [builtinApps]);
  const marketInstalled = useMemo(() => (apps ?? []).filter(a => a.installed), [apps]);
  const searching = query.trim().length > 0;
  const found = searching ? searchApps(registry, query) : undefined;
  const marketFound = searching
    ? marketInstalled.filter(a => `${a.name} ${a.id} ${a.description}`.toLowerCase().includes(query.trim().toLowerCase()))
    : marketInstalled;
  const open = (app: BuiltinApp) => openBuiltinApp(nav, app);
  const tile = (app: BuiltinApp) => <AppTile key={app.id} app={app} tags={tagsFor(app, status, pendingCount)} onOpen={() => open(app)} />;
  const grid = (list: BuiltinApp[]) => <View style={{ flexDirection: 'row', flexWrap: 'wrap' }}>{list.map(tile)}</View>;
  const sections = [...GROUPS, ...(inGroup(registry, 'more').length ? [{ id: 'more' as const, label: 'More' }] : [])]
    .filter(g => group === 'all' || g.id === group)
    .map(g => ({ ...g, list: inGroup(registry, g.id) }))
    .filter(g => g.list.length);
  return (
    <Screen testID="apps">
      <View style={s.row}>
        <H1>Apps</H1>
        <Button label="Market" variant="secondary" testID="open-market" onPress={() => nav.navigate('Market')} />
      </View>
      <TextInput accessibilityLabel="Search apps" placeholder="Search apps" placeholderTextColor={t.muted} value={query} onChangeText={setQuery}
        autoCapitalize="none" autoCorrect={false} clearButtonMode="while-editing" returnKeyType="search"
        style={{ minHeight: 48, borderWidth: 1, borderColor: t.borderStrong, borderRadius: radius, paddingHorizontal: space.md, color: t.text, backgroundColor: t.card, fontSize: font.md }} />
      {!searching && (
        <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6 }}>
          <Chip label="All" on={group === 'all'} onPress={() => setGroup('all')} />
          {GROUPS.map(g => <Chip key={g.id} label={g.label} on={group === g.id} onPress={() => setGroup(g.id)} />)}
        </View>
      )}
      {builtinAppsFailed && <P muted>Could not load built-in apps. Pull down to retry.</P>}
      {loading && !builtinApps && !builtinAppsFailed && <Loading what="apps" />}
      {found && (found.length ? grid(found) : !marketFound.length && <P muted>{`No app matches "${query.trim()}".`}</P>)}
      {!found && sections.map(g => (
        <View key={g.id}>
          <H2>{`${g.label} (${g.list.length})`}</H2>
          {grid(g.list)}
        </View>
      ))}
      {!found && !loading && !builtinAppsFailed && builtinApps && !sections.length && <P muted>{'No apps in this group on your box.'}</P>}
      {(group === 'all' || searching) && marketFound.length > 0 && <>
        <H2>{`From Market (${marketFound.length})`}</H2>
        {marketFound.map(a => <AppRow key={a.id} app={a} hubNow={hubNow} />)}
      </>}
      {!searching && group === 'all' && !apps && !loading && !!principal && <P muted small>Apps from the Market are unavailable right now.</P>}
    </Screen>
  );
}
