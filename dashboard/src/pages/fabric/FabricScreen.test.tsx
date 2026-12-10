// SPDX-License-Identifier: Apache-2.0
import { act, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, it, vi } from 'vitest';
import { HubModeProvider, useHubMode, type Mode } from '../../shell/modes/hubMode';
import { FabricScreen } from './FabricScreen';

vi.mock('../../shell/spacesDesktop', () => ({ useSpacesDesktop: () => ({ enabled: true }) }));
vi.mock('../../data/hub', () => ({ useHub: () => ({ freshness: 'live', now: Date.now() }) }));
vi.mock('../../session', () => {
  const api = { fabricSummary: async () => ({ hub_node_id: 'hub', counts: {}, joining: [], nodes: [] }) };
  return { useSignedIn: () => ({ api, mock: false, token: 'fixture' }), useSession: () => ({ signOut: vi.fn() }) };
});

function ChangeMode() {
  const mode = useHubMode();
  return <button type="button" onClick={() => void mode?.setMode('night')}>Change mode</button>;
}

afterEach(() => vi.unstubAllGlobals());

function eventStream() {
  let sink!: ReadableStreamDefaultController<Uint8Array>;
  const body = new ReadableStream<Uint8Array>({
    start(controller) {
      sink = controller;
      controller.enqueue(new TextEncoder().encode('event: node.status\ndata: {"type":"node.status","id":"1","subject":{"node_id":"fixture-node"}}\n\n'));
    },
  });
  return { body, sink };
}

it('updates the displayed hub mode and labels the scope of received events', async () => {
  let mode: Mode = 'calm';
  const { body, sink } = eventStream();
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    const path = new URL(url).pathname;
    if (path === '/v1/events') return new Response(body);
    if (path !== '/v1/instance/mode') return Response.json({}, { status: 404 });
    if (init?.method === 'PUT') mode = JSON.parse(String(init.body)).mode;
    return Response.json({ mode, observed_at: new Date().toISOString(), previous_mode: null, expires_at: null });
  }));

  const { unmount } = render(<HubModeProvider><FabricScreen /><ChangeMode /></HubModeProvider>);
  const panel = within(screen.getByRole('region', { name: 'NATS Fabric' }));
  expect(await panel.findByText('Calm')).toBeVisible();
  expect(await panel.findByText('node.status')).toBeVisible();
  expect(panel.getByRole('status')).toHaveTextContent('the hub allows your account');
  expect(panel.getByText(/subscriber counts and latency are unavailable/)).toBeVisible();
  await userEvent.click(screen.getByRole('button', { name: 'Change mode' }));
  expect(await panel.findByText('Night')).toBeVisible();
  unmount();
  sink.close();
});

it('shows a dropped event stream separately from healthy hub reads', async () => {
  const { body, sink } = eventStream();
  let requests = 0;
  vi.stubGlobal('fetch', vi.fn(async (url: string) => {
    const path = new URL(url).pathname;
    if (path === '/v1/events') return requests++ === 0 ? new Response(body) : Response.json({}, { status: 503 });
    if (path === '/v1/instance/mode') return Response.json({ mode: 'calm', expires_at: null });
    return Response.json({}, { status: 404 });
  }));

  render(<HubModeProvider><FabricScreen /></HubModeProvider>);
  const panel = within(screen.getByRole('region', { name: 'NATS Fabric' }));
  expect(await panel.findByText('node.status')).toBeVisible();
  act(() => sink.error(new Error('connection dropped')));
  expect(await panel.findByText(/Reconnecting to the hub’s event stream/)).toBeVisible();
  expect(panel.getByText('node.status')).toBeVisible();
  expect(panel.getByText('Calm')).toBeVisible();
});
