// SPDX-License-Identifier: Apache-2.0
// The list, detail, edit and search screens shared by every built-in app that keeps records on the box
// (Notes, Calendar, Contacts, Boards, Wellness, Legacy, Mail), built from the Atlas phone pieces (G6).
import { useFocusEffect, useNavigation } from '@react-navigation/native';
import type { NativeStackNavigationProp } from '@react-navigation/native-stack';
import { useCallback, useEffect, useRef, useState } from 'react';
import { View } from 'react-native';
import type { BuiltinRecord, BuiltinRecordPage } from '../../api/client';
import { ApiError } from '../../api/types';
import { useHubData } from '../../data';
import { uuidv4 } from '../../lib/uuid';
import type { RootParams } from '../../nav';
import { useSignedIn } from '../../session';
import { useSyncOptional } from '../../sync/SyncProvider';
import { EmptyState, Field, ListRow, SearchField } from '../../ui/atlas';
import { Badge, Button, Card, H2, Loading, Notice, P, s } from '../../ui/bits';
import { BoardPreview } from '../boards/BoardPreview';
import { CalendarRecordDetails } from '../calendar/Details';
import { ContactDetails } from '../contacts/ContactDetails';
import { WellnessDetails } from '../wellness/WellnessDetails';

type Nav = NativeStackNavigationProp<RootParams>;

export interface Draft { kind: string; title: string; body: string; tags: string }

/** Comma separated tags as the box takes them: trimmed, at most 20, none longer than 64 characters. */
export function parseTags(text: string): string[] {
  return [...new Set(text.split(',').map((t) => t.trim()).filter(Boolean))].slice(0, 20).map((t) => t.slice(0, 64));
}

/** A plain sentence for a failed save; a conflict says what to do, nothing is overwritten. */
export function saveProblem(e: unknown): string {
  if (e instanceof ApiError) {
    if (e.code === 'stale_precondition' || e.code === 'conflict') return 'This record changed on the box after you opened it. Open it again to see the latest version, then make your change again.';
    if (e.code === 'permission_denied') return 'Your role cannot change this record.';
    if (e.code === 'network' || e.code === 'unavailable') return 'Your box could not be reached. Nothing was saved.';
    return e.message;
  }
  return 'Could not save this record.';
}

const SEARCH_DELAY_MS = 350;

/** The empty state for an app: names the app, says what to do next, and never invents records. */
function emptyFor(name: string, searching: boolean, query: string) {
  return searching
    ? { title: `No ${name.toLowerCase()} match "${query}"`, hint: 'Try fewer or different words.' }
    : { title: `No ${name.toLowerCase()} yet`, hint: 'Use New to add the first one. It is saved on your box.' };
}

export function RecordList({ appId, name, kinds }: { appId: string; name: string; kinds: string[] }) {
  const { api } = useSignedIn();
  const nav = useNavigation<Nav>();
  const [typed, setTyped] = useState('');
  const [query, setQuery] = useState('');
  const [pages, setPages] = useState<string[]>([]);
  const [data, setData] = useState<BuiltinRecordPage | null>();
  const [attempt, retry] = useState(0);
  const cursor = pages.at(-1);

  useEffect(() => {
    const id = setTimeout(() => { setQuery(typed.trim()); setPages([]); }, SEARCH_DELAY_MS);
    return () => clearTimeout(id);
  }, [typed]);

  useFocusEffect(useCallback(() => {
    let focused = true;
    setData(undefined);
    // The search argument is only sent when there is one, so a plain list asks the box the same way as before.
    const read = query ? api.builtinRecords?.(appId, cursor, query) : api.builtinRecords?.(appId, cursor);
    void Promise.resolve(read).then(
      (result) => { if (focused) setData(result ?? null); },
      () => { if (focused) setData(null); },
    );
    return () => { focused = false; };
  }, [api, appId, cursor, query, attempt]));

  const searching = query.length > 0;
  return (
    <>
      <SearchField value={typed} onChangeText={setTyped} label={`Search ${name.toLowerCase()}`} />
      {kinds.length > 0 && <Button label="New" variant="secondary" onPress={() => nav.push('BuiltinApp', { id: appId, recordId: 'new' })} />}
      {data === undefined ? <Loading what="records" />
        : !data ? <><Notice text="Could not read from this box." tone="warn" /><Button label="Retry" onPress={() => retry(attempt + 1)} /></>
        : data.records.length === 0 ? <EmptyState testID="records-empty" {...emptyFor(name, searching, query)} />
        : data.records.map((record) => (
          <ListRow key={record.id} title={record.title} detail={record.tags?.length ? record.tags.join(', ') : undefined}
            onPress={() => nav.push('BuiltinApp', { id: appId, recordId: record.id })} />
        ))}
      {data && (pages.length > 0 || data.next) && <View style={s.row}>
        {pages.length > 0 && <Button label="Previous page" variant="secondary" onPress={() => setPages(pages.slice(0, -1))} />}
        {data.next && <Button label="Next page" variant="secondary" onPress={() => setPages([...pages, data.next!])} />}
      </View>}
    </>
  );
}

