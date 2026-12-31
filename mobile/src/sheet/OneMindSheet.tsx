// SPDX-License-Identifier: Apache-2.0
// P2: the OneMind sheet, opened by the disc (research/ONEMIND-EXPERIENCE.md section 2.3). About 85 % of the height, in a
// fixed order so muscle memory works: Now (the brief, what needs you, what AI is doing), the Ask box, the quick
// actions, then Continue (Pick up, moments, places). Every layer hides itself when it has nothing real to show; the
// sheet never fills space with padding and never approves, stops or resumes anything: Review opens the Inbox item,
// where the hold and the biometric check live.
import { useNavigation, type NavigationProp } from '@react-navigation/native';
import { useCallback, useEffect, useMemo, useState } from 'react';
import { Modal, Pressable, ScrollView, Text, TextInput, View, useWindowDimensions } from 'react-native';
import { OP } from '../api/client';
import type { GeoSite } from '../api/types';
import { openBuiltinApp } from '../apps/launcher';
import { setDiscBus, useDiscBus } from '../disc/discBus';
import { useHubData } from '../data';
import { RISK_LABEL } from '../lib/approvals';
import { formatAgo } from '../lib/time';
import type { RootParams } from '../nav';
import { useSignedIn } from '../session';
import { Badge, Button, H2, P } from '../ui/bits';
import { font, radius, radiusControl, space, touchTarget, useTheme } from '../ui/theme';
import { moments, pickUps, type Moment, type PickUp } from './moments';
import { agentsSetUp, aiRows, needsYou } from './now';
import { quickActions, windowOf, type Chip, type ChipId } from './quickActions';
import { appOfLink, askFirst, rankOpenables, type Openable } from './rank';
import { useQuickPrefs } from './usePrefs';

type SearchHit = { title: string; subtitle?: string | null; link: string; app_id?: string; id?: string };
type Extra = { legacyBriefing?: () => Promise<{ text: string }>; search?: (q: string) => Promise<SearchHit[]> };

const BRIEFING = 'GET /v1/legacy/briefing';
const SEARCH = 'GET /v1/search';
const TURNS = 'POST /v1/legacy/turns';

export interface SheetProps {
  /** Opens the STOP sheet and the mode sheet (the Stop and mode PR, #1532). Absent: their chips are not drawn. */
  onStop?: () => void;
  onMode?: () => void;
  /** Real items for the Continue layer once the box serves them; absent: those layers are hidden. */
  moments?: Moment[];
  pickUps?: PickUp[];
}

function Section({ id, title, children }: { id: string; title?: string; children: React.ReactNode }) {
  const t = useTheme();
  return (
    <View testID={id} style={{ gap: space.sm }}>
      {title ? <Text accessibilityRole="header" style={{ color: t.muted, fontSize: font.sm, fontWeight: font.semibold, textTransform: 'uppercase' }}>{title}</Text> : null}
      {children}
    </View>
  );
}

