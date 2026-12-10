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

function eventStream(type = 'node.status', id = '1') {
  let sink!: ReadableStreamDefaultController<Uint8Array>;
  const body = new ReadableStream<Uint8Array>({
    start(controller) {
      sink = controller;
      const event = { type, id, subject: { node_id: 'fixture-node' } };
      controller.enqueue(new TextEncoder().encode(`event: ${type}\ndata: ${JSON.stringify(event)}\n\n`));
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

it('reports a dropped event stream during healthy hub reads and goes live after reconnect', async () => {
  const { body, sink } = eventStream();
  const recovered = eventStream('node.updated', '2');
  let requests = 0;
  let resume!: () => void;
  const resumeConnection = new Promise<void>(resolve => { resume = resolve; });
  vi.stubGlobal('fetch', vi.fn(async (url: string) => {
    const path = new URL(url).pathname;
    if (path === '/v1/events') {
      if (requests++ === 0) return new Response(body);
      await resumeConnection;
      return new Response(recovered.body);
    }
    if (path === '/v1/instance/mode') return Response.json({ mode: 'calm', expires_at: null });
    return Response.json({}, { status: 404 });
  }));

  const { unmount } = render(<HubModeProvider><FabricScreen /></HubModeProvider>);
  const panel = within(screen.getByRole('region', { name: 'NATS Fabric' }));
  expect(await panel.findByText('node.status')).toBeVisible();
  expect(panel.getByRole('status')).toHaveTextContent('Event stream is live');
  act(() => sink.error(new Error('connection dropped')));
  expect(await panel.findByText(/Event stream disconnected/)).toBeVisible();
  expect(panel.queryByText(/Event stream is live/)).toBeNull();
  expect(panel.getByText('node.status')).toBeVisible();
  expect(panel.getByText('Calm')).toBeVisible();

  resume();
  expect(await panel.findByText('node.updated')).toBeVisible();
  expect(panel.getByRole('status')).toHaveTextContent('Event stream is live');
  expect(panel.queryByText(/Event stream disconnected/)).toBeNull();
  unmount();
  recovered.sink.close();
});
