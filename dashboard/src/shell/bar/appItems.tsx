// SPDX-License-Identifier: Apache-2.0
// The place in the bar for an app's own item, left of box health. An app is listed here with its panel; the person switches
// it on or off in that app's menu, or hides it from the panel itself. Notes is the first one.
import { useMemo, useState, type ReactNode } from 'react';
import { AppIcon, getAppIdentity } from '@onemind/ui';
import { listRecords, useBuiltinClient } from '../../apps/registry';
import { personStorage } from '../../data/prefs';
import { usePoll } from '../../lib/hooks';
import { useSignedIn } from '../../session';
import { useWindowNames } from '../windowIdentity';
import { BarItem } from './barItem';
import { Group, Row } from './parts';

interface BarApp {
  id: string;
  /** Shown until the person says otherwise. Every later app starts switched off. */
  on: boolean;
  Panel: (props: { hide: () => void }) => ReactNode;
}
export const BAR_APPS: readonly BarApp[] = [{ id: 'notes', on: true, Panel: NotesPanel }];

export interface BarApps { isOn: (id: string) => boolean; set: (id: string, on: boolean) => void }
const KEY = 'bar.apps';

/** Which apps have their item in the bar, for this person in this browser. */
export function useBarApps(): BarApps {
  const { person } = useSignedIn();
  const storage = useMemo(() => personStorage(person), [person]);
  const [chosen, setChosen] = useState<Record<string, unknown>>(() => {
    try { const kept: unknown = JSON.parse(storage?.getItem(KEY) ?? '{}'); return kept && typeof kept === 'object' ? { ...kept } : {}; } catch { return {}; }
  });
  return {
    isOn: id => typeof chosen[id] === 'boolean' ? chosen[id] : BAR_APPS.find(app => app.id === id)?.on ?? false,
    set: (id, on) => {
      const next = { ...chosen, [id]: on };
      setChosen(next);
      try { storage?.setItem(KEY, JSON.stringify(next)); } catch { /* a private window: for this visit */ }
    },
  };
}

export function AppItems({ barApps }: { barApps: BarApps }) {
  // Only an app the hub lists for this person: no empty items.
  const { builtins } = useWindowNames();
  return BAR_APPS.filter(app => barApps.isOn(app.id) && builtins.some(found => found.id === app.id)).flatMap(({ id, Panel }) => {
    const app = getAppIdentity(id);
    return app ? [<BarItem key={id} id={`app-${id}`} title={app.name} label={app.name} phone="hide"
      content={<AppIcon app={app} source="onemind" size={18} />}>
      {({ run }) => <Panel hide={() => run(() => barApps.set(id, false), true)} />}
    </BarItem>] : [];
  });
}

const LAST = 4;
function NotesPanel({ hide }: { hide: () => void }) {
  const client = useBuiltinClient();
  const notes = usePoll(async () => (await listRecords(client, 'notes', '', undefined, { order: 'changed' })).records.slice(0, LAST), 0);
  return <>
    <Group label="Do"><Row icon="plus" href="/apps/notes?new=1">New note</Row></Group>
    <Group title="Last changed">
      {notes.data?.map(note => <Row key={note.id} href={`/apps/notes/records/${encodeURIComponent(note.id)}`}>{note.title || 'Untitled note'}</Row>)}
      {!notes.data?.length && <p className="bar-text">{notes.error ? 'Your notes could not be read.' : notes.data ? 'No notes yet.' : 'Reading your notes…'}</p>}
    </Group>
    <Group label="Notes">
      <Row href="/apps/notes">Open Notes</Row>
      <Row onClick={hide}>Hide from the bar</Row>
    </Group>
  </>;
}
