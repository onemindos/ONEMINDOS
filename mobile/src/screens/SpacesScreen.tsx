// SPDX-License-Identifier: Apache-2.0
import { useFocusEffect, useNavigation, useRoute, type RouteProp } from '@react-navigation/native';
import type { SpacesDocument } from '@onemind/sdk';
import { useCallback, useMemo, useRef, useState } from 'react';
import { PanResponder, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useHubData } from '../data';
import type { TabParams } from '../nav';
import { HomeScreenActions } from './HomeScreenActions';
import { useSignedIn } from '../session';
import { savedLine } from '../sync/useSaved';
import { useSyncOptional } from '../sync/SyncProvider';
import { Button, Card, H1, H2, Notice, P, Screen } from '../ui/bits';
import { HealthCard, HomeScreen } from './HomeScreen';

export function spacePanels(doc: SpacesDocument) {
  return doc.spaces.flatMap(space => Array.from(
    { length: Math.max(space.slots.length, 1) }, (_, index) => ({ space, slot: space.slots[index], index }),
  ));
}

type Panel = ReturnType<typeof spacePanels>[number];

const labels: Record<string, string> = {
  activity: 'Activity', apps: 'Apps', approvals: 'Approvals', backups: 'Backups', files: 'Files',
  health: 'Health', home: 'Home', inbox: 'Inbox', map: 'Map', nodes: 'Nodes', updates: 'OS updates', work: 'Work',
};
const label = (id: string) => labels[id] ?? id.replaceAll('-', ' ');

function PanelContent({ id }: { id: string }) {
  const nav = useNavigation();
  const data = useHubData();
  if (id === 'health' || id === 'home') return <HealthCard />;
  if (id === 'approvals') return <>
    <P>{data.actions === undefined ? 'Approvals are unavailable.' : `${data.pendingCount} awaiting a decision`}</P>
    <Button label="Open Needs you" variant="secondary" onPress={() => nav.navigate('Tabs', { screen: 'Approvals' }, { pop: true })} />
  </>;
  if (id === 'apps' || id === 'map') {
    const tab = { apps: 'Apps', map: 'Map' }[id] as 'Apps' | 'Map';
    return <Button label={`Open ${tab}`} variant="secondary" onPress={() => nav.navigate('Tabs', { screen: tab }, { pop: true })} />;
  }
  const routes = { activity: 'Activity', backups: 'Backups', files: 'Files', inbox: 'Inbox', nodes: 'Nodes', updates: 'OsUpdates' } as const;
  if (Object.prototype.hasOwnProperty.call(routes, id)) {
    return <Button label={`Open ${label(id)}`} variant="secondary" onPress={() => nav.navigate(routes[id as keyof typeof routes])} />;
  }
  return <P muted>Open this panel on your box.</P>;
}

function VisiblePanel({ panel }: { panel: Panel }) {
  const [tab, setTab] = useState<number>();
  const slot = panel.slot;
  if (!slot) return <Card><P muted>{panel.space.kind === 'desktop' ? 'Open the desktop on your box.' : 'This Space has no panels.'}</P></Card>;
  const current = tab !== undefined && tab < slot.tabs.length ? tab : slot.active_tab;
  return <>
    {slot.tabs.length > 1 && <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6 }}>
      {slot.tabs.map((id, index) => index !== current && (
        <Button key={index} label={`Show ${label(id)} tab`} variant="secondary" onPress={() => setTab(index)} />
      ))}
    </View>}
    <Card>
      <H2>{label(slot.tabs[current]!)}</H2>
      <PanelContent id={slot.tabs[current]!} />
    </Card>
  </>;
}

