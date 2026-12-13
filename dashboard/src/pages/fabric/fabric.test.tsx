// SPDX-License-Identifier: Apache-2.0
import { act, renderHook, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { OneMind, type OneMindEvent } from '@onemind/sdk';
import { describe, expect, it, vi } from 'vitest';
import { renderApp } from '../../test/helpers';
import { connectedNodes, shownOrigins, wireEvent } from './model';
import { useFabricWire, WIRE_LIMIT } from './useFabricWire';

const ev = (props: Partial<OneMindEvent> = {}): OneMindEvent => ({ id: '1', type: 'node.status', subject: { node_id: 'worker' }, ...props });

describe('Fabric wire', () => {
  it('uses a real event subject and only styles the identified Legacy agent red', () => {
    const actor = wireEvent(ev({ type: 'action.requested', actor_id: 'agent:legacy', subject: { action_id: 'proposal' } }));
    const recovery = wireEvent(ev({ type: 'audit.appended', actor_id: 'legacy', data: { event: 'legacy.claim.started' } }));
    expect(actor).toMatchObject({ subject: 'action_id=proposal', origin: { legacy: true, label: 'Legacy' } });
    expect(recovery).toMatchObject({ type: 'legacy.claim.started', origin: { legacy: false } });

    const asset = wireEvent(ev({ type: 'asset.value', data: {
      datapoint: { schema: 'onemind.datapoint/v1', nats_subject: 'onemind.asset.sensor.probe.humidity', source: { kind: 'device', id: 'probe' } },
    } }));
    expect(asset).toMatchObject({ subject: 'onemind.asset.sensor.probe.humidity', origin: { group: 'asset', label: 'probe' } });
    expect(wireEvent(ev({ subject: {}, data: { origin: 'arbitrary' } }))).toMatchObject({ origin: undefined, subject: undefined });
  });

  it('groups observed participants with their verified linked nodes without duplicating a node', () => {
    const nodes = connectedNodes({
      hub_node_id: 'hub', counts: {}, joining: [],
      nodes: [
        { node_id: 'worker', hostname: 'Worker', role: 'worker', leaf_link: 'up', state: 'online', mesh: null, cert_expires_at: null, joined_at: null },
        { node_id: 'leaf', hostname: 'Leaf', role: 'leaf', leaf_link: 'up', state: 'offline', mesh: null, cert_expires_at: null, joined_at: null },
      ],
    });
    expect(shownOrigins([wireEvent(ev())!, wireEvent(ev())!], nodes)).toEqual([
      { key: 'node:worker', label: 'Worker', group: 'node', legacy: false },
    ]);
  });

  it('consumes authenticated SSE, excludes the initial snapshot and keeps a bounded newest-first wire', async () => {
    const encoder = new TextEncoder();
    let sink!: ReadableStreamDefaultController<Uint8Array>;
    const body = new ReadableStream<Uint8Array>({ start(controller) { sink = controller; } });
    const fetcher = vi.fn<typeof fetch>(async () => new Response(body, { headers: { 'Content-Type': 'text/event-stream' } }));
    const sdk = new OneMind({ baseUrl: 'http://localhost', token: 'fabric-fixture', fetch: fetcher });
    const { result, unmount } = renderHook(() => useFabricWire(sdk, true));
    await waitFor(() => expect(fetcher).toHaveBeenCalledTimes(1));
    const [url, init] = fetcher.mock.calls[0]!;
    expect(url).toBe('http://localhost/v1/events?types=*');
    expect(new Headers(init?.headers).get('Authorization')).toBe('Bearer fabric-fixture');

    const send = (e: OneMindEvent) => sink.enqueue(encoder.encode(`event: ${e.type}\ndata: ${JSON.stringify(e)}\n\n`));
    act(() => send(ev()));
    await waitFor(() => expect(result.current).toMatchObject({ stream: 'received', count: 1 }));
    act(() => {
      send(ev({ type: 'asset.value', data: { snapshot: true } }));
      send(ev({ type: 'stream.snapshot' }));
      send(ev({ type: 'stream.reset' }));
      for (let i = 0; i <= WIRE_LIMIT; i++) send(ev({ type: `node.test.${i}` }));
    });
    await waitFor(() => expect(result.current.count).toBe(WIRE_LIMIT + 2));
    expect(result.current).toMatchObject({ stream: 'received', gap: true });
    expect(result.current.rows).toHaveLength(WIRE_LIMIT);
    expect(result.current.rows[0]?.type).toBe(`node.test.${WIRE_LIMIT}`);
    expect(result.current.rows.at(-1)?.type).toBe('node.test.1');

    unmount();
    expect(init?.signal?.aborted).toBe(true);
    sink.close();
  });

  it.each([[403, 'denied'], [404, 'unavailable']] as const)('reports an inaccessible stream (%s) without showing activity', async (status, state) => {
    const sdk = new OneMind({
      baseUrl: 'http://localhost',
      token: 'fabric-fixture',
      fetch: async () => Response.json({ error: status === 403 ? 'permission_denied' : 'not_found' }, { status }),
    });
    const { result } = renderHook(() => useFabricWire(sdk, true));
    await waitFor(() => expect(result.current.stream).toBe(state));
    expect(result.current.rows).toEqual([]);
    expect(result.current.count).toBe(0);
  });

  it('is reachable from the desktop settings after enabling the Spaces desktop', async () => {
    renderApp({ token: 'owner-demo', route: '/settings/desktop' });
    expect(await screen.findByRole('checkbox', { name: 'Spaces desktop' })).not.toBeChecked();
    expect(screen.queryByRole('link', { name: 'Open NATS Fabric' })).not.toBeInTheDocument();
    const user = userEvent.setup();
    await user.click(screen.getByRole('checkbox', { name: 'Spaces desktop' }));
    await user.click(screen.getByRole('link', { name: 'Open NATS Fabric' }));
    expect(await screen.findByRole('heading', { name: 'NATS Fabric' })).toBeVisible();
    expect(screen.getByText('Fabric needs a real hub.')).toBeVisible();
    expect(screen.getByText('No events received yet.')).toBeVisible();
  });
});
