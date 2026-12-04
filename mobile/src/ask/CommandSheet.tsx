// SPDX-License-Identifier: Apache-2.0
// "Ask or open anything" (G1g): one field over the box's own search (apps, settings pages, files, tips). A command such
// as "stop Jellyfin" does not run: it shows the plan the box would follow and files a request that waits in Needs you.
import { useNavigation } from '@react-navigation/native';
import { useEffect, useRef, useState } from 'react';
import { Modal, Pressable, ScrollView, Text, TextInput, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import type { SearchHit } from '../api/client';
import type { CatalogApp } from '../api/types';
import { LIFECYCLE_LABEL, previewLifecycle, requestError, requestLifecycle } from '../lib/manage';
import { useSignedIn } from '../session';
import { Button, Notice, P } from '../ui/bits';
import { font, space, useTheme } from '../ui/theme';
import { hitTarget, parseAppCommand, type AppCommand } from './commands';

export function CommandSheet({ visible, onClose }: { visible: boolean; onClose: () => void }) {
  const t = useTheme();
  const nav = useNavigation();
  const { api, canRequest } = useSignedIn();
  const [text, setText] = useState('');
  const [hits, setHits] = useState<SearchHit[]>([]);
  const [apps, setApps] = useState<CatalogApp[]>([]);
  const [state, setState] = useState<'idle' | 'searching' | 'failed'>('idle');
  const [note, setNote] = useState<{ text: string; tone: 'ok' | 'warn' | 'bad' }>();
  const seq = useRef(0);

  useEffect(() => {
    if (visible) void api.apps().then(setApps, () => setApps([]));
  }, [api, visible]);

  useEffect(() => {
    const q = text.trim();
    const mine = ++seq.current;
    setNote(undefined);
    if (q.length < 2 || !api.search) { setHits([]); setState('idle'); return; }
    setState('searching');
    const timer = setTimeout(() => {
      void api.search!(q).then(
        (rows) => { if (mine === seq.current) { setHits(rows); setState('idle'); } },
        () => { if (mine === seq.current) { setHits([]); setState('failed'); } },
      );
    }, 250);
    return () => clearTimeout(timer);
  }, [api, text]);

  const command = parseAppCommand(text, apps);

  async function ask(c: AppCommand) {
    try {
      const p = await previewLifecycle(api, c.app.id, c.type);
      if (p.refused) { setNote({ text: `The box will not file this now: ${p.preview.reason ?? 'the app is in a state it cannot do this from'}.`, tone: 'warn' }); return; }
      await requestLifecycle(api, c.app.id, c.type, p.preview.plan_sha256);
      setNote({ text: `Asked to ${LIFECYCLE_LABEL[c.type].toLowerCase()} ${c.app.name}. Nothing has changed yet: it waits in Needs you until an owner decides.`, tone: 'ok' });
    } catch (e) {
      setNote({ text: requestError(e, `${LIFECYCLE_LABEL[c.type].toLowerCase()} ${c.app.name}`).text, tone: 'bad' });
    }
  }

  function open(hit: SearchHit) {
    const target = hitTarget(hit);
    if (!target) { setNote({ text: 'This phone has no screen for that yet. Open it on your box\'s dashboard.', tone: 'warn' }); return; }
    onClose();
    (nav.navigate as (s: string, p?: unknown) => void)(target.screen, target.params);
  }

  return (
    <Modal visible={visible} animationType="slide" onRequestClose={onClose}>
      <SafeAreaView style={{ flex: 1, backgroundColor: t.bg, padding: space.lg, gap: space.md }} testID="command-sheet">
        <View style={{ flexDirection: 'row', gap: space.md, alignItems: 'center' }}>
          <TextInput
            testID="command-input" accessibilityLabel="Ask or open anything" autoFocus value={text} onChangeText={setText}
            placeholder="Ask or open anything…" placeholderTextColor={t.muted} maxLength={200} autoCapitalize="none" autoCorrect={false}
            style={{ flex: 1, minHeight: 48, borderWidth: 1, borderColor: t.borderStrong, borderRadius: 12, color: t.text, paddingHorizontal: space.md, fontSize: font.md }}
          />
          <Button testID="command-close" variant="secondary" label="Close" onPress={onClose} />
        </View>
        {command ? (
          <Button testID="command-ask" label={`Ask to ${LIFECYCLE_LABEL[command.type].toLowerCase()} ${command.app.name}`} onPress={() => void ask(command)} disabled={canRequest === 'no'} />
        ) : null}
        {command && canRequest === 'no' ? <P muted small>Only an owner (or an agent) can ask for changes.</P> : null}
        {note ? <Notice text={note.text} tone={note.tone} /> : null}
        <ScrollView contentContainerStyle={{ gap: space.sm }} keyboardShouldPersistTaps="handled">
          {state === 'failed' ? <Notice text="The box could not search just now. Check your connection and try again." tone="warn" /> : null}
          {state === 'idle' && text.trim().length >= 2 && hits.length === 0 && !command ? <P muted>Nothing on your box matches that. To ask Legacy instead, close this and type it in the Ask field.</P> : null}
          {hits.map((h) => (
            <Pressable key={`${h.provider}:${h.id}`} testID={`hit-${h.id}`} accessibilityRole="button" onPress={() => open(h)}
              style={{ minHeight: 48, padding: space.md, borderRadius: 12, borderWidth: 1, borderColor: t.border, backgroundColor: t.card }}>
              <Text style={{ color: t.text, fontSize: font.md, fontWeight: font.semibold }}>{h.title}</Text>
              <Text style={{ color: t.muted, fontSize: font.sm }}>{h.subtitle || h.type}</Text>
            </Pressable>
          ))}
        </ScrollView>
      </SafeAreaView>
    </Modal>
  );
}
