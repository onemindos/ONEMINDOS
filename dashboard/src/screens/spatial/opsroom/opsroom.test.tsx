// SPDX-License-Identifier: Apache-2.0
// The spatial operations room (issue #817) inside the real app shell: three read-only windows from the
// shared hub poll, an event window fed by the SDK subscription to GET /v1/events, and a layout that is
// moved, resized, saved on this device and restored. The browser suite (tests/e2e/spatial/opsroom.spec.ts)
// runs the same room on the real e2e hub under IWER.
import { act, fireEvent, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { MockApi } from '../../../api/mock';
import { renderApp } from '../../../test/helpers';
import { DEFAULT_LAYOUT, STORAGE_KEY } from './layout';

const T = { timeout: 4000 };
type Listener = (type: string) => void;

/** A stand-in for the SDK subscription to GET /v1/events (test-only): tests push event types into it. */
function fakeStream() {
  const listeners = new Set<Listener>();
  const watchEvents = vi.fn((onEvent: Listener, signal: AbortSignal) => {
    listeners.add(onEvent);
    return new Promise<void>(resolve => signal.addEventListener('abort', () => { listeners.delete(onEvent); resolve(); }, { once: true }));
  });
  (MockApi.prototype as unknown as Record<string, unknown>).watchEvents = watchEvents;
  return { watchEvents, emit: (type: string) => act(() => { for (const l of listeners) l(type); }) };
}

// jsdom has no PointerEvent: a MouseEvent with a pointer id carries the coordinates the drag reads.
class TestPointerEvent extends MouseEvent {
  pointerId: number;
  constructor(type: string, init: MouseEventInit & { pointerId?: number } = {}) { super(type, init); this.pointerId = init.pointerId ?? 0; }
}
beforeEach(() => vi.stubGlobal('PointerEvent', TestPointerEvent));

afterEach(() => {
  vi.unstubAllGlobals();
  delete (MockApi.prototype as unknown as Record<string, unknown>).watchEvents;
  window.localStorage.clear();
});

const win = (name: string) => screen.findByRole('region', { name }, T);
const place = (el: HTMLElement) => ({ angle: Number(el.dataset.angle), lift: Number(el.dataset.lift), width: Number(el.dataset.width), height: Number(el.dataset.height) });

it('opens three windows on an arc with the hub status, its assets and the live events', async () => {
  const stream = fakeStream();
  renderApp({ token: 'owner-demo', route: '/spatial' });
  const status = await win('System status');
  const assets = await win('Assets');
  const events = await win('Live events');
  expect(place(status).angle).toBeLessThan(0);
  expect(place(assets).angle).toBe(0);
  expect(place(events).angle).toBeGreaterThan(0);

  expect(await within(status).findByText('Home OneMind', {}, T)).toBeInTheDocument();
  expect(await within(assets).findByText('pi-garage', {}, T)).toBeInTheDocument();
  expect(await within(assets).findByText('Uptime Kuma', {}, T)).toBeInTheDocument();

  await waitFor(() => expect(stream.watchEvents).toHaveBeenCalled(), T);
  await within(events).findByText(/Live: new events appear here/, {}, T);
  stream.emit('action.requested');
  stream.emit('node.status');
  const rows = within(events).getAllByRole('listitem');
  expect(rows.map(r => r.dataset.type)).toEqual(['node.status', 'action.requested']); // newest first
  // Read-only: a headset never approves, so the room has no action controls.
  for (const name of [/approve/i, /deny/i, /install/i]) expect(screen.queryByRole('button', { name })).toBeNull();
});

it('says so when the hub has no event stream', async () => {
  renderApp({ token: 'owner-demo', route: '/spatial' });
  const events = await win('Live events');
  expect(await within(events).findByText(/This hub has no live event stream/, {}, T)).toBeInTheDocument();
});

it('moves and resizes a window, saves the layout on this device and restores it on the next visit', async () => {
  fakeStream();
  const first = renderApp({ token: 'owner-demo', route: '/spatial' });
  const events = await win('Live events');
  fireEvent.click(screen.getByRole('button', { name: 'Turn Live events right' }));
  fireEvent.click(screen.getByRole('button', { name: 'Turn Live events right' }));
  fireEvent.click(screen.getByRole('button', { name: 'Raise Live events' }));
  fireEvent.click(screen.getByRole('button', { name: 'Widen Live events' }));
  const moved = { ...DEFAULT_LAYOUT.events, angle: DEFAULT_LAYOUT.events.angle + 10, lift: -20, width: DEFAULT_LAYOUT.events.width + 40 };
  expect(place(events)).toEqual(moved);
  expect(window.localStorage.getItem(STORAGE_KEY)).toBeNull(); // nothing is kept until Save layout
  fireEvent.click(screen.getByRole('button', { name: 'Save layout' }));
  expect(await screen.findByText('Layout saved on this device.')).toBeInTheDocument();
  first.unmount();

  renderApp({ token: 'owner-demo', route: '/spatial' });
  expect(place(await win('Live events'))).toEqual(moved);
  expect(screen.getByText('Saved layout restored.')).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Reset layout' }));
  expect(place(await win('Live events'))).toEqual(DEFAULT_LAYOUT.events);
});

it('drags a window by its title bar and resizes it by its corner', async () => {
  fakeStream();
  renderApp({ token: 'owner-demo', route: '/spatial' });
  const assets = await win('Assets');
  const bar = within(assets).getByTestId('opsroom-drag');
  fireEvent.pointerDown(bar, { pointerId: 1, clientX: 100, clientY: 100 });
  fireEvent.pointerMove(bar, { pointerId: 1, clientX: 160, clientY: 140 });
  fireEvent.pointerUp(bar, { pointerId: 1, clientX: 160, clientY: 140 });
  expect(place(assets).angle).toBeGreaterThan(0);
  expect(place(assets).lift).toBe(40);
  const corner = within(assets).getByTestId('opsroom-resize');
  fireEvent.pointerDown(corner, { pointerId: 2, clientX: 0, clientY: 0 });
  fireEvent.pointerMove(corner, { pointerId: 2, clientX: 50, clientY: 30 });
  fireEvent.pointerUp(corner, { pointerId: 2, clientX: 50, clientY: 30 });
  expect(place(assets)).toMatchObject({ width: DEFAULT_LAYOUT.assets.width + 50, height: DEFAULT_LAYOUT.assets.height + 30 });
});