export function RecordDetail({ appId, recordId, kinds }: { appId: string; recordId: string; kinds: string[] }) {
  const { api } = useSignedIn();
  const sync = useSyncOptional();
  const syncRef = useRef(sync);
  syncRef.current = sync;
  const nav = useNavigation<Nav>();
  const [data, setData] = useState<BuiltinRecord | null>();
  const [attempt, retry] = useState(0);
  const [asking, setAsking] = useState(false);
  const [message, setMessage] = useState<string>();
  const [editing, setEditing] = useState(false);

  useFocusEffect(useCallback(() => {
    let focused = true;
    setData(undefined);
    void Promise.resolve(api.builtinRecord?.(appId, recordId)).then(
      (result) => { if (focused) setData(result ?? null); },
      async () => {
        // The box is out of reach: show this phone's saved copy of the record, if there is one.
        const saved = await syncRef.current?.record(appId, recordId).catch(() => undefined);
        if (focused) setData(saved ? ({ id: saved.id, kind: saved.kind, title: saved.title, body: saved.body, tags: saved.tags, version: saved.version, created_at: saved.updatedAt, updated_at: saved.updatedAt, author: '' } as BuiltinRecord) : null);
      },
    );
    return () => { focused = false; };
  }, [api, appId, recordId, attempt]));

  if (data === undefined) return <Loading what="record" />;
  if (!data) return <><P>Could not read from this box.</P><Button label="Retry" onPress={() => retry(attempt + 1)} /></>;
  if (editing) {
    return <RecordEditor appId={appId} kinds={kinds} record={data} onDone={(saved) => { setEditing(false); if (saved) setData(saved); }} />;
  }
  const recording = appId === 'notes' && /\[Play recording\]\(\/apps\/recorder\?file=(recording-[a-f0-9-]{36}\.(?:m4a|webm|ogg|wav|mp4))\)$/.exec(data.body ?? '');
  const attachment = recording ? recording[1] : undefined;
  const remove = async () => {
    setMessage(undefined);
    try {
      // With this phone's saved copy ready, the delete is saved here and sent to the box when it can be reached.
      if (sync?.ready) await sync.remove(appId, data.id);
      else await api.deleteBuiltinRecord?.(appId, data.id, data.version);
      nav.goBack();
    } catch (e) {
      setAsking(false);
      setMessage(saveProblem(e));
    }
  };
  return <>
    <Card>
      <H2>{data.title}</H2>
      {appId === 'contacts' ? <ContactDetails record={data} />
        : appId === 'calendar' ? <CalendarRecordDetails record={data} />
        : appId === 'wellness' ? <WellnessDetails record={data} />
        : appId === 'boards' ? <BoardPreview body={data.body} />
        : <P>{recording ? data.body?.slice(0, recording.index).trimEnd() : data.body}</P>}
      {data.tags?.length ? <View style={s.row}>{data.tags.map((t) => <Badge key={t} label={t} />)}</View> : null}
      {attachment && <Button label="Open recording" onPress={() => nav.push('BuiltinApp', { id: 'recorder', recordId: attachment })} />}
    </Card>
    {message && <Notice text={message} tone="warn" />}
    {api.updateBuiltinRecord && <Button label="Edit" variant="secondary" onPress={() => setEditing(true)} />}
    {(sync?.ready || api.deleteBuiltinRecord) && (asking
      ? <Card><P>Delete this record from your box?</P>
          <View style={s.row}><Button label="Delete" variant="danger" onPress={() => void remove()} /><Button label="Keep it" variant="secondary" onPress={() => setAsking(false)} /></View></Card>
      : <Button label="Delete" variant="danger" onPress={() => setAsking(true)} />)}
  </>;
}