/** Space by Space: swipe (or use the buttons) between the person's Spaces; each Space shows its panels as cards. */
export function SpacesScreen() {
  const { api } = useSignedIn();
  const wanted = useRoute<RouteProp<TabParams, 'Home'>>().params?.space;
  const [state, setState] = useState<{ doc?: SpacesDocument; error?: string; savedAt?: number }>({});
  // G3b: each good read is kept on the phone; when the box cannot be reached the last one is shown, for reading only.
  const sync = useSyncOptional();
  const syncRef = useRef(sync);
  syncRef.current = sync;
  const syncReady = !!sync?.ready;
  const [readVersion, setReadVersion] = useState(0);
  const [position, setPosition] = useState<number>();
  useFocusEffect(useCallback(() => {
    let present = true;
    void api.spaces?.().then(
      doc => {
        if (present) setState({ doc });
        void syncRef.current?.saveSnapshot('spaces', doc);
      },
      async () => {
        const copy = await syncRef.current?.snapshot<SpacesDocument>('spaces');
        if (!present) return;
        setState(copy ? { doc: copy.value, savedAt: copy.savedAt } : { error: 'Could not read your Spaces from the box.' });
      },
    );
    return () => { present = false; };
  }, [api, readVersion, syncReady]));

  const { doc, error, savedAt } = state;
  const spaces = doc?.spaces ?? [];
  const pinned = wanted ? spaces.findIndex(sp => sp.id === wanted) : -1; // a pinned Space icon opens that Space
  const initial = pinned >= 0 ? pinned : Math.max(0, spaces.findIndex(sp => sp.id === doc?.active_space_id));
  const shown = Math.min(position ?? initial, spaces.length - 1);
  const current = spaces[shown];
  const move = useCallback((delta: number) => {
    setPosition(previous => Math.max(0, Math.min(spaces.length - 1, (previous ?? initial) + delta)));
  }, [spaces.length, initial]);
  const swipe = useMemo(() => PanResponder.create({
    onMoveShouldSetPanResponderCapture: (_, gesture) => Math.abs(gesture.dx) > 16 && Math.abs(gesture.dx) > 2 * Math.abs(gesture.dy),
    onPanResponderRelease: (_, gesture) => { if (Math.abs(gesture.dx) >= 44) move(gesture.dx < 0 ? 1 : -1); },
  }), [move]);

  return <SafeAreaView edges={['top']} style={{ flex: 1 }}>
    <View {...swipe.panHandlers} style={{ flex: 1 }}>
      <Screen testID="spaces-screen">
        {!api.spaces && <P muted>Spaces are unavailable on this box.</P>}
        {api.spaces && !doc && !error && <P>Reading your Spaces…</P>}
        {savedAt !== undefined && <>
          <Notice tone="warn" text={`${savedLine(savedAt)} The box is out of reach, so these are your Spaces as it last showed them.`} />
          <Button label="Try again" variant="secondary" onPress={() => setReadVersion(v => v + 1)} />
        </>}
        {error && <>
          <P>{error}</P>
          <Button label="Try again" variant="secondary" onPress={() => setReadVersion(v => v + 1)} />
        </>}
        {doc && !current && <Card><P muted>You have no Spaces yet. Make one on your box and it shows up here.</P></Card>}
        {current && <>
          <H1>{current.name}</H1>
          <P muted>{`Space ${shown + 1} of ${spaces.length}`}</P>
          {Array.from({ length: Math.max(current.slots.length, 1) }, (_, index) => (
            <VisiblePanel key={`${current.id}:${index}`} panel={{ space: current, slot: current.slots[index], index }} />
          ))}
          <HomeScreenActions kind="space" id={current.id} name={current.name}
            panelLine={current.slots[0] ? label(current.slots[0].tabs[current.slots[0].active_tab] ?? '') : undefined} />
          <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6 }}>
            <Button label="Previous Space" variant="secondary" disabled={shown <= 0} onPress={() => move(-1)} />
            <Button label="Next Space" variant="secondary" disabled={shown >= spaces.length - 1} onPress={() => move(1)} />
          </View>
        </>}
      </Screen>
    </View>
  </SafeAreaView>;
}

/** The first tab: the person's Spaces, or Home on a box that has no Spaces yet. */
export function SpacesTab() {
  const { api } = useSignedIn();
  return api.spaces ? <SpacesScreen /> : <HomeScreen />;
}
