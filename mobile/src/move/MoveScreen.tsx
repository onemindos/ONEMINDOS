// SPDX-License-Identifier: Apache-2.0
// Move to OneMind (id move-in; the Migrate screen is the cluster move). Every number on this screen is the box's
// own record (/v1/move/jobs): found at the source, on the box and verified, in a verified backup. Nothing here
// deletes anything, anywhere. Passwords need a fresh biometric check and then still wait for the owner's approval.
import { useNavigation } from '@react-navigation/native';
import { useCallback, useContext, useEffect, useState } from 'react';
import { Text, View } from 'react-native';
import { OP, type OneMindApi } from '../api/client';
import type { MoveJob, MoveKind, MoveKindOption, MoveKindProgress } from '../api/types';
import { authenticate as deviceAuthenticate } from '../lock/auth';
import { uuidv4 } from '../lib/uuid';
import { PhotoBackupContext } from '../photos/context';
import { useSignedIn } from '../session';
import { Badge, Button, Card, H1, H2, Loading, Notice, P, Row, Screen, s, type Tone } from '../ui/bits';
import { font, useTheme } from '../ui/theme';
import { nativeMove, type MoveDevice } from './native';
import { chunks, contactIn, eventIn, fileKind, sealExport } from './readers';

type Api = Pick<OneMindApi, 'moveKinds' | 'moveStart' | 'moveJob' | 'moveReportFound' | 'moveImportItems' | 'moveImportFile'
  | 'vaultImport' | 'secretsPublicKey'>;

const LABEL: Record<MoveKind, string> = {
  photos: 'Photos and videos', contacts: 'Contacts', calendar: 'Calendars', notes: 'Notes', files: 'Files', passwords: 'Passwords',
};
const PATH: Record<string, string> = { phone: 'From this phone', file: 'From an export file', connector: 'From a connector (online service)' };
const EXT: Record<string, string> = { contacts: '.vcf', calendar: '.ics', passwords: '.csv' };
const YEAR = 365 * 24 * 3600 * 1000;
const PROBLEMS_SHOWN = 5;

export interface MoveViewProps {
  api: Api;
  device: MoveDevice;
  photosSourceId?: string;
  authenticate: (prompt: string) => Promise<boolean>;
  openPhotoBackup: () => void;
  now?: () => number;
}

export function MoveScreen() {
  const { api } = useSignedIn();
  const nav = useNavigation();
  const photos = useContext(PhotoBackupContext);
  return (
    <MoveView api={api} device={nativeMove} photosSourceId={photos?.ledger?.sourceId}
      authenticate={(prompt) => deviceAuthenticate(prompt, 'move-in-passwords')}
      openPhotoBackup={() => nav.navigate('PhotoBackup')} />
  );
}

export function MoveView({ api, device, photosSourceId, authenticate, openPhotoBackup, now = Date.now }: MoveViewProps) {
  const [kinds, setKinds] = useState<MoveKindOption[]>();
  const [job, setJob] = useState<MoveJob>();
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState<string>();
  const [note, setNote] = useState<{ tone: Tone; text: string }>();

  useEffect(() => {
    let live = true;
    if (!api.moveKinds || !api.moveStart) {
      setError('This box does not offer Move to OneMind yet. Update the box first.');
      return;
    }
    Promise.all([api.moveKinds(), api.moveStart()])
      .then(([k, j]) => live && (setKinds(k), setJob(j)))
      .catch((e: Error) => live && setError(`Could not open your move: ${e.message}`));
    return () => {
      live = false;
    };
  }, [api]);

  const run = useCallback(async (what: string, fn: (jobId: string) => Promise<MoveJob | string | undefined>) => {
    if (!job) return;
    setBusy(what);
    setNote(undefined);
    try {
      const out = await fn(job.id);
      if (typeof out === 'string') setNote({ tone: 'info', text: out });
      else if (out) setJob(out);
    } catch (e) {
      setNote({ tone: 'bad', text: e instanceof Error ? e.message : String(e) });
    } finally {
      setBusy(undefined);
    }
  }, [job]);

  const fromPhone = (kind: MoveKind) => run(kind, async (id) => {
    if (kind === 'photos') {
      if (!photosSourceId) return 'Turn on Photo backup first. It copies each photo with a checksum, and the counts here come from it.';
      const found = await device.photoCount();
      if (found === undefined) return 'OneMind may not read your photos. Allow it in the phone settings, then try again.';
      return api.moveReportFound?.(id, { kind, path: 'phone', found, photos_source_id: photosSourceId });
    }
    if (kind === 'contacts') {
      const raw = await device.contacts();
      if (raw === undefined) return 'OneMind may not read your contacts. Allow it in the phone settings, then try again.';
      const items = raw.map(contactIn).filter((c) => c !== undefined);
      if (items.length === 0) return 'This phone holds no contacts.';
      let last: MoveJob | undefined;
      for (const part of chunks(items, 500)) last = await api.moveImportItems?.(id, { kind, found: raw.length, contacts: part });
      return last;
    }
    if (kind === 'calendar') {
      const t = now();
      const raw = await device.events(new Date(t - 3 * YEAR), new Date(t + 2 * YEAR));
      if (raw === undefined) return 'OneMind may not read your calendars. Allow it in the phone settings, then try again.';
      const items = raw.map(eventIn).filter((e) => e !== undefined);
      if (items.length === 0) return 'No events in the last three years or the next two.';
      let last: MoveJob | undefined;
      for (const part of chunks(items, 500)) last = await api.moveImportItems?.(id, { kind, found: raw.length, events: part });
      return last;
    }
    return undefined;
  });

  const fromFile = (kind: MoveKind) => run(kind, async (id) => {
    if (kind === 'passwords' && !(await authenticate('Confirm it is you to import passwords'))) {
      return 'Not confirmed, so nothing was read.';
    }
    const file = await device.pickFile();
    if (!file) return undefined;
    try {
      if (fileKind(file.name) !== kind) return `Choose a ${EXT[kind] ?? ''} file for ${LABEL[kind].toLowerCase()}.`;
      const text = await file.text();
      if (kind === 'passwords') {
        if (!api.secretsPublicKey || !api.vaultImport) return 'This box cannot take a password import yet.';
        const sealed = await sealExport(text, await api.secretsPublicKey());
        const action = await api.vaultImport({ sealed, job_id: id, idempotencyKey: uuidv4() });
        const count = Number((action.params as { count?: number }).count ?? 0);
        setJob(await api.moveJob!(id));
        return `Waiting for you: approve "Import ${count} passwords" in Needs you. Then delete the export file from your Downloads folder.`;
      }
      return api.moveImportFile?.(id, { kind: kind as 'contacts' | 'calendar', file_name: file.name, text, time_zone: device.timeZone() });
    } finally {
      file.discard();
    }
  });

  const refresh = () => run('refresh', (id) => api.moveJob!(id));

  if (error) return <Screen testID="move-in"><H1>Move to OneMind</H1><Notice tone="warn" text={error} /></Screen>;
  if (!kinds || !job) return <Loading what="your move" />;
  return (
    <Screen testID="move-in">
      <H1>Move to OneMind</H1>
      <P muted>Bring your photos, contacts, calendars and passwords to your own box. Nothing is ever deleted where it comes from.</P>
      {job.banner ? <Notice tone="warn" text={job.banner} /> : null}
      {note ? <View accessibilityLiveRegion="polite"><Notice tone={note.tone} text={note.text} /></View> : null}
      {kinds.map((k) => (
        <KindCard key={k.kind} option={k} progress={job.kinds.find((p) => p.kind === k.kind)} busy={busy}
          onPhone={() => fromPhone(k.kind)} onFile={() => fromFile(k.kind)}
          onPhotoBackup={k.kind === 'photos' && !photosSourceId ? openPhotoBackup : undefined} />
      ))}
      <Button variant="secondary" label={busy === 'refresh' ? 'Reading…' : 'Refresh the numbers'} onPress={refresh} disabled={!!busy} testID="move-refresh" />
      <P muted small>
        Numbers come from your box and move only when it confirms. When everything of a kind is in a verified backup, OneMind tells
        you it is safe; you remove things yourself, in that company's own app. Read {new Date(job.as_of).toLocaleTimeString()}.
      </P>
    </Screen>
  );
}

