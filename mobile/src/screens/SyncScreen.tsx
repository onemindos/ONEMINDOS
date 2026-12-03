// SPDX-License-Identifier: Apache-2.0
// Sync (G3): what is saved on this phone, when it last matched the box, what is waiting, and the changes that
// need a decision. Reachable from Me > Sync and from the banner on every screen.
import { Text, View } from 'react-native';
import { useHubData } from '../data';
import { formatAgo } from '../lib/time';
import { Badge, Button, Card, H1, H2, P, Screen, s } from '../ui/bits';
import { useSyncOptional } from '../sync/SyncProvider';
import { SNAPSHOT_WORD, type SnapshotKind } from '../sync/snapshots';
import type { LocalRecord, OutboxEntry } from '../sync/store';
import { useTheme } from '../ui/theme';

const verb = { create: 'New', update: 'Edit', delete: 'Delete' } as const;

function Version({ label, who, rec, text }: { label: string; who: string; rec?: Pick<LocalRecord, 'title' | 'body' | 'tags'> | null; text?: string }) {
  const t = useTheme();
  return (
    <View style={{ gap: 2 }} accessibilityLabel={`${who}: ${rec ? rec.title : text ?? 'deleted'}`}>
      <Text style={{ color: t.muted, fontWeight: '600' }}>{label}</Text>
      {rec ? <><P>{rec.title}</P>{rec.body ? <P muted small>{rec.body.slice(0, 280)}</P> : null}</> : <P muted>{text ?? 'Deleted on the box.'}</P>}
    </View>
  );
}

function Change({ e, appName, onResolve, onDiscard }: { e: OutboxEntry; appName: string; onResolve: (seq: number, how: 'keep_mine' | 'use_box') => void; onDiscard: (seq: number) => void }) {
  const mine = e.fields ? { title: e.fields.title, body: e.fields.body ?? '', tags: e.fields.tags ?? [] } : null;
  return (
    <Card testID={`sync-change-${e.seq}`}>
      <View style={s.row}><Badge label={e.state === 'conflict' ? 'Needs your decision' : e.state === 'rejected' ? 'Refused' : 'Waiting'} tone={e.state === 'pending' ? 'info' : 'warn'} /><P small muted>{appName} · {verb[e.op]}</P></View>
      {e.state === 'conflict' && (
        <>
          <P>The box changed this record after you started. Nothing was overwritten. Pick the version to keep.</P>
          {mine ? <Version label="Your change" who="Your change" rec={mine} /> : <Version label="Your change" who="Your change" text="Delete this record" />}
          <Version label="On the box now" who="On the box" rec={e.box} />
          <View style={s.row}>
            <Button label="Keep mine" onPress={() => onResolve(e.seq, 'keep_mine')} />
            <Button label="Use the box version" variant="secondary" onPress={() => onResolve(e.seq, 'use_box')} />
          </View>
        </>
      )}
      {e.state === 'rejected' && (
        <>
          <P>{e.error ?? 'The box did not accept this change.'}</P>
          {mine && <Version label="Your change" who="Your change" rec={mine} />}
          <View style={s.row}>
            <Button label="Try again" onPress={() => onResolve(e.seq, 'keep_mine')} />
            <Button label="Discard" variant="danger" onPress={() => onDiscard(e.seq)} />
          </View>
        </>
      )}
      {e.state === 'pending' && (mine ? <Version label="Will be sent" who="Waiting change" rec={mine} /> : <P muted>Will be sent when the box is reachable.</P>)}
    </Card>
  );
}

export function SyncScreen() {
  const sync = useSyncOptional();
  const { builtinApps } = useHubData();
  const name = (id: string) => builtinApps?.find((a) => a.id === id)?.name ?? id;
  if (!sync?.ready) {
    return <Screen testID="sync"><H1>Sync</H1><P muted>Local data is not available on this phone yet. Sign in to a box to keep a copy of your records here.</P></Screen>;
  }
  const apps = Object.keys({ ...sync.lastSynced, ...sync.counts }).sort();
  const open = sync.outbox;
  return (
    <Screen testID="sync">
      <H1>Sync</H1>
      <Card>
        <View style={s.row}><Badge label={sync.online ? 'Connected' : 'Offline'} tone={sync.online ? 'ok' : 'warn'} /><P small muted>{sync.syncing ? 'Syncing…' : `${sync.waiting} waiting`}</P></View>
        <P muted small>
          {sync.online
            ? 'Your records are copied to this phone and changes you make here go to your box straight away.'
            : 'Your box is out of reach. You can keep working; changes are saved here and sent when it answers.'}
        </P>
        <Button label="Sync now" variant="secondary" disabled={sync.syncing} onPress={() => void sync.syncNow()} />
      </Card>
      {open.length > 0 && <H2>Changes</H2>}
      {open.map((e) => <Change key={e.seq} e={e} appName={name(e.appId)} onResolve={(q, how) => void sync.resolve(q, how)} onDiscard={(q) => void sync.discard(q)} />)}
      <H2>Saved on this phone</H2>
      {(Object.keys(SNAPSHOT_WORD) as SnapshotKind[]).filter((k) => sync.saved[k] !== undefined).map((k) => (
        <Card key={k} testID={`sync-saved-${k}`}>
          <P>{SNAPSHOT_WORD[k]}</P>
          <P muted small>Read-only copy · saved {formatAgo(Math.floor((Date.now() - sync.saved[k]!) / 1000))}. Shown only when your box is out of reach.</P>
        </Card>
      ))}
      {apps.length === 0 && Object.keys(sync.saved).length === 0 && <P muted>Nothing saved yet. Records are copied here the first time the box is reached.</P>}
      {apps.map((id) => {
        const at = sync.lastSynced[id];
        return (
          <Card key={id} testID={`sync-app-${id}`}>
            <P>{name(id)}</P>
            <P muted small>{sync.counts[id] ?? 0} {(sync.counts[id] ?? 0) === 1 ? 'record' : 'records'} · {at ? `last synced ${formatAgo(Math.floor((Date.now() - at) / 1000))}` : 'not synced yet'}</P>
          </Card>
        );
      })}
    </Screen>
  );
}
