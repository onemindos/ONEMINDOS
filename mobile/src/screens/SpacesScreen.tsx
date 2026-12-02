// SPDX-License-Identifier: Apache-2.0
import { useFocusEffect, useNavigation, useRoute, type RouteProp } from '@react-navigation/native';
import type { SpacesDocument } from '@onemind/sdk';
import { useCallback, useMemo, useState } from 'react';
import { PanResponder, View } from 'react-native';
import { useHubData } from '../data';
import type { RootParams } from '../nav';
import { HomeScreenActions } from './HomeScreenActions';
import { useSignedIn } from '../session';
import { Button, Card, H1, H2, P, Screen } from '../ui/bits';
import { HealthCard } from './HomeScreen';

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
  if (id === 'health') return <HealthCard />;
  if (id === 'approvals') return <>
    <P>{data.actions === undefined ? 'Approvals are unavailable.' : `${data.pendingCount} awaiting a decision`}</P>
    <Button label="Open Approvals" variant="secondary" onPress={() => nav.navigate('Tabs', { screen: 'Approvals' }, { pop: true })} />
  </>;
  if (id === 'apps' || id === 'map' || id === 'home') {
    const tab = { apps: 'Apps', map: 'Map', home: 'Home' }[id] as 'Apps' | 'Map' | 'Home';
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

export function SpacesScreen() {
  const { api } = useSignedIn();
  const wanted = useRoute<RouteProp<RootParams, 'Spaces'>>().params?.space;
  const [state, setState] = useState<{ doc?: SpacesDocument; error?: string }>({});
  const [readVersion, setReadVersion] = useState(0);
  const [position, setPosition] = useState<number>();
  useFocusEffect(useCallback(() => {
    let present = true;
    void api.spaces?.().then(
      doc => { if (present) setState({ doc }); },
      () => { if (present) setState({ error: 'Could not read your Spaces from the box.' }); },
    );
    return () => { present = false; };
  }, [api, readVersion]));

  const { doc, error } = state;
  const panels = useMemo(() => doc ? spacePanels(doc) : [], [doc]);
  const pinned = wanted ? panels.findIndex(panel => panel.space.id === wanted) : -1; // a pinned Space icon opens that Space
  const initial = pinned >= 0 ? pinned : Math.max(0, panels.findIndex(panel => panel.space.id === doc?.active_space_id));
  const shown = Math.min(position ?? initial, panels.length - 1);
  const panel = panels[shown];
  const move = useCallback((delta: number) => {
    setPosition(previous => Math.max(0, Math.min(panels.length - 1, (previous ?? initial) + delta)));
  }, [panels.length, initial]);
  const swipe = useMemo(() => PanResponder.create({
    onMoveShouldSetPanResponderCapture: (_, gesture) => Math.abs(gesture.dx) > 16 && Math.abs(gesture.dx) > 2 * Math.abs(gesture.dy),
    onPanResponderRelease: (_, gesture) => { if (Math.abs(gesture.dx) >= 44) move(gesture.dx < 0 ? 1 : -1); },
  }), [move]);

  return <View {...swipe.panHandlers} style={{ flex: 1 }}>
    <Screen testID="spaces-screen">
      {!api.spaces && <P muted>Spaces are unavailable on this box.</P>}
      {api.spaces && !doc && !error && <P>Reading your Spaces…</P>}
      {error && <>
        <P>{error}</P>
        <Button label="Try again" variant="secondary" onPress={() => setReadVersion(v => v + 1)} />
      </>}
      {panel && <>
        <H1>{panel.space.name}</H1>
        {panel.slot && <P muted>{`Panel ${panel.index + 1} of ${panel.space.slots.length}`}</P>}
        <VisiblePanel key={`${panel.space.id}:${panel.index}`} panel={panel} />
        <HomeScreenActions kind="space" id={panel.space.id} name={panel.space.name}
          panelLine={panel.slot ? label(panel.slot.tabs[panel.slot.active_tab] ?? '') : undefined} />
        <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6 }}>
          <Button label="Previous panel or Space" variant="secondary" disabled={shown <= 0} onPress={() => move(-1)} />
          <Button label="Next panel or Space" variant="secondary" disabled={shown >= panels.length - 1} onPress={() => move(1)} />
        </View>
      </>}
    </Screen>
  </View>;
}
