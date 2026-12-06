// SPDX-License-Identifier: Apache-2.0
// The Terminal app (worklist #35): a login shell on the box in the browser. The gateway hands out a one-minute,
// single-use ticket only to an owner with a fresh step-up (the SDK asks for it in place), then pumps the box's
// shell over a WebSocket (core/onemind_core/terminal.py). xterm.js draws it.
import { useEffect, useRef, useState } from 'react';
import { OneMindError, type paths } from '@onemind/sdk';
import { Button, PageHeader } from '@onemind/ui';
import { FitAddon } from '@xterm/addon-fit';
import { Terminal as XTerm } from '@xterm/xterm';
import '@xterm/xterm/css/xterm.css';
import { useGateway } from '../lib/gateway';
import { useSignedIn } from '../session';
import { useShell } from '../shell/Shell';

type Info = paths['/v1/terminal']['get']['responses'][200]['content']['application/json'];
type Ticket = paths['/v1/terminal/sessions']['post']['responses'][201]['content']['application/json'];

// The WebSocket is not an OpenAPI path; it lives under GET /v1/terminal and the ticket names it (TerminalTicket.path).
const TERMINAL = '/v1/terminal';
const WS = `${TERMINAL}/ws`;

export function TerminalWindow() {
  const { role } = useShell();
  const { token, mock } = useSignedIn();
  if (role === undefined) return <p role="status">Checking your role…</p>;
  if (mock || role !== 'owner') return <p role="alert">Only the box owner can open a terminal on the box.</p>;
  return <TerminalPage token={token} />;
}

/** Why a session ended, in plain words, from the WebSocket close code. */
export function closedWords(code: number, reason: string): string {
  if (code === 4003) return 'The session closed after a quiet spell. Open a new one to carry on.';
  if (code === 4004) return 'Sessions end after a few hours. Open a new one to carry on.';
  if (code === 1008) return 'The box refused this session. Open a new one.';
  if (code === 1013) return 'Too many terminal sessions are open. Close one first.';
  if (code === 1011) return reason || 'The box terminal service is not available right now.';
  return reason || 'The session ended.';
}

function ticketError(e: unknown): string {
  if (e instanceof OneMindError) {
    if (e.reason === 'step_up_required') return 'Confirm it is you (password and authenticator code, or your passkey) to open a shell.';
    if (e.reason === 'session_required') return 'Sign in to the dashboard with your own account to open a shell.';
    if (e.status === 409 || e.status === 403) return e.message;
  }
  return 'Could not open a shell.';
}

function closeLive(live: { current: { socket: WebSocket; term: XTerm; observer?: ResizeObserver } | null }) {
  const s = live.current;
  live.current = null;
  s?.observer?.disconnect();
  s?.socket.close();
  s?.term.dispose();
}

export function TerminalPage({ token }: { token: string }) {
  const sdk = useGateway(token);
  const screen = useRef<HTMLDivElement>(null);
  const live = useRef<{ socket: WebSocket; term: XTerm; observer?: ResizeObserver } | null>(null);
  const [info, setInfo] = useState<Info>();
  const [loadError, setLoadError] = useState('');
  const [status, setStatus] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    let on = true;
    sdk.call<Info>({ method: 'GET', path: '/v1/terminal' })
      .then((i) => { if (on) setInfo(i); })
      .catch(() => { if (on) setLoadError('Could not read whether this box can open a terminal.'); });
    return () => { on = false; };
  }, [sdk]);

  useEffect(() => () => closeLive(live), []);

  function end() {
    closeLive(live);
  }

  async function start() {
    if (!screen.current || live.current) return;
    setBusy(true);
    setError('');
    setStatus('Opening…');
    try {
      const grant = await sdk.call<Ticket>({ method: 'POST', path: '/v1/terminal/sessions' });
      if (!grant || grant.path !== WS || typeof grant.ticket !== 'string' || !grant.ticket) throw new Error('Invalid terminal ticket.');
      if (!screen.current) return;
      const term = new XTerm({ cursorBlink: true, convertEol: false, fontFamily: 'ui-monospace, Menlo, monospace', fontSize: 14 });
      const fit = new FitAddon();
      term.loadAddon(fit);
      term.open(screen.current);
      fit.fit();
      const url = new URL(grant.path, window.location.origin);
      url.protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
      url.searchParams.set('ticket', grant.ticket);
      url.searchParams.set('cols', String(term.cols));
      url.searchParams.set('rows', String(term.rows));
      const socket = new WebSocket(url);
      socket.binaryType = 'arraybuffer';
      const encoder = new TextEncoder();
      const state = { socket, term, observer: undefined as ResizeObserver | undefined };
      live.current = state;
      socket.addEventListener('open', () => { setStatus('Connected'); setOpen(true); term.focus(); });
      socket.addEventListener('message', (event: MessageEvent) => {
        term.write(typeof event.data === 'string' ? event.data : new Uint8Array(event.data as ArrayBuffer));
      });
      socket.addEventListener('close', (event: CloseEvent) => {
        if (live.current === state) {
          setStatus(closedWords(event.code, event.reason));
          setOpen(false);
          state.observer?.disconnect();
          live.current = null;
        }
      });
      term.onData((data) => { if (socket.readyState === WebSocket.OPEN) socket.send(encoder.encode(data)); });
      term.onResize(({ cols, rows }) => {
        if (socket.readyState === WebSocket.OPEN) socket.send(JSON.stringify({ type: 'resize', cols, rows }));
      });
      if (typeof ResizeObserver !== 'undefined') {
        state.observer = new ResizeObserver(() => fit.fit());
        state.observer.observe(screen.current);
      }
    } catch (e) {
      setStatus('');
      setError(ticketError(e));
    } finally {
      setBusy(false);
    }
  }

  function stop() {
    end();
    setOpen(false);
    setStatus('Session ended.');
  }

  const available = info?.available === true;
  return <section className="dash-stack">
    <PageHeader title="Terminal" />
    {loadError && <p role="alert">{loadError}</p>}
    {info && !available && <p role="alert">{info.message}</p>}
    {info && available && <>
      <p className="om-hint">A shell on this box as <strong>{info.user}</strong> (it can use sudo). Opening one asks you to
        confirm it is you. The start and end are recorded, not what you type. It closes after {Math.round(info.idle_timeout_s / 60)} quiet minutes.</p>
      <p className="om-hint">{info.cli_hint}</p>
      <div className="om-row">
        {open ? <Button size="sm" onClick={stop}>End session</Button>
          : <Button size="sm" disabled={busy} onClick={() => void start()}>Open a shell</Button>}
      </div>
    </>}
    {info && <p className="om-hint">{info.machines_note}</p>}
    {status && <p role="status">{status}</p>}
    {error && <p role="alert">{error}</p>}
    <div ref={screen} role="region" aria-label="Box terminal"
      style={{ height: '65vh', minHeight: '12rem', background: '#000', padding: 4, display: available ? 'block' : 'none' }} />
  </section>;
}