function KindCard({ option, progress, busy, onPhone, onFile, onPhotoBackup }: {
  option: MoveKindOption; progress?: MoveKindProgress; busy?: string;
  onPhone: () => void; onFile: () => void; onPhotoBackup?: () => void;
}) {
  const t = useTheme();
  const label = LABEL[option.kind];
  const working = busy === option.kind;
  return (
    <Card testID={`move-kind-${option.kind}`}>
      <H2>{label}</H2>
      {progress ? (
        <View accessible accessibilityLabel={`${label}: ${progress.found} found, ${progress.verified} on the box and verified, `
          + `${progress.in_verified_backup} in a verified backup${progress.failed ? `, ${progress.failed} could not come over` : ''}.`}>
          <Row label="Found" value={String(progress.found)} />
          <Row label="On the box, verified" value={String(progress.verified)} />
          <Row label="In a verified backup" value={String(progress.in_verified_backup)} />
          {progress.failed ? <Row label="Could not come over" value={String(progress.failed)} /> : null}
        </View>
      ) : <P muted small>Nothing brought in yet.</P>}
      {(progress?.problems ?? []).slice(0, PROBLEMS_SHOWN).map((p, i) => (
        <P key={`${p.label}-${i}`} muted small>{`${p.label}: ${p.problem ?? p.note ?? ''}`}</P>
      ))}
      {progress && progress.problems.length > PROBLEMS_SHOWN ? <P muted small>{`and ${progress.problems.length - PROBLEMS_SHOWN} more`}</P> : null}
      {progress ? (
        <View style={s.row}>
          <Badge label={progress.cleanup.locked ? 'Clean-up locked' : 'Safe to clean up'} tone={progress.cleanup.locked ? 'neutral' : 'ok'} />
          <Text style={{ color: t.muted, fontSize: font.xs, flex: 1 }}>{progress.cleanup.reason}</Text>
        </View>
      ) : null}
      {option.paths.map((p) => p.state === 'ready' ? (
        <Button key={p.path} variant="secondary" disabled={!!busy} testID={`move-${option.kind}-${p.path}`}
          label={working ? 'Working…' : p.path === 'phone' ? `${PATH.phone}` : `Choose an export file (${EXT[option.kind] ?? 'file'})`}
          onPress={p.path === 'phone' ? onPhone : onFile} />
      ) : (
        <P key={p.path} muted small>{`${PATH[p.path] ?? p.path}: ${p.state === 'coming' ? 'coming' : 'not available'}. ${p.reason ?? ''}`}</P>
      ))}
      {onPhotoBackup ? <Button variant="secondary" label="Open Photo backup" onPress={onPhotoBackup} testID="move-photo-backup" /> : null}
    </Card>
  );
}

/** Whether this box serves Move to OneMind (feature detection from /openapi.json). */
export const MOVE_OP = OP.moveJobs;
