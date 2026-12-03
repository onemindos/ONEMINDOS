// SPDX-License-Identifier: Apache-2.0
// Host of the setup pane's real map: asks the box which map packs it serves, then draws the world overview
// with MapLibre (loaded only when there is a pack). No pack, or a failed read: the drawn map stays, and the
// setup says so honestly. Nothing here is a mock; the pack list is GET /v1/map/packs.
import { lazy, Suspense, useEffect, useState } from 'react';
import type { OneMind } from '@onemind/sdk';
import type { SetupBasemapProps } from '@onemind/ui';
import { viaSdk } from '../../lib/gateway';
import { pickPack, type PackRef } from './OverviewMap';

const OverviewMap = lazy(() => import('./OverviewMap'));

type Listed = { packs: Array<PackRef & { bytes: number }> };

export function SetupBasemapHost({ sdk, ...props }: SetupBasemapProps & { sdk: OneMind }) {
  const { onStatus, fallback } = props;
  const [pack, setPack] = useState<PackRef | null>();
  useEffect(() => {
    let live = true;
    viaSdk(() => sdk.call<Listed>({ method: 'GET', path: '/v1/map/packs' })).then(
      (r) => { if (live) setPack(pickPack(r?.packs) ?? null); },
      () => { if (live) setPack(null); });
    return () => { live = false; };
  }, [sdk]);
  useEffect(() => { if (pack === null) onStatus('stand-in'); }, [pack, onStatus]);
  if (!pack) return <>{fallback}</>;
  return <Suspense fallback={fallback}><OverviewMap sdk={sdk} pack={pack} {...props} /></Suspense>;
}
