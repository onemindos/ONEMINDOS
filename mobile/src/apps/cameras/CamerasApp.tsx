// SPDX-License-Identifier: Apache-2.0
// Cameras (G6d): the box has no camera route of its own. Cameras come from Frigate, an app the owner installs.
// So this screen says what the box really has: Frigate absent, not installed, or running, and where to go next.
// It never draws a camera tile, a snapshot or a motion event the box did not give it. Live view stays behind
// Frigate's own sign-in, which the phone does not bypass.
import { useNavigation, type NavigationProp } from '@react-navigation/native';
import type { RootParams } from '../../nav';
import { View } from 'react-native';
import { useLoad } from '../../lib/useLoad';
import { useSignedIn } from '../../session';
import { EmptyState } from '../../ui/atlas';
import { Badge, Button, Card, Loading, Notice, P, Row } from '../../ui/bits';

const FRIGATE = 'frigate';

export function CamerasApp() {
  const nav = useNavigation<NavigationProp<RootParams>>();
  const { api } = useSignedIn();
  const apps = useLoad(() => api.apps(), [api]);
  if (apps.loading) return <Loading what="Frigate" />;
  if (apps.error) return <Notice tone="bad" text={`Could not check Frigate: ${apps.error.message}`} />;
  const frigate = (apps.data ?? []).find((a) => a.id === FRIGATE);
  if (!frigate) {
    return <EmptyState testID="cameras-absent" title="Frigate is not offered on this box" hint="Cameras need Frigate, the camera recorder. It is not in this box's catalog, so there is nothing to show." />;
  }
  if (!frigate.installed) {
    const blocked = frigate.tier === 'blocked';
    return (
      <EmptyState testID="cameras-not-installed" title={blocked ? 'Frigate cannot be installed on this box yet' : 'Install Frigate to see cameras'}
        hint={blocked ? 'The Market is withholding it for this release.' : frigate.status && frigate.status !== 'not_installed' ? `Frigate is ${frigate.status.replaceAll('_', ' ')}.` : 'Frigate records and detects motion on your cameras. Installing it is a request an owner approves.'}>
        <Button testID="cameras-open-frigate-page" variant="secondary" label="View Frigate in Market" onPress={() => nav.navigate('AppDetail', { id: FRIGATE })} />
      </EmptyState>
    );
  }
  return (
    <View style={{ gap: 12 }} testID="cameras-installed">
      <Card>
        <View style={{ flexDirection: 'row', gap: 8, flexWrap: 'wrap' }}>
          <Badge label="Frigate installed" tone="ok" />
          <Badge label={frigate.status.replaceAll('_', ' ')} tone={frigate.status === 'running' ? 'ok' : 'warn'} />
        </View>
        <Row label="Version" value={frigate.version || 'unknown'} />
      </Card>
      <Notice text="Live view, snapshots and motion events sit behind Frigate's own sign-in. Open Cameras on the dashboard to watch live; the phone does not show a camera it cannot sign in to." />
      <P muted small>Your cameras and their events are whatever Frigate on your box has configured. Nothing here is a sample.</P>
    </View>
  );
}
