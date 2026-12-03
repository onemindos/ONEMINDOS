// SPDX-License-Identifier: Apache-2.0
// Live panel cards for a Space: each reads the box's real data and says what it found, or honestly that it has
// nothing or could not be read. A panel the phone cannot show yet says so and sends you to the box.
import { useNavigation } from '@react-navigation/native';
import type { ReactNode } from 'react';
import { Pressable, Text, View } from 'react-native';
import type { OneMindApi } from '../api/client';
import { useHubData } from '../data';
import { useLoad } from '../lib/useLoad';
import { useSignedIn } from '../session';
import { HealthCard } from '../screens/HomeScreen';
import { Badge, P, type Tone } from '../ui/bits';
import { font, space, touchTarget as baseTarget, useTheme } from '../ui/theme';

/** The phone's minimum touch size is 48 dp, whatever the token says. */
const touchTarget = Math.max(48, baseTarget);
import type { PanelSize } from './model';
import { panelLabel } from './model';
import {
  activitySummary, appsSummary, approvalsSummary, backupsSummary, filesSummary, healthSummary, inboxSummary,
  nodesSummary, sitesSummary, updatesSummary, type Summary,
} from './summaries';

const hasOwn = (o: object, k: string) => Object.prototype.hasOwnProperty.call(o, k);
const TABS = { apps: 'Apps', map: 'Map', approvals: 'Approvals', inbox: 'Inbox' } as const;
const SCREENS = { activity: 'Activity', backups: 'Backups', files: 'Files', nodes: 'Nodes', updates: 'OsUpdates' } as const;

/** Whether the phone has a live card for this panel id. */
export const hasLiveCard = (id: string) =>
  id === 'health' || id === 'home' || hasOwn(TABS, id) || hasOwn(SCREENS, id);

function useOpen(id: string) {
  const nav = useNavigation();
  return () => {
    if (hasOwn(TABS, id)) nav.navigate('Tabs', { screen: TABS[id as keyof typeof TABS] }, { pop: true });
    else if (hasOwn(SCREENS, id)) nav.navigate(SCREENS[id as keyof typeof SCREENS]);
  };
}

function MiniCard({ id, size, summary, children, onLongPress }: { id: string; size: PanelSize; onLongPress?: () => void; summary: Summary | 'loading' | { error: string }; children?: ReactNode }) {
  const t = useTheme();
  const open = useOpen(id);
  const big = size === '2x2';
  const title = panelLabel(id);
  const shown: Summary | undefined = typeof summary === 'string' ? undefined : 'error' in summary ? undefined : summary;
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={`Open ${title}`} onPress={open} onLongPress={onLongPress} delayLongPress={450} testID={`panel-${id}`}
      style={{ flex: 1, minHeight: touchTarget, padding: space.md, gap: space.xs, justifyContent: 'space-between' }}>
      <Text style={{ color: t.muted, fontSize: font.sm, fontWeight: font.semibold }}>{title}</Text>
      {summary === 'loading' && <P muted small>Reading…</P>}
      {typeof summary === 'object' && 'error' in summary && <P muted small>{summary.error}</P>}
      {shown && <View style={{ gap: 2 }}>
        <Text style={{ color: t.text, fontSize: big ? font.xl : font.lg, fontWeight: font.bold }} numberOfLines={big ? 3 : 2}>{shown.headline}</Text>
        {shown.detail && size !== '1x1' && <P muted small>{shown.detail}</P>}
        {size === '1x1' && shown.tone !== 'neutral' && <Badge label={toneWord[shown.tone]} tone={shown.tone} />}
      </View>}
      {children}
    </Pressable>
  );
}
const toneWord: Record<Tone, string> = { ok: 'OK', warn: 'Look', bad: 'Problem', info: 'New', neutral: '', agent: 'Agent' };

/** One read of the box for a panel. `{ none: true }` means this box does not serve it. */
type Read<T> = { none: true } | { value: T };

function Fetched<T>({ id, size, call, what, show, onLongPress }: { id: string; size: PanelSize; onLongPress?: () => void; call: (api: OneMindApi) => Promise<T> | undefined; what: string; show: (v: T) => Summary }) {
  const { api } = useSignedIn();
  const r = useLoad<Read<T>>(async () => {
    const pending = call(api);
    return pending ? { value: await pending } : { none: true };
  }, [api]);
  if (r.data && 'none' in r.data) return <MiniCard id={id} size={size} onLongPress={onLongPress} summary={{ error: `${panelLabel(id)} is not available on this box.` }} />;
  if (r.data) return <MiniCard id={id} size={size} onLongPress={onLongPress} summary={show(r.data.value)} />;
  if (r.forbidden) return <MiniCard id={id} size={size} onLongPress={onLongPress} summary={{ error: `Your role cannot read ${what}.` }} />;
  if (r.error) return <MiniCard id={id} size={size} onLongPress={onLongPress} summary={{ error: `Could not read ${what}.` }} />;
  return <MiniCard id={id} size={size} summary="loading" />;
}

/** The live card for one panel id at one size. */
export function PanelCard({ id, size, onLongPress }: { id: string; size: PanelSize; onLongPress?: () => void }) {
  const data = useHubData();
  if (id === 'health' || id === 'home') {
    return size === '2x2' ? <HealthCard /> : <MiniCard id="health" size={size} onLongPress={onLongPress} summary={healthSummary(data.status)} />;
  }
  switch (id) {
    case 'approvals': return <MiniCard id={id} size={size} onLongPress={onLongPress} summary={approvalsSummary(data.actions, data.pendingCount)} />;
    case 'inbox': return <MiniCard id={id} size={size} onLongPress={onLongPress} summary={inboxSummary(data.unreadCount, data.alerts)} />;
    case 'nodes': return <MiniCard id={id} size={size} onLongPress={onLongPress} summary={nodesSummary(data.nodes)} />;
    case 'apps': return <MiniCard id={id} size={size} onLongPress={onLongPress} summary={appsSummary(data.apps, data.builtinApps)} />;
    case 'activity': return <MiniCard id={id} size={size} onLongPress={onLongPress} summary={activitySummary(data.actions)} />;
    case 'map': return <Fetched id={id} size={size} onLongPress={onLongPress} call={a => a.sites?.()} what="your sites" show={sitesSummary} />;
    case 'backups': return <Fetched id={id} size={size} onLongPress={onLongPress} call={a => a.backupStatus?.()} what="backups" show={b => backupsSummary(b, Date.now())} />;
    case 'files': return <Fetched id={id} size={size} onLongPress={onLongPress} call={a => a.filesRoots?.()} what="your files" show={filesSummary} />;
    case 'updates': return <Fetched id={id} size={size} onLongPress={onLongPress} call={a => a.osUpdates?.()} what="updates" show={updatesSummary} />;
    default: return <Pressable onLongPress={onLongPress} delayLongPress={450} style={{ flex: 1, padding: space.md, minHeight: touchTarget }}><P muted>Open this panel on your box.</P></Pressable>;
  }
}
