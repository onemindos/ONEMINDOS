// SPDX-License-Identifier: Apache-2.0
// Files: browse the folders the box shares with you, save or share a file, and add a file from the phone to a
// folder you may write to, see details, rename, delete, make a share link and make a folder. Each part shows only
// when the hub serves its route; Manage files holds requests, links, trash, held downloads, access and app passwords.
// Photos have their own backup screen.
import { useContext, useState } from 'react';
import { NavigationContext } from '@react-navigation/native';
import { Pressable, Text, TextInput, View } from 'react-native';
import { OP } from '../api/client';
import type { FileVersions } from '../api/types';
import { uploadLocalFile, uploadProblem, type FilesDevice } from '../lib/filesTransfer';
import { formatBytes } from '../lib/manage';
import { useLoad } from '../lib/useLoad';
import { useSignedIn } from '../session';
import { FileActions } from './files/FileActions';
import { Badge, Button, Card, H1, H2, Loading, Notice, P, Screen, s } from '../ui/bits';
import { font, useTheme } from '../ui/theme';

/** "/a/b" -> "/a"; "/a" -> "/". */
export function parentOf(path: string): string {
  const i = path.replace(/\/+$/, '').lastIndexOf('/');
  return i <= 0 ? '/' : path.slice(0, i);
}
export function join(path: string, name: string): string {
  return `${path === '/' ? '' : path.replace(/\/+$/, '')}/${name}`;
}

const BACKUP_BADGE: Record<string, { label: string; tone: 'ok' | 'warn' | 'bad' }> = {
  verified: { label: 'Safe in a backup, restore-checked', tone: 'ok' },
  unverified: { label: 'Backed up, not restore-checked yet', tone: 'warn' },
  stale: { label: 'Backup is out of date', tone: 'warn' },
  failing: { label: 'Backup is failing', tone: 'bad' },
};

function nativeDevice(): FilesDevice {
  // Loaded on first use so the screen (and its tests) never touch native modules until a button is pressed.
  // eslint-disable-next-line @typescript-eslint/no-require-imports
  return (require('../files/native') as typeof import('../files/native')).nativeFiles;
}

