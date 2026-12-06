// SPDX-License-Identifier: Apache-2.0
// One file or folder in Files: Details (what the box knows, a preview), Share link, Rename and Delete (to the trash).
// Rename, delete and share links may FILE a request an owner approves; the answer says so in plain words.
import { useState } from 'react';
import { Image, Text, TextInput, View } from 'react-native';
import { OP } from '../../api/client';
import type { FilePreview, FileStat } from '../../api/types';
import { formatBytes, requestError } from '../../lib/manage';
import { useSignedIn } from '../../session';
import { Button, Card, Notice, P, s } from '../../ui/bits';
import { font, space, useTheme } from '../../ui/theme';

const WEEK_MS = 7 * 24 * 3600 * 1000;
type Panel = { kind: 'details'; stat?: FileStat; preview?: FilePreview; error?: string } | { kind: 'rename'; name: string } | { kind: 'delete' } | { kind: 'share'; url?: string };

export function FileActions({ root, path, name, isDir, onChanged }: { root: string; path: string; name: string; isDir: boolean; onChanged: () => Promise<void> | void }) {
  const t = useTheme();
  const { api, features } = useSignedIn();
  const [panel, setPanel] = useState<Panel>();
  const [msg, setMsg] = useState<{ text: string; ok: boolean }>();
  const can = (op: string) => features.has(op);
  const showDetails = can(OP.filesStat) && !!api.filesStat;
  const showShare = !isDir && can(OP.filesShareCreate) && !!api.filesShareCreate;
  const showOps = can(OP.filesOps) && !!api.filesOp;
  if (!showDetails && !showShare && !showOps) return null;

  const pending = (r: { state?: string }) => (r.state === 'awaiting_approval' ? ' It waits for an owner to approve in Needs you.' : '');
  async function run(job: () => Promise<{ state?: string }>, done: string, what: string) {
    setMsg(undefined);
    try { const r = await job(); setMsg({ text: `${done}${pending(r)}`, ok: true }); setPanel(undefined); await onChanged(); } catch (e) { setMsg({ text: requestError(e, what).text, ok: false }); }
  }
  async function openDetails() {
    setPanel({ kind: 'details' });
    try {
      const stat = await api.filesStat!(root, path);
      const preview = api.filesPreview && can(OP.filesPreview) ? await api.filesPreview(root, path).catch(() => undefined) : undefined;
      setPanel({ kind: 'details', stat, preview });
    } catch (e) { setPanel({ kind: 'details', error: requestError(e, 'reading the details').text }); }
  }
  const thumb = !isDir && can(OP.filesThumbnail) && api.filesThumbnailRequest ? api.filesThumbnailRequest(root, path, 256) : undefined;
  return (
    <View style={{ gap: space.xs }}>
      <View style={s.wrap}>
        {showDetails ? <Button testID={`details-${name}`} variant="secondary" label="Details" onPress={() => void openDetails()} /> : null}
        {showShare ? <Button testID={`share-${name}`} variant="secondary" label="Share link" onPress={() => setPanel({ kind: 'share' })} /> : null}
        {showOps ? <Button testID={`rename-${name}`} variant="secondary" label="Rename" onPress={() => setPanel({ kind: 'rename', name })} /> : null}
        {showOps ? <Button testID={`delete-${name}`} variant="secondary" label="Delete" onPress={() => setPanel({ kind: 'delete' })} /> : null}
      </View>
      {msg ? <Notice tone={msg.ok ? 'info' : 'bad'} text={msg.text} /> : null}
      {panel?.kind === 'details' ? (
        <Card testID={`details-panel-${name}`}>
          {panel.error ? <Notice tone="bad" text={panel.error} /> : null}
          {!panel.stat && !panel.error ? <P muted>Reading…</P> : null}
          {panel.stat ? <P>{panel.stat.type === 'dir' ? 'Folder' : formatBytes(panel.stat.size ?? 0)}. Changed {new Date(panel.stat.mtime).toLocaleString()}.</P> : null}
          {panel.preview?.image ? <P muted small>Picture, {panel.preview.image.width} by {panel.preview.image.height}.</P> : null}
          {thumb && panel.preview?.image ? <Image testID={`thumb-${name}`} accessibilityLabel={`Preview of ${name}`} source={{ uri: thumb.url, headers: thumb.headers }} style={{ width: 160, height: 160, borderRadius: 8 }} resizeMode="cover" /> : null}
          {panel.preview?.text ? <Text style={{ color: t.text, fontSize: font.sm }}>{panel.preview.text.excerpt}{panel.preview.text.truncated ? '…' : ''}</Text> : null}
          <Button variant="secondary" label="Done" onPress={() => setPanel(undefined)} />
        </Card>
      ) : null}
      {panel?.kind === 'rename' ? (
        <Card>
          <TextInput testID={`rename-input-${name}`} accessibilityLabel="New name" value={panel.name} onChangeText={(v) => setPanel({ kind: 'rename', name: v })} autoCapitalize="none" autoCorrect={false}
            style={{ borderWidth: 1, borderColor: t.borderStrong, borderRadius: 8, padding: space.sm, color: t.text }} />
          <View style={s.wrap}>
            <Button testID={`rename-save-${name}`} label="Rename" disabled={!panel.name.trim() || panel.name === name} onPress={() => void run(() => api.filesOp!({ op: 'rename', root, path, name: panel.name.trim() }), `Renamed to ${panel.name.trim()}.`, 'renaming')} />
            <Button variant="secondary" label="Cancel" onPress={() => setPanel(undefined)} />
          </View>
        </Card>
      ) : null}
      {panel?.kind === 'delete' ? (
        <Card>
          <P>Move {name} to the trash? You can put it back from Manage files, Trash.</P>
          <View style={s.wrap}>
            <Button testID={`delete-confirm-${name}`} variant="danger" label="Move to the trash" onPress={() => void run(() => api.filesOp!({ op: 'trash', root, path }), `${name} is in the trash.`, 'deleting')} />
            <Button variant="secondary" label="Keep it" onPress={() => setPanel(undefined)} />
          </View>
        </Card>
      ) : null}
      {panel?.kind === 'share' ? (
        <Card>
          {panel.url ? (
            <Notice testID={`share-url-${name}`} text={`Link (shown once): ${panel.url}. It lasts 7 days and works after an owner approves it.`} />
          ) : (
            <>
              <P>Make a link to {name} that lasts 7 days? An owner approves it before it works.</P>
              <View style={s.wrap}>
                <Button testID={`share-make-${name}`} label="Make the link" onPress={() => {
                  setMsg(undefined);
                  void (async () => {
                    try {
                      const r = await api.filesShareCreate!({ name, items: [{ kind: 'file', root, path }], expires_at: new Date(Date.now() + WEEK_MS).toISOString() });
                      setPanel({ kind: 'share', url: r.one_time.url });
                    } catch (e) { setMsg({ text: requestError(e, 'making the link').text, ok: false }); }
                  })();
                }} />
                <Button variant="secondary" label="Cancel" onPress={() => setPanel(undefined)} />
              </View>
            </>
          )}
          {panel.url ? <Button variant="secondary" label="Done" onPress={() => setPanel(undefined)} /> : null}
        </Card>
      ) : null}
    </View>
  );
}
