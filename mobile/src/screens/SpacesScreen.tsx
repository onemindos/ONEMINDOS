// SPDX-License-Identifier: Apache-2.0
import { useFocusEffect, useRoute, type RouteProp } from '@react-navigation/native';
import type { SpacesDocument } from '@onemind/sdk';
import { useCallback, useMemo, useRef, useState } from 'react';
import { PanResponder, View } from 'react-native';
import { ApiError } from '../api/types';
import type { TabParams } from '../nav';
import { HomeScreenActions } from './HomeScreenActions';
import { useSignedIn } from '../session';
import { Button, Card, H1, Notice, P, Screen } from '../ui/bits';
import { radius, useTheme } from '../ui/theme';
import { SpaceEditor } from '../spaces/SpaceEditor';
import { panelLabel, replaceSpace, sizeAt, type Space } from '../spaces/model';
import { PanelCard } from '../spaces/panels';
import { HomeScreen } from './HomeScreen';
import { savedLine } from '../sync/useSaved';
import { useSyncOptional } from '../sync/SyncProvider';
import { ArrivalCard } from '../places/ArrivalCard';

export function spacePanels(doc: SpacesDocument) {
  return doc.spaces.flatMap(space => Array.from(
    { length: Math.max(space.slots.length, 1) }, (_, index) => ({ space, slot: space.slots[index], index }),
  ));
}

const PANEL_ROW = 132;

/** The panels of one Space as a two-column grid of live cards; a long press on a card starts editing. */
function VisiblePanel({ space, index, edit }: { space: SpacesDocument['spaces'][number]; index: number; edit?: () => void }) {
  const t = useTheme();
  const [tab, setTab] = useState<number>();
  const slot = space.slots[index];
  if (!slot) return <Card><P muted>{space.kind === 'desktop' ? 'Open the desktop on your box.' : 'This Space has no panels.'}</P></Card>;
  const current = tab !== undefined && tab < slot.tabs.length ? tab : slot.active_tab;
  const size = sizeAt(space, index);
  const wide = size !== '1x1';
  return <View style={{ width: wide ? '100%' : '48.5%', gap: 4 }}>
    <View style={{ minHeight: size === '2x2' ? 2 * PANEL_ROW + 8 : PANEL_ROW, borderRadius: radius, borderWidth: 1, borderColor: t.border, backgroundColor: t.card, overflow: 'hidden' }}>
      <PanelCard id={slot.tabs[current]!} size={size} onLongPress={edit} />
    </View>
    {slot.tabs.length > 1 && <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6 }}>
      {slot.tabs.map((id, i) => i !== current && (
        <Button key={i} label={`Show ${panelLabel(id)} tab`} variant="secondary" onPress={() => setTab(i)} />
      ))}
    </View>}
  </View>;
}

/** Space by Space: swipe (or use the buttons) between the person's Spaces; each Space shows its panels as live cards. */
export function SpacesScreen() {
  const { api } = useSignedIn();
  const wanted = useRoute<RouteProp<TabParams, 'Home'>>().params?.space;
  const [state, setState] = useState<{ doc?: SpacesDocument; etag?: string; error?: string; savedAt?: number }>({});
  // G3b: each good read is kept on the phone; when the box cannot be reached the last one is shown, for reading only.
  const sync = useSyncOptional();
  const syncRef = useRef(sync);
  syncRef.current = sync;
  const syncReady = !!sync?.ready;
  const [readVersion, setReadVersion] = useState(0);
  const [position, setPosition] = useState<number>();
  const [draft, setDraft] = useState<Space>();
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<{ text: string; stale: boolean }>();
  useFocusEffect(useCallback(() => {
    let present = true;
    const read = api.spacesRead
      ? api.spacesRead()
      : api.spaces?.().then(doc => ({ doc, etag: undefined as string | undefined }));
    void read?.then(
      ({ doc, etag }) => {
        if (present) setState({ doc, etag: etag || undefined });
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

  const { doc, etag, error, savedAt } = state;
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

  // Editing needs the box's save route and the ETag from the read; without them the Spaces are read only.
  const canEdit = !!api.saveSpaces && !!etag && savedAt === undefined && current?.kind === 'panels';
  const startEdit = canEdit ? () => { setSaveError(undefined); setDraft(current); } : undefined;
  const stopEdit = () => { setDraft(undefined); setSaveError(undefined); };
  const save = async () => {
    if (!doc || !draft || !etag || !api.saveSpaces) return;
    setSaving(true);
    setSaveError(undefined);
    try {
      const saved = await api.saveSpaces(replaceSpace(doc, draft), etag);
      setState({ doc: saved.doc, etag: saved.etag || undefined });
      setDraft(undefined);
    } catch (e) {
      const stale = e instanceof ApiError && (e.status === 412 || e.code === 'stale_precondition');
      setSaveError({
        stale,
        text: stale ? 'Your Spaces changed on another device. Reload them, then make your change again.'
          : e instanceof ApiError && e.code === 'permission_denied' ? 'Only a person can change Spaces, not an agent or token.'
          : 'Could not save to the box. Your changes are still here; try again.',
      });
    } finally {
      setSaving(false);
    }
  };
  const reload = () => { stopEdit(); setState({}); setReadVersion(v => v + 1); };

  return <View style={{ flex: 1 }}>
    <View {...(draft ? {} : swipe.panHandlers)} style={{ flex: 1 }}>
      <Screen testID="spaces-screen">
        <ArrivalCard spaces={doc?.spaces} panelContent={(id) => <View style={{ minHeight: PANEL_ROW }}><PanelCard id={id} size="1x1" /></View>} panelLabel={panelLabel} />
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
          {draft
            ? <SpaceEditor space={draft} saved={current} onChange={setDraft} onSave={() => void save()} onCancel={stopEdit}
                onReload={reload} saving={saving} error={saveError} />
            : <>
              <View style={{ flexDirection: 'row', flexWrap: 'wrap', justifyContent: 'space-between', rowGap: 8 }}>
                {Array.from({ length: Math.max(current.slots.length, 1) }, (_, index) => (
                  <VisiblePanel key={`${current.id}:${index}`} space={current} index={index} edit={startEdit} />
                ))}
              </View>
              {startEdit && <Button label="Edit panels" variant="secondary" onPress={startEdit} />}
              {!startEdit && api.saveSpaces && current.kind === 'desktop' && <P muted small>Arrange this desktop Space on your box.</P>}
            </>}
          {!draft && <>
            <HomeScreenActions kind="space" id={current.id} name={current.name}
              panelLine={current.slots[0] ? panelLabel(current.slots[0].tabs[current.slots[0].active_tab] ?? '') : undefined} />
            <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6 }}>
              <Button label="Previous Space" variant="secondary" disabled={shown <= 0} onPress={() => move(-1)} />
              <Button label="Next Space" variant="secondary" disabled={shown >= spaces.length - 1} onPress={() => move(1)} />
            </View>
          </>}
        </>}
      </Screen>
    </View>
  </View>;
}

/** The first tab: the person's Spaces, or Home on a box that has no Spaces yet. */
export function SpacesTab() {
  const { api } = useSignedIn();
  return api.spaces ? <SpacesScreen /> : <HomeScreen />;
}
