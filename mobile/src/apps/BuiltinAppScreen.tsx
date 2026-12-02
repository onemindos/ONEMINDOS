// SPDX-License-Identifier: Apache-2.0
import { useFocusEffect, useNavigation, useRoute, type RouteProp } from '@react-navigation/native';
import type { NativeStackNavigationProp } from '@react-navigation/native-stack';
import { useCallback, useRef, useState } from 'react';
import { Pressable, View } from 'react-native';
import type { BuiltinRecord, BuiltinRecordPage } from '../api/client';
import { useHubData } from '../data';
import type { RootParams } from '../nav';
import { MarketApps } from '../screens/AppsScreen';
import { WeatherApp } from './weather/WeatherApp';
import { CalculatorApp } from './calculator/CalculatorApp';
import { ClockApp } from './clock/ClockApp';
import { NativeLibrary } from './media/NativeLibrary';
import { useSignedIn } from '../session';
import { Messages } from './messages/Messages';
import { Recorder } from './recorder/Recorder';
import { Button, Card, H1, H2, Loading, P, Screen, s } from '../ui/bits';
import { CalendarRecordDetails } from './calendar/Details';
import { ContactDetails } from './contacts/ContactDetails';
import { WellnessDetails } from './wellness/WellnessDetails';
import { FindApp } from './find/FindApp';
import { CallsApp } from './calls/CallsApp';
import { BoardPreview } from './boards/BoardPreview';

import { NearbyApp } from './nearby/NearbyApp';
import { useSyncOptional } from '../sync/SyncProvider';
import { SyncedRecords } from '../sync/SyncedRecords';

function Records({ appId, recordId }: { appId: string; recordId?: string }) {
  const { api } = useSignedIn();
  const sync = useSyncOptional();
  const syncRef = useRef(sync);
  syncRef.current = sync;
  const nav = useNavigation<NativeStackNavigationProp<RootParams>>();
  const [data, setData] = useState<BuiltinRecord | BuiltinRecordPage | null>();
  const [pages, setPages] = useState<string[]>([]);
  const cursor = pages.at(-1);
  const [attempt, retry] = useState(0);
  useFocusEffect(useCallback(() => {
    let focused = true;
    setData(undefined);
    const read = recordId ? api.builtinRecord?.(appId, recordId) : api.builtinRecords?.(appId, cursor);
    void Promise.resolve(read).then(
      (result) => { if (focused) setData(result ?? null); },
      async () => {
        // The box is out of reach: show this phone's saved copy of the record, if there is one.
        const saved = recordId ? await syncRef.current?.record(appId, recordId).catch(() => undefined) : undefined;
        if (focused) setData(saved ? ({ id: saved.id, kind: saved.kind, title: saved.title, body: saved.body, tags: saved.tags, version: saved.version, created_at: saved.updatedAt, updated_at: saved.updatedAt, author: '' } as BuiltinRecord) : null);
      },
    );
    return () => { focused = false; };
  }, [api, appId, recordId, attempt, cursor]));

  if (data === undefined) return <Loading what={recordId ? 'record' : 'records'} />;
  if (!data) return <><P>Could not read from this box.</P><Button label="Retry" onPress={() => retry(attempt + 1)} /></>;
  if (!('records' in data)) {
    const recording = appId === 'notes' && /\[Play recording\]\(\/apps\/recorder\?file=(recording-[a-f0-9-]{36}\.(?:m4a|webm|ogg|wav|mp4))\)$/.exec(data.body ?? '');
    const attachment = recording ? recording[1] : undefined;
    return <Card>
      <H2>{data.title}</H2>
      {appId === 'contacts' ? <ContactDetails record={data} />
        : appId === 'calendar' ? <CalendarRecordDetails record={data} />
        : appId === 'wellness' ? <WellnessDetails record={data} />
        : appId === 'boards' ? <BoardPreview body={data.body} />
        : <P>{recording ? data.body?.slice(0, recording.index).trimEnd() : data.body}</P>}
      {sync?.ready && recordId && <Button label="Delete" variant="danger" onPress={() => void sync.remove(appId, recordId).then(() => nav.goBack())} />}
      {attachment && <Button label="Open recording" onPress={() => nav.push('BuiltinApp', { id: 'recorder', recordId: attachment })} />}
    </Card>;
  }
  const { records, next } = data;
  return (
    <>
      {records.length === 0 && <P muted>No records on this page.</P>}
      {records.map((record) => (
        <Pressable key={record.id} accessibilityRole="button" accessibilityLabel={record.title}
          onPress={() => nav.push('BuiltinApp', { id: appId, recordId: record.id })}>
          <Card><P>{record.title}</P>{record.tags?.length ? <P muted small>{record.tags.join(', ')}</P> : null}</Card>
        </Pressable>
      ))}
      {(pages.length > 0 || next) && <View style={s.row}>
        {pages.length > 0 && <Button label="Previous page" variant="secondary" onPress={() => setPages(pages.slice(0, -1))} />}
        {next && <Button label="Next page" variant="secondary" onPress={() => setPages([...pages, next])} />}
      </View>}
    </>
  );
}

/** The list reads the phone's local copy when there is one (works offline); a single record and the fallback read the box. */
function RecordsOrLocal({ appId, recordId }: { appId: string; recordId?: string }) {
  const sync = useSyncOptional();
  return sync?.ready && !recordId ? <SyncedRecords appId={appId} /> : <Records appId={appId} recordId={recordId} />;
}

export function BuiltinAppScreen() {
  const { params: { id, recordId } } = useRoute<RouteProp<RootParams, 'BuiltinApp'>>();
  const { builtinApps, builtinAppsFailed, loading } = useHubData();
  const app = builtinApps?.find((entry) => entry.id === id);
  return (
    <Screen testID="builtin-app">
      {app ? <H1>{app.name}</H1> : <H1>Built-in app</H1>}
      {app?.description && <P muted>{app.description}</P>}
      {app && (id === 'media' || id === 'news' || id === 'library') ? <NativeLibrary kind={id} />
        : app?.id === 'calculator' ? <CalculatorApp />
        : app?.id === 'clock' && !recordId ? <ClockApp />
        : app?.state === 'existing' && id === 'find' ? <FindApp />
        : app?.state === 'existing' && id === 'calls' ? <CallsApp />
        : app?.state === 'existing' && id === 'nearby' ? <NearbyApp />
        : app?.state === 'records' ? <RecordsOrLocal key={`${id}/${recordId ?? ''}`} appId={id} recordId={recordId} />
        : app?.state === 'existing' && id === 'weather' ? <WeatherApp />
        : app?.state === 'existing' && id === 'market' ? <MarketApps />
        : app?.state === 'existing' && id === 'messages' ? <Messages />
        : app?.state === 'existing' && id === 'recorder' ? <Recorder key={recordId ?? ''} attachment={recordId} />
        : app?.state === 'existing' ? <P>Open this app from the OneMind dashboard.</P>
        : app ? <P>This app is unavailable on this box.</P>
        : builtinAppsFailed ? <P>Could not load built-in apps. Pull down to retry.</P>
        : loading ? <Loading what="app" /> : <P>This app is unavailable to your account.</P>}
    </Screen>
  );
}