/** New and edit share one form. An edit sends the version it started from, so a change made elsewhere is never overwritten. */
export function RecordEditor({ appId, kinds, record, onDone }: { appId: string; kinds: string[]; record?: BuiltinRecord; onDone?: (saved?: BuiltinRecord) => void }) {
  const { api } = useSignedIn();
  const nav = useNavigation<Nav>();
  const [draft, setDraft] = useState<Draft>({ kind: record?.kind ?? kinds[0] ?? '', title: record?.title ?? '', body: record?.body ?? '', tags: record?.tags?.join(', ') ?? '' });
  const [key] = useState(uuidv4); // one key per form: pressing Save twice makes one record
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string>();
  const set = (patch: Partial<Draft>) => setDraft((d) => ({ ...d, ...patch }));
  const canSave = !busy && draft.title.trim().length > 0 && draft.kind.length > 0;

  const save = async () => {
    setBusy(true);
    setMessage(undefined);
    const fields = { kind: draft.kind, title: draft.title.trim(), body: draft.body, tags: parseTags(draft.tags) };
    try {
      if (record) {
        const saved = await api.updateBuiltinRecord!(appId, record.id, { ...fields, version: record.version });
        onDone?.(saved);
      } else {
        const made = await api.createBuiltinRecord!(appId, fields, key);
        nav.replace('BuiltinApp', { id: appId, recordId: made.id });
      }
    } catch (e) {
      setMessage(saveProblem(e));
      setBusy(false);
    }
  };
  const writable = record ? !!api.updateBuiltinRecord : !!api.createBuiltinRecord;
  if (!writable) return <P>This box does not let this app save records from the phone.</P>;
  return (
    <Card>
      <H2>{record ? 'Edit' : 'New'}</H2>
      {!record && kinds.length > 1 && <View style={s.row}>{kinds.map((k) => (
        <Button key={k} label={k} variant={draft.kind === k ? 'primary' : 'secondary'} onPress={() => set({ kind: k })} />
      ))}</View>}
      <Field label="Title" value={draft.title} onChangeText={(title) => set({ title })} maxLength={200} />
      <Field label="Text" value={draft.body} onChangeText={(body) => set({ body })} multiline maxLength={65536} />
      <Field label="Tags" value={draft.tags} onChangeText={(tags) => set({ tags })} hint="Separate with commas." />
      {message && <Notice text={message} tone="warn" />}
      <View style={s.row}>
        <Button label="Save" disabled={!canSave} onPress={() => void save()} />
        <Button label="Cancel" variant="secondary" disabled={busy} onPress={() => (onDone ? onDone() : nav.goBack())} />
      </View>
    </Card>
  );
}

/** What the built-in app screen shows for a records app: the list, one record, or the new-record form. */
export function Records({ appId, recordId }: { appId: string; recordId?: string }) {
  const { builtinApps } = useHubData();
  const app = builtinApps?.find((a) => a.id === appId);
  const kinds = app?.kinds ?? [];
  if (recordId === 'new') return <RecordEditor appId={appId} kinds={kinds} />;
  if (recordId) return <RecordDetail appId={appId} recordId={recordId} kinds={kinds} />;
  return <RecordList appId={appId} name={app?.name ?? 'Records'} kinds={kinds} />;
}