export function FilesScreen({ device }: { device?: FilesDevice } = {}) {
  const t = useTheme();
  const { api, features } = useSignedIn();
  const [busy, setBusy] = useState<string>();
  const [msg, setMsg] = useState<{ text: string; tone: 'ok' | 'bad' }>();
  const canDownload = features.has(OP.filesDownload);
  const canUpload = features.has(OP.filesUploads);
  const canHistory = features.has(OP.filesVersions);
  const nav = useContext(NavigationContext);
  const canManage = [OP.filesRequests, OP.filesShares, OP.filesTrash, OP.filesHeldDownloads, OP.filesGrants, OP.appPasswords].some((o) => features.has(o));
  const canOps = features.has(OP.filesOps);
  // The box-wide badge from the backups route (it is not per file: the hub reports no per-file state).
  const backup = useLoad(() => (features.has(OP.backupStatus) ? api.backupStatus().catch(() => undefined) : Promise.resolve(undefined)), [api]);
  const badge = backup.data?.badges?.box ? BACKUP_BADGE[backup.data.badges.box.state] : undefined;
  const [at, setAt] = useState<{ root: string; path: string }>();
  const [history, setHistory] = useState<{ name: string; data?: FileVersions; error?: string }>();
  const roots = useLoad(() => api.filesRoots(), [api]);
  const list = useLoad(() => (at ? api.filesList(at.root, at.path) : Promise.resolve([])), [api, at?.root, at?.path]);

  // A fresh hub answers 503 with reason `storage_unavailable` (seen on a real gateway, MOB-LIVE-01).
  const noStorage = roots.error?.reason === 'storage_unavailable';

  if (roots.loading) return <Loading what="files" />;
  if (!at)
    return (
      <Screen testID="files">
        <H1>Files</H1>
        {roots.error ? <Notice tone={roots.forbidden || noStorage ? 'warn' : 'bad'} text={roots.forbidden ? 'This sign-in has no files.' : noStorage ? 'This hub has no storage for shared files yet.' : `Could not read files: ${roots.error.message}`} /> : null}
        {(roots.data ?? []).length === 0 && !roots.error ? <P muted>No folders are shared with you.</P> : null}
        {(roots.data ?? []).map((r) => (
          <Pressable key={r.root} testID={`root-${r.root}`} accessibilityRole="button" onPress={() => setAt({ root: r.root, path: r.path || '/' })}>
            <Card>
              <View style={s.row}>
                <Text style={{ color: t.text, fontSize: font.md, fontWeight: font.semibold }}>{r.name}</Text>
                <Badge label={r.writable ? 'read and write' : 'read only'} />
              </View>
              <P muted small>
                {r.used_bytes != null ? `${formatBytes(r.used_bytes)} used` : 'size unknown'}
                {r.quota_bytes ? ` of ${formatBytes(r.quota_bytes)}` : ''}
              </P>
            </Card>
          </Pressable>
        ))}
        {canManage && nav ? <Button testID="files-manage" variant="secondary" label="Requests, share links, trash and more" onPress={() => nav.navigate('FilesManage' as never)} /> : null}
      </Screen>
    );

  const dev = () => (device ??= nativeDevice());
  const writable = (roots.data ?? []).find((r) => r.root === at.root)?.writable === true;

  /** Fetch to the phone, then open the system sheet: it offers "Save to Files", other apps and AirDrop/Nearby Share. */
  async function fetchFile(name: string) {
    setBusy(`file-${name}`);
    setMsg(undefined);
    try {
      const local = await dev().download(api.filesDownloadRequest(at!.root, join(at!.path, name)), name);
      await dev().share(local, name);
      setMsg({ text: `${name} was fetched from the hub.`, tone: 'ok' });
    } catch (e) {
      setMsg({ text: `Could not get ${name}: ${uploadProblem(e)}`, tone: 'bad' });
    } finally {
      setBusy(undefined);
    }
  }

  /** Earlier copies of one file, read only: bringing one back is done on the dashboard. */
  async function showHistory(name: string) {
    setHistory({ name });
    try {
      setHistory({ name, data: await api.filesVersions(at!.root, join(at!.path, name)) });
    } catch (e) {
      setHistory({ name, error: e instanceof Error ? e.message : String(e) });
    }
  }

  async function addFile() {
    setBusy('upload');
    setMsg(undefined);
    try {
      const f = await dev().pick();
      if (!f) return;
      await uploadLocalFile(api, f, at!.root, at!.path, (sent, total) => setMsg({ text: `Sending ${f.name}: ${formatBytes(sent)} of ${formatBytes(total)}`, tone: 'ok' }));
      setMsg({ text: `${f.name} is on the hub.`, tone: 'ok' });
      await list.reload();
    } catch (e) {
      setMsg({ text: `Could not add the file: ${uploadProblem(e)}`, tone: 'bad' });
    } finally {
      setBusy(undefined);
    }
  }

  const rootName = (roots.data ?? []).find((r) => r.root === at.root)?.name ?? at.root;
  return (
    <Screen testID="files-folder">
      <H1>{rootName}</H1>
      <P muted small>{at.path}</P>
      {badge ? <Badge label={badge.label} tone={badge.tone} /> : null}
      {msg ? <Notice tone={msg.tone === 'ok' ? 'info' : 'bad'} text={msg.text} /> : null}
      {canUpload && writable ? <Button testID="files-add" label={busy === 'upload' ? 'Sending...' : 'Add a file from this phone'} disabled={busy !== undefined} onPress={() => void addFile()} /> : null}
      <View style={s.wrap}>
        <Pressable testID="files-up" accessibilityRole="button" onPress={() => setAt(at.path === '/' ? undefined : { root: at.root, path: parentOf(at.path) })}>
          <Badge label="← Back" tone="info" />
        </Pressable>
      </View>
      {list.loading ? <Loading what="folder" /> : null}
      {list.error ? <Notice tone="bad" text={`Could not open this folder: ${list.error.message}`} /> : null}
      {!list.loading && !list.error && (list.data ?? []).length === 0 ? <P muted>This folder is empty.</P> : null}
      {(list.data ?? []).map((e) =>
        e.type === 'dir' ? (
          <Pressable key={e.name} testID={`dir-${e.name}`} accessibilityRole="button" onPress={() => setAt({ root: at.root, path: join(at.path, e.name) })}>
            <Card>
              <Text style={{ color: t.text, fontSize: font.md }}>📁 {e.name}</Text>
            </Card>
          </Pressable>
        ) : (
          <Card key={e.name} testID={`file-${e.name}`}>
            <View style={s.row}>
              <Text style={{ color: t.text, fontSize: font.md, flexShrink: 1 }}>{e.name}</Text>
              <Text style={{ color: t.muted, fontSize: font.sm }}>{formatBytes(e.size)}</Text>
            </View>
            {canDownload || canHistory ? (
              <View style={s.wrap}>
                {canDownload ? <Button testID={`save-${e.name}`} variant="secondary" label={busy === `file-${e.name}` ? 'Fetching...' : 'Save or share'} disabled={busy !== undefined} onPress={() => void fetchFile(e.name)} /> : null}
                {canHistory ? <Button testID={`history-${e.name}`} variant="secondary" label="History" onPress={() => void showHistory(e.name)} /> : null}
              </View>
            ) : null}
            <FileActions root={at.root} path={join(at.path, e.name)} name={e.name} isDir={false} onChanged={list.reload} />
          </Card>
        ),
      )}
      {canOps && writable ? <NewFolder root={at.root} path={at.path} onChanged={list.reload} /> : null}
      {history ? (
        <Card testID="file-history">
          <H2>History of {history.name}</H2>
          {history.error ? <Notice tone="bad" text={`Could not read the history: ${history.error}`} /> : null}
          {!history.data && !history.error ? <Loading what="history" /> : null}
          {history.data && !history.data.enabled ? <P muted>This box does not keep earlier copies of files yet.</P> : null}
          {history.data?.enabled && history.data.versions.length === 0 ? <P muted>No earlier copies of this file yet.</P> : null}
          {history.data?.enabled ? history.data.versions.map((v) => (
            <View key={v.version} style={s.row}>
              <Text style={{ color: t.text, fontSize: font.sm }}>{new Date(v.taken_at).toLocaleString()}</Text>
              <Text style={{ color: t.muted, fontSize: font.sm }}>{formatBytes(v.size)}</Text>
            </View>
          )) : null}
          {history.data?.enabled && history.data.versions.length > 0 ? <P muted small>To bring one back, use History on the dashboard.</P> : null}
          <Button testID="history-close" variant="secondary" label="Done" onPress={() => setHistory(undefined)} />
        </Card>
      ) : null}
    </Screen>
  );
}

