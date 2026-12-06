// SPDX-License-Identifier: Apache-2.0
import type { components } from '@onemind/sdk';
import { Card, PageHeader } from '@onemind/ui';
import { Link } from 'react-router';
import { viaSdk } from '../../lib/gateway';
import { usePoll } from '../../lib/hooks';
import { Load } from '../../pages/parts';
import { useBuiltinClient } from '../registry';
import { TakLink } from './TakLink';

type CatalogApp = components['schemas']['CatalogApp'];
const ENGINES = [{ id: 'tak-server', name: 'TAK Server' }, { id: 'cloudtak', name: 'CloudTAK' }] as const;

export function Tak() {
  const client = useBuiltinClient();
  const apps = usePoll(() => viaSdk(() => client.call<CatalogApp[]>({ method: 'GET', path: '/v1/apps' })), 20_000);
  return <div className="dash-stack">
    <PageHeader title="TAK" />
    <Load res={apps} what="TAK services">{(rows) => ENGINES.map(({ id, name }) => {
      const app = rows.find((row) => row.id === id);
      return <Card title={name} key={id}>
        {!app ? <p>This service is absent from this box’s catalog. <Link to="/market">Open Market</Link></p>
          : <>
            <p>{app.status?.replaceAll('_', ' ') ?? 'Status unavailable'}</p>
            {app.tier === 'blocked' && !app.installed && <p>Market is withholding installation for this release.</p>}
            {app.installed
              ? <p>The gateway has no authenticated connected-device readings from this service.</p>
              : <Link to={`/market/${id}`}>View {name} in Market</Link>}
          </>}
      </Card>;
    })}</Load>
    <TakLink />
  </div>;
}
