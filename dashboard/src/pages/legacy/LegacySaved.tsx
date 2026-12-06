// SPDX-License-Identifier: Apache-2.0
import { Card, EmptyState } from '@onemind/ui';
import { BuiltinAppScreen } from '../../apps/BuiltinAppScreen';
import presentation from '../../apps/legacy/presentation';
import { useBuiltinApps } from '../../apps/registry';
import { Load } from '../parts';

/** The conversations a person saved by hand, from the Legacy app's records. */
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
