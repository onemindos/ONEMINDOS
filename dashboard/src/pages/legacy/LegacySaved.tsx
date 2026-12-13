// SPDX-License-Identifier: Apache-2.0
import { Card, EmptyState } from '@onemind/ui';
import { BuiltinAppScreen } from '../../apps/BuiltinAppScreen';
import presentation from '../../apps/legacy/presentation';
import { getRecord, useBuiltinApps, useBuiltinClient } from '../../apps/registry';
import { usePoll } from '../../lib/hooks';
import { Load } from '../parts';
import { LegacyChat } from './LegacyChat';
import { readSavedChat } from './savedConversation';

/** The Legacy app's records, including conversations saved by chat. */
export function LegacySaved() {
  const apps = useBuiltinApps();
  return <Load res={apps} what="Saved conversations">{(rows) => {
    const app = rows.find((row) => row.id === 'legacy');
    if (!app || app.state !== 'records') return <Card title="Saved conversations">
      <EmptyState icon="agent" title="Saved conversations are not available on this box">
        {app?.description ?? 'This box does not keep Legacy conversations yet.'}
      </EmptyState>
    </Card>;
    return <BuiltinAppScreen app={{ ...app, name: 'Saved conversations' }} presentation={presentation} header={false} />;
  }}</Load>;
}

export function SavedLegacyChat({ id, onSaved }: { id: string; onSaved: (id: string) => void }) {
  const client = useBuiltinClient();
  const res = usePoll(() => getRecord(client, 'legacy', id), 0);
  return <Load res={res} what="saved conversation">{record => {
    const saved = readSavedChat(record);
    return saved ? <LegacyChat saved={saved} onSaved={onSaved} /> : <p role="alert">This saved record cannot be continued as a chat.</p>;
  }}</Load>;
}
