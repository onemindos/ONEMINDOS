// SPDX-License-Identifier: Apache-2.0
import { useState } from 'react';
import { OneMind, OneMindError, type components } from '@onemind/sdk';
import { Button, Card, PageHeader } from '@onemind/ui';
import { ApiError } from '../api/types';
import { usePoll } from '../lib/hooks';
import { useSignedIn } from '../session';
import { useGateway } from '../lib/gateway';
import { BridgeDetail } from './OwnerPanels';

type Bridge = components['schemas']['BridgeStatus'];
type Latest = components['schemas']['LatestValue'];
const denied = (error: ApiError | undefined) => error?.status === 401 || error?.status === 403;

function read<T>(sdk: OneMind, path: string) {
  return sdk.call<T>({ method: 'GET', path, redirect: 'error' }).catch((error: unknown) => {
    if (error instanceof OneMindError) throw new ApiError(error.status, error.status === 401 ? 'unauthenticated' : error.status === 403 ? 'permission_denied' : 'unknown', error.message);
    throw error;
  });
}
const object = (value: unknown) => value && typeof value === 'object' && !Array.isArray(value) ? value as Record<string, unknown> : {};
const displayTime = (value: string) => Number.isFinite(Date.parse(value)) ? new Date(value).toLocaleString() : 'Unknown';
const validTime = (value: unknown): value is string => typeof value === 'string' && Number.isFinite(Date.parse(value));

function attributedItem(row: Latest) {
  const payload = object(row.datapoint);
  const attribution = object(payload.licence).attribution;
  const value = object(payload.value);
  const headline = typeof value.headline === 'string' ? value.headline : value.title;
  const observedAt = validTime(payload.time) ? payload.time : undefined;
  return typeof attribution === 'string' && attribution.trim() && typeof headline === 'string' && headline.trim()
    ? { headline, attribution, observedAt, asOf: observedAt ?? row.received_at, quality: payload.quality } : undefined;
}

function SourceItems({ sdk, bridge }: { sdk: OneMind; bridge: Bridge }) {
  const feed = usePoll(() => read<Latest[]>(sdk, `/v1/bridges/${encodeURIComponent(bridge.id)}/latest`), 30_000);
  if (denied(feed.error)) return <p>Owner only</p>;
  if (!feed.data) return <p role="status">{feed.error ? 'Could not load source items.' : 'Checking for items…'}</p>;
  const entries = feed.data.flatMap((item) => {
    const content = attributedItem(item);
    return content ? [{ ...content, key: `${item.kind}/${item.name}/${item.id}/${item.field}` }] : [];
  });
  return <>
    {feed.error && <p role="status">Could not refresh this source. Showing saved items.</p>}
    {entries.length ? <ul className={feed.error ? 'dash-world-stale' : undefined}>
      {entries.map((entry) => <li key={entry.key}>
        <strong>{entry.headline}</strong> · {entry.attribution} · <span>As of{' '}
          {validTime(entry.asOf) ? <time dateTime={entry.asOf}>{displayTime(entry.asOf)}</time> : 'unknown'}
          {!entry.observedAt && ' (hub receipt)'}
        </span>
        {entry.quality === 'stale' && <> · Source marked stale</>}
        {entry.quality === 'simulated' && <> · Source marked simulated</>}
      </li>)}
    </ul> : <p>No attributed items are available from this source.</p>}
  </>;
}

export function WorldSources({ readOnly = false }: { readOnly?: boolean } = {}) {
  const { token, api } = useSignedIn();
  const sdk = useGateway(token);
  const sources = usePoll(() => read<Bridge[]>(sdk, '/v1/bridges'), 30_000);
  const [selected, setSelected] = useState<string>();
  const source = sources.data?.find((bridge) => bridge.id === selected);
  return <>
    {!readOnly && <PageHeader title="World" />}
    <Card title="Sources">
      {denied(sources.error) ? <p>This account cannot view World sources.</p>
        : !sources.data ? <p role="status">{sources.error ? 'Could not load World sources.' : 'Checking sources…'}</p>
        : !sources.data.length ? <p>No bridges are registered on this hub.</p>
        : <>
          {sources.error && <p role="status">Could not refresh the sources. Showing the last list.</p>}
          <ul>{sources.data.map((bridge) => <li key={bridge.id}>
            <Button variant="ghost" aria-pressed={bridge.id === selected} onClick={() => setSelected(bridge.id)}>
              {bridge.provider} ({bridge.id})
            </Button>{' '}
            {bridge.state} · Last event {bridge.last_event_at ? displayTime(bridge.last_event_at) : 'unknown'}
          </li>)}</ul>
        </>}
    </Card>
    {source && !denied(sources.error) && <Card title={source.provider}>
      {!readOnly && <BridgeDetail key={`${source.id}-detail`} api={api} id={source.id} name={source.provider} />}
      <SourceItems key={source.id} sdk={sdk} bridge={source} />
    </Card>}
  </>;
}