/** A new folder in the folder being shown. */
function NewFolder({ root, path, onChanged }: { root: string; path: string; onChanged: () => Promise<void> | void }) {
  const t = useTheme();
  const { api } = useSignedIn();
  const [name, setName] = useState('');
  const [msg, setMsg] = useState<{ text: string; ok: boolean }>();
  if (!api.filesOp) return null;
  return (
    <Card testID="new-folder">
      <TextInput testID="new-folder-name" accessibilityLabel="New folder name" value={name} onChangeText={setName} placeholder="New folder name" placeholderTextColor={t.subtle} autoCapitalize="none" autoCorrect={false}
        style={{ borderWidth: 1, borderColor: t.borderStrong, borderRadius: 8, padding: 10, color: t.text }} />
      <Button testID="new-folder-make" variant="secondary" label="Make a folder" disabled={!name.trim() || name.includes('/')} onPress={() => {
        void (async () => {
          try { await api.filesOp!({ op: 'mkdir', root, path: join(path, name.trim()) }); setMsg({ text: `${name.trim()} was made.`, ok: true }); setName(''); await onChanged(); } catch (e) { setMsg({ text: `Could not make the folder: ${e instanceof Error ? e.message : String(e)}`, ok: false }); }
        })();
      }} />
      {msg ? <Notice tone={msg.ok ? 'info' : 'bad'} text={msg.text} /> : null}
    </Card>
  );
}
