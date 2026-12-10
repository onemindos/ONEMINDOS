// SPDX-License-Identifier: Apache-2.0
// Files > Trash and Held downloads. Emptying the trash and letting a held download into Files FILE a request that
// an owner approves; putting an item back and deleting a held download for good happen at once.
import { useState } from 'react';
import { Text, View } from 'react-native';
import { formatBytes } from '../../lib/manage';
import { requestError } from '../../lib/manage';
import { useLoad } from '../../lib/useLoad';
import { uuidv4 } from '../../lib/uuid';
import { useSignedIn } from '../../session';
import { Badge, Button, Card, H2, Loading, Notice, P, s } from '../../ui/bits';
import { font, space, useTheme } from '../../ui/theme';
import { FilesChoice } from './FilesChoice';

const VERDICT: Record<string, string> = { infected: 'A virus was found', name: 'The name is not allowed', executable: 'It is a program', archive: 'It is an archive', unscanned: 'It could not be scanned', clean: 'Clean, waiting for room in Files' };

export function FilesTrash() {
  const t = useTheme();
  const { api } = useSignedIn();
  const [which, setWhich] = useState<'home' | 'shared'>('home');
  const list = useLoad(() => api.filesTrash!(which), [api, which]);
  const [msg, setMsg] = useState<{ text: string; ok: boolean }>();
  const [armed, setArmed] = useState(false);
  async function act(job: () => Promise<unknown>, done: string, what: string) {
    setMsg(undefined);
    try { await job(); setMsg({ text: done, ok: true }); } catch (e) { setMsg({ text: requestError(e, what).text, ok: false }); }
    setArmed(false);
    await list.reload();
  }
  return (
    <View testID="files-trash" style={{ gap: space.sm }}>
      <H2>Trash</H2>
      <View style={s.wrap}>
        <FilesChoice testID="trash-home" selected={which === 'home'} label="My files" onPress={() => setWhich('home')} />
        <FilesChoice testID="trash-shared" selected={which === 'shared'} label="Shared" onPress={() => setWhich('shared')} />
      </View>
      {msg ? <Notice tone={msg.ok ? 'info' : 'bad'} text={msg.text} /> : null}
      {list.loading ? <Loading what="trash" /> : null}
      {list.error ? <Notice tone="bad" text={requestError(list.error, 'reading the trash').text} /> : null}
      {!list.loading && !list.error && (list.data ?? []).length === 0 ? <P muted>The trash is empty.</P> : null}
      {(list.data ?? []).map((i) => (
        <Card key={i.id} testID={`trash-item-${i.id}`}>
          <View style={s.row}>
            <Text style={{ color: t.text, fontSize: font.md, flexShrink: 1 }}>{i.name}</Text>
            <Text style={{ color: t.muted, fontSize: font.sm }}>{i.type === 'dir' ? 'Folder' : formatBytes(i.size)}</Text>
          </View>
          <P muted small>Removed {new Date(i.trashed_at).toLocaleDateString()}. Gone for good on {new Date(i.purge_at).toLocaleDateString()}.</P>
          <Button testID={`trash-restore-${i.id}`} variant="secondary" label="Put back" onPress={() => void act(() => api.filesOp!({ op: 'restore_trash', trash_id: i.id }), `${i.name} is back.`, 'putting it back')} />
        </Card>
      ))}
      {(list.data ?? []).length > 0 && api.filesTrashEmpty ? (
        armed ? (
          <Card>
            <P>Empty the {which === 'home' ? 'trash for My files' : 'shared trash'}? This asks an owner to approve, and then the items are gone for good.</P>
            <View style={s.wrap}>
              <Button testID="trash-empty-confirm" variant="danger" label="Ask to empty it" onPress={() => void act(() => api.filesTrashEmpty!(which, uuidv4()), 'Asked. Nothing is deleted until an owner approves.', 'emptying the trash')} />
              <Button variant="secondary" label="Keep it" onPress={() => setArmed(false)} />
            </View>
          </Card>
        ) : <Button testID="trash-empty" variant="secondary" label="Empty the trash" onPress={() => setArmed(true)} />
      ) : null}
    </View>
  );
}

export function FilesHeld() {
  const t = useTheme();
  const { api } = useSignedIn();
  const list = useLoad(() => api.filesHeldDownloads!(), [api]);
  const [msg, setMsg] = useState<{ text: string; ok: boolean }>();
  async function act(job: () => Promise<unknown>, done: string, what: string) {
    setMsg(undefined);
    try { await job(); setMsg({ text: done, ok: true }); } catch (e) { setMsg({ text: requestError(e, what).text, ok: false }); }
    await list.reload();
  }
  return (
    <View testID="files-held" style={{ gap: space.sm }}>
      <H2>Held downloads</H2>
      <P muted small>Files the browser downloaded wait here until they are checked. Letting one into Files asks an owner to approve.</P>
      {msg ? <Notice tone={msg.ok ? 'info' : 'bad'} text={msg.text} /> : null}
      {list.loading ? <Loading what="held downloads" /> : null}
      {list.error ? <Notice tone="bad" text={requestError(list.error, 'reading held downloads').text} /> : null}
      {!list.loading && !list.error && (list.data ?? []).length === 0 ? <P muted>Nothing is being held.</P> : null}
      {(list.data ?? []).map((h) => (
        <Card key={h.id} testID={`held-${h.id}`}>
          <View style={s.row}>
            <Text style={{ color: t.text, fontSize: font.md, flexShrink: 1 }}>{h.name}</Text>
            <Badge label={VERDICT[h.verdict] ?? h.verdict} tone={h.verdict === 'clean' ? 'ok' : 'warn'} />
          </View>
          <P muted small>{formatBytes(h.size)}. {h.reason}</P>
          <View style={s.wrap}>
            <Button testID={`held-release-${h.id}`} label="Let it into Files" onPress={() => void act(() => api.filesDownloadRelease!(h.id, uuidv4()), 'Asked. It moves into Files when an owner approves.', 'letting it into Files')} />
            <Button testID={`held-discard-${h.id}`} variant="danger" label="Delete it" onPress={() => void act(() => api.filesDownloadDiscard!(h.id), `${h.name} was deleted.`, 'deleting it')} />
          </View>
        </Card>
      ))}
    </View>
  );
}
