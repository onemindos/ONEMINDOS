// SPDX-License-Identifier: Apache-2.0
// TAK (G6d, D-032): status of the box's TAK Server and CloudTAK, as the catalog reports it. The box has no
// route for connected devices or positions yet, so none are drawn (no TAK layer is faked on the map). When an
// engine is installed the screen says so and sends the person to the dashboard for the data package.
import { useNavigation, type NavigationProp } from '@react-navigation/native';
import { View } from 'react-native';
import type { CatalogApp } from '../../api/types';
import type { RootParams } from '../../nav';
import { useLoad } from '../../lib/useLoad';
import { useSignedIn } from '../../session';
import { Badge, Button, Card, H2, Loading, Notice, P } from '../../ui/bits';

const ENGINES = [{ id: 'tak-server', name: 'TAK Server' }, { id: 'cloudtak', name: 'CloudTAK' }] as const;

function Engine({ id, name, app }: { id: string; name: string; app: CatalogApp | undefined }) {
  const nav = useNavigation<NavigationProp<RootParams>>();
  const status = app?.status || 'unknown';
  // The catalog's installed flag is false during configuration and when a service is stopped.
  const installed = app?.installed || status === 'stopped' || status === 'running' || status === 'configuring';
  const notInstalled = status === 'not_installed';
  const serviceState = status !== 'installed' && !notInstalled ? status.replaceAll('_', ' ') : undefined;
  return (
    <Card testID={`tak-${id}`}>
      <H2>{name}</H2>
      {!app ? <P muted>Not in this box's catalog.</P> : (
        <>
          <View style={{ flexDirection: 'row', gap: 8, flexWrap: 'wrap' }}>
            {(installed || notInstalled) && <Badge label={installed ? 'installed' : 'not installed'} tone={installed ? 'ok' : 'neutral'} />}
            {serviceState && <Badge label={`Service ${serviceState}`} tone={status === 'running' ? 'ok' : 'neutral'} />}
          </View>
          {app.tier === 'blocked' && notInstalled ? <P muted small>The Market is withholding installation for this release.</P> : null}
          {notInstalled ? <Button testID={`tak-page-${id}`} variant="secondary" label={`View ${name} in Market`} onPress={() => nav.navigate('AppDetail', { id })} /> : null}
        </>
      )}
    </Card>
  );
}

export function TakApp() {
  const { api } = useSignedIn();
  const apps = useLoad(() => api.apps(), [api]);
  if (apps.loading) return <Loading what="TAK services" />;
  if (apps.error) return <Notice tone="bad" text={`Could not read the box's apps: ${apps.error.message}`} />;
  const rows = apps.data ?? [];
  return (
    <View style={{ gap: 12 }} testID="tak">
      {ENGINES.map((e) => <Engine key={e.id} id={e.id} name={e.name} app={rows.find((a) => a.id === e.id)} />)}
      <Notice text="The box does not report connected TAK devices or positions to the phone yet, so none are shown. Open TAK on the dashboard for the data package." />
    </View>
  );
}