export function OneMindSheet({ onStop, onMode, moments: momentItems, pickUps: pickUpItems }: SheetProps) {
  const t = useTheme();
  const nav = useNavigation<NavigationProp<RootParams>>();
  const { height } = useWindowDimensions();
  const bus = useDiscBus();
  const hub = useHubData();
  const { api, features, principal } = useSignedIn();
  const { prefs, pin, unpin, hide, setFixed, used } = useQuickPrefs();
  const open = bus.sheetOpen;
  const close = useCallback(() => setDiscBus({ sheetOpen: false }), []);

  // The brief is read when the sheet opens, with its age; it is never polled.
  const [brief, setBrief] = useState<{ text: string; at: number }>();
  const [sites, setSites] = useState<GeoSite[]>();
  useEffect(() => {
    if (!open) return;
    let live = true;
    const extra = api as typeof api & Extra;
    if (features.has(BRIEFING) && extra.legacyBriefing) void extra.legacyBriefing().then((b) => live && b.text && setBrief({ text: b.text, at: Date.now() }), () => undefined);
    if (features.has(OP.sites)) void api.sites().then((s) => live && setSites(s), () => undefined);
    return () => {
      live = false;
    };
  }, [open, api, features]);

  const nowMs = Date.now();
  const needs = useMemo(() => needsYou(hub.actions, hub.nodes), [hub.actions, hub.nodes]);
  const ai = useMemo(() => aiRows(hub.actions, hub.nodes, nowMs), [hub.actions, hub.nodes, nowMs]);

  const go = (fn: () => void) => () => {
    close();
    fn();
  };
  const goTab = (screen: 'Spaces' | 'Map' | 'Ask' | 'Apps' | 'Inbox' | 'Approvals', params?: object) => go(() => nav.navigate('Tabs', { screen, params } as never));
  const goRoot = (name: keyof RootParams, params?: object) => go(() => (nav.navigate as (n: string, p?: object) => void)(name, params));

  // ---- the Ask box: one list of things to open, plus the box's own search ----
  const [query, setQuery] = useState('');
  const [hits, setHits] = useState<SearchHit[]>([]);
  useEffect(() => {
    const q = query.trim();
    const extra = api as typeof api & Extra;
    if (q.length < 2 || !features.has(SEARCH) || !extra.search) {
      setHits([]);
      return;
    }
    let live = true;
    const timer = setTimeout(() => void extra.search!(q).then((r) => live && setHits(r), () => live && setHits([])), 250);
    return () => {
      live = false;
      clearTimeout(timer);
    };
  }, [query, api, features]);

  const openables = useMemo<Array<Openable & { run: () => void }>>(() => {
    const list: Array<Openable & { run: () => void }> = [];
    for (const a of hub.builtinApps ?? []) if (a.state !== 'unavailable') list.push({ key: `b:${a.id}`, title: a.name, kind: 'Built-in app', run: () => openBuiltinApp(nav as never, a) });
    for (const a of hub.apps ?? []) if (a.installed) list.push({ key: `a:${a.id}`, title: a.name, kind: 'App', run: () => nav.navigate('AppDetail', { id: a.id }) });
    for (const h of hits) {
      const id = appOfLink(h.link);
      if (id) list.push({ key: `s:${h.link}`, title: h.title, kind: 'Search', subtitle: h.subtitle ?? undefined, run: () => nav.navigate('BuiltinApp', { id }) });
    }
    return list;
  }, [hub.builtinApps, hub.apps, hits, nav]);
  const results = useMemo(() => rankOpenables(query, openables), [query, openables]);
  const canAsk = features.has(TURNS);
  const asking = canAsk && askFirst(query, results);

  // ---- quick actions ----
  const hour = new Date().getHours();
  const win = windowOf(hour);
  const chips = useMemo(
    () => quickActions({ role: principal?.role, hour, has: (op) => features.has(op), canMode: !!onMode, canStop: !!onStop, ...prefs }),
    [principal?.role, hour, features, onMode, onStop, prefs],
  );
  const [why, setWhy] = useState<Chip>();
  const act: Record<ChipId, () => void> = {
    brief: goTab('Ask'), talk: goTab('Ask'), spaces: goTab('Spaces'), map: goTab('Map'), inbox: goTab('Inbox'), photos: goRoot('PhotoBackup'),
    files: goRoot('Files'), backups: goRoot('Backups'), night: go(() => onMode?.()), mode: go(() => onMode?.()), stop: go(() => onStop?.()),
  };

  const rail = moments(momentItems, nowMs);
  const picks = pickUps(pickUpItems, nowMs);
  const hasNow = !!brief || needs.rows.length > 0 || ai.length > 0 || agentsSetUp(hub.actions);
  const row = { minHeight: touchTarget, flexDirection: 'row' as const, alignItems: 'center' as const, justifyContent: 'space-between' as const, gap: space.sm };

  return (
    <Modal visible={open} transparent animationType="slide" onRequestClose={close}>
      <Pressable accessibilityLabel="Close OneMind" onPress={close} style={{ flex: 1, backgroundColor: '#00000066' }} />
      <View testID="onemind-sheet" style={{ height: height * 0.85, backgroundColor: t.bg, borderTopLeftRadius: radius, borderTopRightRadius: radius }}>
        <ScrollView keyboardShouldPersistTaps="handled" contentContainerStyle={{ padding: space.lg, gap: space.lg, paddingBottom: space.xl * 2 }}>
          {hasNow && (
            <Section id="sheet-now">
              {brief && (
                <Pressable testID="sheet-brief" accessibilityRole="button" accessibilityLabel={`Brief, ${formatAgo(Math.floor((nowMs - brief.at) / 1000))}. Open the full brief`} onPress={goTab('Ask')} style={{ gap: 2 }}>
                  <Text style={{ color: t.text, fontSize: font.lg }}>{brief.text}</Text>
                  <Text style={{ color: t.muted, fontSize: font.xs }}>{formatAgo(Math.floor((nowMs - brief.at) / 1000))}</Text>
                </Pressable>
              )}
              {needs.rows.length > 0 && (
                <View testID="sheet-needs" style={{ gap: space.xs }}>
                  <H2>What needs you</H2>
                  {needs.rows.map((r) => (
                    <View key={r.id} style={row}>
                      <View style={{ flexShrink: 1 }}>
                        <Text style={{ color: t.text, fontSize: font.md }}>{r.title}</Text>
                        <Text style={{ color: t.muted, fontSize: font.xs }}>{[r.who, r.place, r.risk ? RISK_LABEL[r.risk].split(':')[0] : undefined].filter(Boolean).join(' · ')}</Text>
                      </View>
                      <Button testID={`sheet-review-${r.id}`} label="Review" variant="secondary" onPress={goTab('Approvals', { id: r.id, reviewKey: Date.now() })} />
                    </View>
                  ))}
                  <Pressable testID="sheet-all-inbox" accessibilityRole="button" onPress={goTab('Inbox')} style={{ minHeight: touchTarget, justifyContent: 'center' }}>
                    <Text style={{ color: t.accent, fontSize: font.md }}>{needs.more > 0 ? `All in Inbox (${needs.more} more) ›` : 'All in Inbox ›'}</Text>
                  </Pressable>
                </View>
              )}
              {(ai.length > 0 || agentsSetUp(hub.actions)) && (
                <View testID="sheet-ai" style={{ gap: space.xs }}>
                  <H2>What AI is doing</H2>
                  {ai.length === 0 && <P muted>No AI tasks running.</P>}
                  {ai.map((r) => (
                    <Pressable key={r.id} testID={`sheet-ai-${r.id}`} accessibilityRole="button" accessibilityLabel={`${r.agent}: ${r.task}. Open agents`} onPress={goRoot('Agents')} style={{ minHeight: touchTarget, justifyContent: 'center' }}>
                      <Text style={{ color: t.text, fontSize: font.md }}>{r.task}</Text>
                      <Text style={{ color: t.muted, fontSize: font.xs }}>{[r.agent, r.place, r.seconds !== undefined ? `running ${formatAgo(r.seconds).replace(' ago', '')}` : undefined].filter(Boolean).join(' · ')}</Text>
                    </Pressable>
                  ))}
                </View>
              )}
            </Section>
          )}

          <Section id="sheet-ask">
            <TextInput
              testID="sheet-ask-input"
              accessibilityLabel="Ask or open anything"
              placeholder="Ask or open anything"
              placeholderTextColor={t.muted}
              value={query}
              onChangeText={setQuery}
              returnKeyType="search"
              style={{ minHeight: touchTarget, borderWidth: 1, borderColor: t.border, borderRadius: radiusControl, paddingHorizontal: space.md, color: t.text, backgroundColor: t.card, fontSize: font.md }}
            />
            {asking && (
              <Pressable testID="sheet-ask-legacy" accessibilityRole="button" onPress={go(() => { setDiscBus({ askDraft: query.trim() }); nav.navigate('Tabs', { screen: 'Ask' } as never); })} style={{ ...row, justifyContent: 'flex-start' }}>
                <Text style={{ color: t.text, fontSize: font.md }}>{`Ask Legacy: ${query.trim()}`}</Text>
              </Pressable>
            )}
            {results.map((r) => (
              <Pressable key={r.key} testID={`sheet-result-${r.key}`} accessibilityRole="button" accessibilityLabel={`Open ${r.title}`} onPress={go((r as typeof r & { run: () => void }).run)} style={row}>
                <View style={{ flexShrink: 1 }}>
                  <Text style={{ color: t.text, fontSize: font.md }}>{r.title}</Text>
                  {r.subtitle ? <Text style={{ color: t.muted, fontSize: font.xs }}>{r.subtitle}</Text> : null}
                </View>
                <Badge label={r.kind} />
              </Pressable>
            ))}
            {query.trim().length > 0 && results.length === 0 && !asking && <P muted>Nothing on this box matches that.</P>}
          </Section>

          {chips.length > 0 && (
            <Section id="sheet-chips" title="Quick actions">
              <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: space.sm }}>
                {chips.map((c) => (
                  <Pressable
                    key={c.id}
                    testID={`chip-${c.id}`}
                    accessibilityRole="button"
                    accessibilityLabel={c.label}
                    accessibilityHint="Hold to see why it is shown"
                    onPress={() => { used(win, c.id); act[c.id](); }}
                    onLongPress={() => setWhy(c)}
                    style={{ minHeight: touchTarget, justifyContent: 'center', paddingHorizontal: space.md, borderRadius: radiusControl, borderWidth: 1, borderColor: c.pinned ? t.accent : t.border, backgroundColor: t.card }}
                  >
                    <Text style={{ color: t.text, fontSize: font.md }}>{c.label}</Text>
                  </Pressable>
                ))}
              </View>
              {why && (
                <View testID="chip-why" style={{ gap: space.sm, padding: space.md, borderRadius: radiusControl, borderWidth: 1, borderColor: t.border, backgroundColor: t.card }}>
                  <P>{why.reason}</P>
                  {why.id !== 'mode' && why.id !== 'stop' && (
                    <View style={{ flexDirection: 'row', gap: space.sm }}>
                      <Button testID="chip-pin" label={why.pinned ? 'Unpin' : 'Pin'} variant="secondary" onPress={() => { (why.pinned ? unpin : pin)(why.id); setWhy(undefined); }} />
                      <Button testID="chip-hide" label="Hide" variant="secondary" onPress={() => { hide(why.id); setWhy(undefined); }} />
                    </View>
                  )}
                  <Button label="Close" variant="secondary" onPress={() => setWhy(undefined)} />
                </View>
              )}
              <Pressable testID="chip-fixed" accessibilityRole="switch" accessibilityState={{ checked: prefs.fixed }} onPress={() => setFixed(!prefs.fixed)} style={{ minHeight: touchTarget, justifyContent: 'center' }}>
                <Text style={{ color: t.muted, fontSize: font.sm }}>{prefs.fixed ? 'Quick actions are fixed. Tap to let them adapt.' : 'Keep my quick actions fixed'}</Text>
              </Pressable>
            </Section>
          )}

          {(picks.length > 0 || rail.length > 0 || (sites ?? []).length > 0) && (
            <Section id="sheet-continue" title="Continue">
              {picks.map((p) => (
                <View key={p.device} testID={`sheet-pickup-${p.device}`} style={row}>
                  <Text style={{ color: t.text, fontSize: font.md, flexShrink: 1 }}>{`${p.title} · on ${p.device}`}</Text>
                </View>
              ))}
              {rail.length > 0 && (
                <View testID="sheet-moments" style={{ gap: space.xs }}>
                  {rail.map((m) => (
                    <View key={m.id} style={row}>
                      <Text style={{ color: t.text, fontSize: font.md, flexShrink: 1 }}>{m.title}</Text>
                      <Badge label={m.app} tone={m.class === 'attention' ? 'warn' : 'neutral'} />
                    </View>
                  ))}
                </View>
              )}
              {(sites ?? []).length > 0 && (
                <View testID="sheet-places" style={{ gap: space.xs }}>
                  {(sites ?? []).map((s) => (
                    <Pressable key={s.id} testID={`sheet-place-${s.id}`} accessibilityRole="button" accessibilityLabel={`${s.name}. Open Spaces`} onPress={goTab('Spaces')} style={row}>
                      <Text style={{ color: t.text, fontSize: font.md }}>{s.name}</Text>
                      {s.areas?.length ? <Text style={{ color: t.muted, fontSize: font.xs }}>{`${s.areas.length} area${s.areas.length === 1 ? '' : 's'}`}</Text> : null}
                    </Pressable>
                  ))}
                </View>
              )}
            </Section>
          )}
          <Button testID="sheet-close" label="Close" variant="secondary" onPress={close} />
        </ScrollView>
      </View>
    </Modal>
  );
}
