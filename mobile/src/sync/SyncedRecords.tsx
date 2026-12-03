// SPDX-License-Identifier: Apache-2.0
// A built-in app's record list read from the phone's local copy (G3): opens at once, works offline, and shows
// when it last matched the box. New records go to the queue and then to the box.
import { useNavigation } from '@react-navigation/native';
import type { NativeStackNavigationProp } from '@react-navigation/native-stack';
import { useEffect, useState } from 'react';
import { Pressable, TextInput, View } from 'react-native';
import { useHubData } from '../data';
import { formatAgo } from '../lib/time';
import type { RootParams } from '../nav';
import { Badge, Button, Card, P, s } from '../ui/bits';
import { useTheme } from '../ui/theme';
import { useSync } from './SyncProvider';
import type { LocalRecord } from './store';

export function SyncedRecords({ appId }: { appId: string }) {
  const sync = useSync();
  const t = useTheme();
  const nav = useNavigation<NativeStackNavigationProp<RootParams>>();
  const kind = useHubData().builtinApps?.find((a) => a.id === appId)?.kinds?.[0];
  const [rows, setRows] = useState<LocalRecord[]>();
  const [title, setTitle] = useState('');
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let alive = true;
    sync.records(appId).then((r) => { if (alive) setRows(r); }, () => { if (alive) setFailed(true); });
    return () => { alive = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [appId, sync.revision]);
  const at = sync.lastSynced[appId];
  const add = async () => {
    if (!kind || !title.trim()) return;
    await sync.create(appId, { kind, title: title.trim(), body: '', tags: [] });
    setTitle('');
  };
  return (
    <>
      <P muted small>
        {at ? `Last synced ${formatAgo(Math.floor((Date.now() - at) / 1000))}` : 'Not synced yet'}{sync.online ? '' : '. Offline: showing what is saved on this phone'}
      </P>
      {kind && (
        <Card>
          <TextInput accessibilityLabel="New record title" placeholder="New record" placeholderTextColor={t.muted} maxLength={200}
            style={{ color: t.text, borderColor: t.border, borderWidth: 1, padding: 12 }} value={title} onChangeText={setTitle} />
          <Button label="Add" disabled={!title.trim()} onPress={() => void add()} />
        </Card>
      )}
      {failed && <P>Could not read this phone's saved copy.</P>}
      {rows && rows.length === 0 && <P muted>No records yet.</P>}
      {rows?.map((r) => (
        <Pressable key={r.id} accessibilityRole="button" accessibilityLabel={r.title}
          onPress={() => nav.push('BuiltinApp', { id: appId, recordId: r.id })}>
          <Card>
            <View style={s.row}><View style={{ flex: 1 }}><P>{r.title}</P></View>{r.local && <Badge label="Waiting to send" tone="info" />}</View>
            {r.tags.length ? <P muted small>{r.tags.join(', ')}</P> : null}
          </Card>
        </Pressable>
      ))}
    </>
  );
}
