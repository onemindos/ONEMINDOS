// SPDX-License-Identifier: Apache-2.0
import { useFocusEffect, useNavigation, type NavigationProp } from '@react-navigation/native';
import type { components } from '@onemind/sdk';
import { useCallback, useState } from 'react';
import { sdkOf, type OneMindApi } from '../../api/client';
import { useLoad } from '../../lib/useLoad';
import type { RootParams } from '../../nav';
import { useSignedIn } from '../../session';
import { EmptyState } from '../../ui/atlas';
import { Button, Card, H2, Loading, P } from '../../ui/bits';

type Catalogue = components['schemas']['CatalogueView'];
type Kind = 'media' | 'news' | 'library';
const ENGINE_NAMES = { media: 'Jellyfin', news: 'FreshRSS', library: 'Calibre-Web' } satisfies Record<Kind, string>;

function DependencyState({ api, engine, state, fallbackName }: {
  api: OneMindApi;
  engine: string;
  state: Exclude<Catalogue['state'], 'ready'>;
  fallbackName: string;
}) {
  const nav = useNavigation<NavigationProp<RootParams>>();
  const catalog = useLoad(async () => (await api.apps()).find((app) => app.id === engine), [api, engine]);
  if (catalog.loading) return <Loading what={`${fallbackName} availability`} />;

  const app = catalog.data?.id === engine ? catalog.data : undefined;
  const name = app?.name?.trim() || fallbackName;
  let title: string;
  switch (state) {
    case 'blocked': title = `${name} is blocked in Market`; break;
    case 'not_set_up': title = `${name} needs setup`; break;
    case 'unavailable': title = `${name} could not be reached`; break;
    case 'not_installed':
      if (app?.status === 'stopped') title = `${name} is stopped`;
      else if (app) title = `${name} is not installed`;
      else title = catalog.error ? `Could not check ${name} in Market` : `${name} is not offered in Market on this box`;
      break;
  }

  return (
    <EmptyState title={title} hint={app ? undefined : `This screen needs ${name} to show your content.`}>
      {app && <Button variant="secondary" label={`View ${name} in Market`} onPress={() => nav.navigate('AppDetail', { id: app.id })} />}
    </EmptyState>
  );
}

export function NativeLibrary({ kind }: { kind: Kind }) {
  const { api } = useSignedIn();
  const sdk = sdkOf(api);
  const [view, setView] = useState<Catalogue | null>();
  useFocusEffect(useCallback(() => {
    let active = true;
    setView(undefined);
    const read = sdk?.call<Catalogue>({ method: 'GET', path: `/v1/native-library/${kind}` });
    void Promise.resolve(read).then((result) => { if (active) setView(result ?? null); },
      () => { if (active) setView(null); });
    return () => { active = false; };
  }, [kind, sdk]));
  if (view === undefined) return <Loading what={kind} />;
  if (!view) return <P>Could not read {kind} from this box.</P>;
  if (view.state !== 'ready') {
    return <DependencyState api={api} engine={view.engine} state={view.state} fallbackName={ENGINE_NAMES[kind]} />;
  }
  return view.items?.length
    ? <>{view.items.map((item) => <Card key={item.id}><H2>{item.title}</H2>{item.detail && <P>{item.detail}</P>}</Card>)}</>
    : <EmptyState title={`No items in ${ENGINE_NAMES[kind]} yet`} hint="Add content there and it shows up here." />;
}
