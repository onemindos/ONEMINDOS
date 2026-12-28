// SPDX-License-Identifier: Apache-2.0
import { Link } from 'react-router';
import type { components } from '@onemind/sdk';
import { Card, PageHeader } from '@onemind/ui';
import { useGateway, viaSdk } from '../../lib/gateway';
import { usePoll } from '../../lib/hooks';
import { Load } from '../../pages/parts';
import { useSignedIn } from '../../session';

type Catalogue = components['schemas']['CatalogueView'];
type Kind = 'media' | 'news' | 'library';
const TITLES: Record<Kind, string> = { media: 'Media', news: 'News', library: 'Library' };

export function NativeLibrary({ kind, showTitle = true }: { kind: Kind; showTitle?: boolean }) {
  const sdk = useGateway(useSignedIn().token);
  const view = usePoll(() => viaSdk(() => sdk.call<Catalogue>({
    method: 'GET', path: `/v1/native-library/${kind}`,
  })), 0);
  return <>
    {showTitle && <PageHeader title={TITLES[kind]} />}
    <Load res={view} what={TITLES[kind]}>{(result) => <Card title={TITLES[kind] === 'News' ? 'Articles' : 'Recently added'}>
      {result.state === 'blocked' ? <p>{result.engine} is blocked by the Market scan.</p>
        : result.state === 'not_installed' ? <p>Install and start {result.engine} from <Link to="/market">Market</Link>.</p>
          : result.state === 'not_set_up' ? <p>The connection to {result.engine} is not set up yet.</p>
            : result.state === 'unavailable' ? <p>{result.engine} could not be reached.</p>
              : !result.items?.length ? <p>No items in {result.engine} yet.</p>
                : <ul>{result.items?.map((item) => <li key={item.id}>
                  <strong>{item.title}</strong>
                  {item.detail && <p>{item.detail}</p>}
                </li>)}</ul>}
    </Card>}</Load>
  </>;
}
