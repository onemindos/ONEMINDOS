// SPDX-License-Identifier: Apache-2.0
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { closedWords, TerminalPage } from './Terminal';

class TestSocket extends EventTarget {
  static OPEN = 1;
  readyState = 0;
  binaryType = 'blob';
  sent: unknown[] = [];
  close = vi.fn();
  send = vi.fn((data: unknown) => { this.sent.push(data); });
  constructor(readonly url: URL) { super(); sockets.push(this); }
}
const sockets: TestSocket[] = [];

const terms: FakeTerm[] = [];
class FakeTerm {
  cols = 100;
  rows = 30;
  written: unknown[] = [];
  data?: (d: string) => void;
  resized?: (s: { cols: number; rows: number }) => void;
  disposed = false;
  constructor() { terms.push(this); }
  loadAddon() {}
  open() {}
  focus() {}
  write(d: unknown) { this.written.push(d); }
  onData(f: (d: string) => void) { this.data = f; }
  onResize(f: (s: { cols: number; rows: number }) => void) { this.resized = f; }
  dispose() { this.disposed = true; }
}
vi.mock('@xterm/xterm', () => ({ get Terminal() { return FakeTerm; } }));
vi.mock('@xterm/addon-fit', () => ({ FitAddon: class { fit() {} } }));
vi.mock('../shell/Shell', () => ({ useShell: () => ({ role: 'owner' }) }));

const INFO = {
  available: true, reason: null, message: null, user: 'admin', idle_timeout_s: 900, max_session_s: 28800,
  open_sessions: 0, max_sessions: 4, targets: [{ id: 'box', name: 'This box', available: true }],
  machines_note: 'Joined machines have their own way in.', cli_hint: 'Sign it in once with: onemind login --hub http://127.0.0.1:8080',
};

function gateway(routes: Record<string, () => Response>) {
  const fetchMock = vi.fn<typeof fetch>(async (input, init) => {
    const key = `${init?.method ?? 'GET'} ${new URL(String(input)).pathname}`;
    const route = routes[key];
    return route ? route() : Response.json({ error: 'not_found', message: key }, { status: 404 });
  });
  vi.stubGlobal('fetch', fetchMock);
  return fetchMock;
}

beforeEach(() => { sockets.length = 0; terms.length = 0; vi.stubGlobal('WebSocket', TestSocket); });
afterEach(() => vi.unstubAllGlobals());

it('opens a shell with a one-use ticket, sends keystrokes and sizes, and shows output', async () => {
  const calls = gateway({
    'GET /v1/terminal': () => Response.json(INFO),
    'POST /v1/terminal/sessions': () => Response.json({ ticket: 'tk-once', expires_at: '2026-12-06T00:01:00Z', path: '/v1/terminal/ws', idle_timeout_s: 900 }, { status: 201 }),
  });
  const page = render(<MemoryRouter><TerminalPage token="owner-demo" /></MemoryRouter>);
  expect(await screen.findByText(/onemind login --hub/)).toBeInTheDocument();
  expect(sockets).toHaveLength(0); // nothing opens until the owner asks
  fireEvent.click(screen.getByRole('button', { name: 'Open a shell' }));
  await waitFor(() => expect(sockets).toHaveLength(1));
  const post = calls.mock.calls.find(([, init]) => init?.method === 'POST')!;
  expect(new Headers(post[1]?.headers).get('Authorization')).toBe('Bearer owner-demo');
  const ws = sockets[0]!;
  expect(ws.url.pathname).toBe('/v1/terminal/ws');
  expect(ws.url.searchParams.get('ticket')).toBe('tk-once');
  expect([ws.url.searchParams.get('cols'), ws.url.searchParams.get('rows')]).toEqual(['100', '30']);
  expect(ws.binaryType).toBe('arraybuffer');
  act(() => { ws.readyState = 1; ws.dispatchEvent(new Event('open')); });
  expect(screen.getByRole('status')).toHaveTextContent('Connected');
  const term = terms[0]!;
  act(() => { term.data!('ls\r'); term.resized!({ cols: 120, rows: 40 }); });
  expect(new TextDecoder().decode(ws.sent[0] as Uint8Array)).toBe('ls\r');
  expect(JSON.parse(ws.sent[1] as string)).toEqual({ type: 'resize', cols: 120, rows: 40 });
  act(() => { ws.dispatchEvent(new MessageEvent('message', { data: new TextEncoder().encode('admin@box:~$ ').buffer })); });
  expect(new TextDecoder().decode(term.written[0] as Uint8Array)).toBe('admin@box:~$ ');
  act(() => { ws.dispatchEvent(new CloseEvent('close', { code: 4003 })); });
  expect(screen.getByRole('status')).toHaveTextContent('quiet spell');
  expect(document.body.textContent).not.toContain('tk-once');
  page.unmount();
  expect(term.disposed).toBe(false); // already let go on close; unmount has nothing left to close
});

it('says why when the box cannot open a shell, and offers no button', async () => {
  gateway({ 'GET /v1/terminal': () => Response.json({ ...INFO, available: false, reason: 'terminal_unavailable',
    message: 'This gateway has no box terminal service (onemind-terminal.socket).', targets: [] }) });
  render(<MemoryRouter><TerminalPage token="owner-demo" /></MemoryRouter>);
  expect(await screen.findByRole('alert')).toHaveTextContent('onemind-terminal.socket');
  expect(screen.queryByRole('button', { name: 'Open a shell' })).toBeNull();
});

it('explains a refused ticket in plain words', async () => {
  gateway({
    'GET /v1/terminal': () => Response.json(INFO),
    'POST /v1/terminal/sessions': () => Response.json({ error: 'permission_denied', reason: 'session_required',
      message: 'A terminal opens only from a signed-in browser session.' }, { status: 403 }),
  });
  render(<MemoryRouter><TerminalPage token="owner-demo" /></MemoryRouter>);
  fireEvent.click(await screen.findByRole('button', { name: 'Open a shell' }));
  expect(await screen.findByRole('alert')).toHaveTextContent('Sign in to the dashboard with your own account');
  expect(sockets).toHaveLength(0);
});

it('names each way a session ends', () => {
  expect(closedWords(4004, '')).toMatch(/few hours/);
  expect(closedWords(1013, '')).toMatch(/Too many/);
  expect(closedWords(1011, 'The audit log cannot be written, so no shell is opened.')).toMatch(/audit log/);
  expect(closedWords(1000, 'The shell ended.')).toBe('The shell ended.');
});
