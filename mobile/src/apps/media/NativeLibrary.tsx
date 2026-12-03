// SPDX-License-Identifier: Apache-2.0
import { useFocusEffect } from '@react-navigation/native';
import type { components } from '@onemind/sdk';
import { useCallback, useState } from 'react';
import { sdkOf } from '../../api/client';
import { useSignedIn } from '../../session';
import { EmptyState } from '../../ui/atlas';
import { Card, H2, Loading, P } from '../../ui/bits';

type Catalogue = components['schemas']['CatalogueView'];
type Kind = 'media' | 'news' | 'library';

export function NativeLibrary({ kind }: { kind: Kind }) {
  const sdk = sdkOf(useSignedIn().api);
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
  switch (view.state) {
    case 'blocked': return <P>{view.engine} is blocked by the Market scan.</P>;
    case 'not_installed': return <P>Install and start {view.engine} from Market.</P>;
    case 'not_set_up': return <P>The connection to {view.engine} is not set up yet.</P>;
    case 'unavailable': return <P>{view.engine} could not be reached.</P>;
    case 'ready': return view.items?.length
      ? <>{view.items?.map((item) => <Card key={item.id}><H2>{item.title}</H2>{item.detail && <P>{item.detail}</P>}</Card>)}</>
      : <EmptyState title={`No items in ${view.engine} yet`} hint="Add media to it and it shows up here." />;
  }
}
