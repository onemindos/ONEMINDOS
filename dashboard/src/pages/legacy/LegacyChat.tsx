// SPDX-License-Identifier: Apache-2.0
import { useEffect, useRef, useState, type FormEvent } from 'react';
import { Link } from 'react-router';
import { OneMindError, type OneMind, type components, type paths } from '@onemind/sdk';
import { Button } from '@onemind/ui';
import { Markdown } from '../../apps/notes/Markdown';
import { sessionLapsed, useGateway, viaSdk } from '../../lib/gateway';
import { usePoll } from '../../lib/hooks';
import { uuidv4 } from '../../lib/uuid';
import { useSignedIn } from '../../session';
import type { SavedConversation, Exchange } from './savedConversation';
import './legacyChat.css';

type Turn = components['schemas']['Turn'];
type Site = paths['/v1/sites']['get']['responses'][200]['content']['application/json'][number];
type Attempt = { key: string; body: Turn };

/** The box keeps 5 turns per conversation; the 6th starts a linked one with a recap the box writes. */
const TURN_CAP = 5;
const TURN_BUSY = 'legacy_turn_busy';

function turnBusy(error: unknown) {
  return error instanceof OneMindError && error.status === 409 && error.reason === TURN_BUSY;
}

async function* turnWithRetry(turn: OneMind['legacy']['turn'], attempt: Attempt, signal: AbortSignal) {
  for (const wait of [100, 200, 400, 800, 0]) {
    try {
      for await (const event of turn(attempt.body, attempt.key, signal)) {
        if (event.type === 'error' && event.error === TURN_BUSY) {
          throw new OneMindError(409, 'conflict', event.message ?? 'A Legacy turn is still running', { reason: TURN_BUSY });
        }
        yield event;
      }
      return;
    } catch (error) {
      if (!wait || signal.aborted || !turnBusy(error)) throw error;
      // After Stop, the gateway may still be closing the old stream. Retry the same request key.
      await new Promise<void>(resolve => window.setTimeout(resolve, wait));
      if (signal.aborted) return;
    }
  }
}

const SOURCE_NAMES: Record<string, string> = {
  alerts: 'Alerts', approvals: 'Approvals', calendar: 'Calendar', feed: 'Feed',
  nodes: 'Nodes', notes: 'Notes', places: 'Places', projects: 'Projects', spaces: 'Spaces',
};
const REFERENCE_PATHS = new Set(['/activity', '/approvals', '/calendar', '/map', '/nodes', '/notes', '/spaces', '/work']);

function referenceHref(href: string | undefined) {
  if (!href?.startsWith('/') || href.startsWith('//') || href.includes('\\')) return undefined;
  const url = new URL(href, window.location.origin);
  if (url.origin !== window.location.origin ||
      !(REFERENCE_PATHS.has(url.pathname) || /^\/apps\/[a-z0-9_-]+$/.test(url.pathname))) return undefined;
  return `${url.pathname}${url.search}${url.hash}`;
}

function intentFor(prompt: string, place: string): Turn['intent'] {
  if (place) return 'place';
  if (/^what needs (me|my attention)\b/i.test(prompt)) return 'attention';
  if (/^what happened (overnight|last night)\b/i.test(prompt)) return 'overnight';
  return 'chat';
}

function SourceList({ sources, references }: Pick<Exchange, 'sources' | 'references'>) {
  if (!sources.length && !references.length) return null;
  return <details className="om-legacy-sources">
    <summary>Sources</summary>
    <ul>
      {sources.map(source => <li key={source}>{SOURCE_NAMES[source] ?? source}</li>)}
      {references.map((ref, index) => {
        const label = ref.label || ref.id || ref.kind;
        if (!label) return null;
        const href = referenceHref(ref.href);
        const text = ref.kind ? `${ref.kind.charAt(0).toUpperCase()}${ref.kind.slice(1)} · ${label}` : label;
        return <li key={index}>{href ? <Link to={href}>{text}</Link> : text}</li>;
      })}
    </ul>
  </details>;
}

/** Read a Legacy answer aloud with the box's own voice (POST /v1/legacy/speak). The audio is made for this click only. */
function ReadAloud({ text, speak }: { text: string; speak: (text: string, signal?: AbortSignal) => Promise<Blob> }) {
  const [state, setState] = useState<'idle' | 'working' | 'playing'>('idle');
  const [error, setError] = useState<string>();
  const audio = useRef<HTMLAudioElement | null>(null);
  const url = useRef<string | null>(null);
  const done = () => {
    if (url.current) URL.revokeObjectURL(url.current);
    url.current = null;
    audio.current = null;
    setState('idle');
  };
  useEffect(() => () => { audio.current?.pause(); if (url.current) URL.revokeObjectURL(url.current); }, []);
  async function toggle() {
    if (state === 'playing') { audio.current?.pause(); done(); return; }
    setError(undefined);
    setState('working');
    try {
      const blob = await speak(text.slice(0, 2000));
      url.current = URL.createObjectURL(blob);
      const player = new Audio(url.current);
      audio.current = player;
      player.onended = done;
      player.onerror = () => { setError('This browser could not play the voice.'); done(); };
      await player.play();
      setState('playing');
    } catch (e) {
      done();
      setError(e instanceof OneMindError && e.status === 503 ? 'The box has no voice set up, or it could not read that.'
        : e instanceof OneMindError && e.status === 0 ? 'Could not reach the box.' : e instanceof Error ? e.message : 'Could not read that aloud.');
    }
  }
  return <>
    <Button size="sm" variant="ghost" busy={state === 'working'} onClick={() => void toggle()}>{state === 'playing' ? 'Stop reading' : 'Read aloud'}</Button>
    {error && <span role="alert" className="om-legacy-error">{error}</span>}
  </>;
}

function CopyReply({ text }: { text: string }) {
  const [status, setStatus] = useState<'copied' | 'failed'>();
  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
      setStatus('copied');
    } catch {
      setStatus('failed');
    }
  }
  return <>
    <Button size="sm" variant="ghost" onClick={() => void copy()}>Copy reply</Button>
    {status === 'copied' && <span role="status">Reply copied.</span>}
    {status === 'failed' && <span role="alert" className="om-legacy-error">Could not copy the reply.</span>}
  </>;
}

export function LegacyChat({ initialPrompt, initialPlaceId, saved, onSaved }: {
  initialPrompt?: string;
  initialPlaceId?: string;
  saved?: SavedConversation;
  onSaved?: (id: string) => void;
}) {
  const { token, canDecide, canRequest, signOut } = useSignedIn();
  const gateway = useGateway(token);
  const sites = usePoll<Site[]>(() => viaSdk(gateway.maps.sites), 0);
  const [prompt, setPrompt] = useState(initialPrompt ?? '');
  const [place, setPlace] = useState(saved?.place ?? initialPlaceId ?? '');
  const [allowsProposal, setAllowsProposal] = useState(false);
  const [rows, setRows] = useState<Exchange[]>(saved?.rows ?? []);
  const [retry, setRetry] = useState<Attempt>();
  const [running, setRunning] = useState(false);
  const active = useRef<{ controller: AbortController; key: string } | null>(null);
  // `turns` counts the turns the box holds for this conversation; at the box's cap (5) the next one carries on in a linked conversation.
  const conversation = useRef(saved ? { id: saved.id, place: saved.place, turns: saved.rows.length } : undefined);
  const mayPropose = canDecide === 'yes' && canRequest === 'yes';

  useEffect(() => { if (initialPrompt !== undefined) setPrompt(initialPrompt); }, [initialPrompt]);
  useEffect(() => { if (initialPlaceId !== undefined) setPlace(initialPlaceId); }, [initialPlaceId]);
  useEffect(() => () => active.current?.controller.abort(), []);

  function stop() {
    const turn = active.current;
    if (!turn) return;
    active.current = null;
    turn.controller.abort();
    setRunning(false);
    setRows(current => current.map(row => row.key === turn.key ? { ...row, stopped: true } : row));
  }

  async function stream(attempt: Attempt) {
    if (active.current) return;
    const controller = new AbortController();
    active.current = { controller, key: attempt.key };
    setRunning(true);
    setRetry(undefined);
    const exchange = { key: attempt.key, prompt: attempt.body.prompt, reply: '', sources: [], references: [], approvals: [] };
    setRows(current => current.some(row => row.key === attempt.key)
      ? current.map(row => row.key === attempt.key ? { ...exchange, approvals: row.approvals } : row) : [...current, exchange]);
    const update = (change: (row: Exchange) => Exchange) => {
      setRows(current => current.map(row => row.key === attempt.key ? change(row) : row));
    };
    const sendTurn: OneMind['legacy']['turn'] = (body, key, signal) => gateway.legacy.turn(body, key, signal);
    try {
      for await (const event of turnWithRetry(sendTurn, attempt, controller.signal)) {
        if (controller.signal.aborted) return;
        switch (event.type) {
          case 'sources':
            update(row => ({ ...row, sources: [...new Set(event.sources ?? [])], references: event.references ?? [] }));
            break;
          case 'text':
            update(row => ({ ...row, reply: row.reply + (event.text ?? '') }));
            break;
          case 'carried':
            update(row => ({ ...row, carried: true }));
            break;
          case 'approval': {
            const id = event.action_id;
            if (id) update(row => ({ ...row, approvals: [...new Set([...row.approvals, id])] }));
            break;
          }
          case 'done':
            if (!event.conversation_id) throw new Error('Legacy could not confirm that this conversation was saved.');
            conversation.current = { id: event.conversation_id, place: attempt.body.place_id ?? '',
              turns: attempt.body.conversation_id ? (conversation.current?.turns ?? 0) + 1 : 1 };
            onSaved?.(event.conversation_id);
            return;
          case 'error':
            throw new Error(event.message || 'Legacy could not finish this reply.');
        }
      }
      throw new Error('Legacy’s reply was interrupted.');
    } catch (error) {
      if (controller.signal.aborted) return;
      if (sessionLapsed(error)) { signOut(); return; }
      const message = turnBusy(error) ? 'Legacy is still finishing a reply in this conversation.'
        : error instanceof OneMindError && error.status === 0 ? 'Could not reach Legacy.'
          : error instanceof Error ? error.message : 'Legacy could not finish this reply.';
      update(row => ({ ...row, error: message }));
      setRetry(attempt);
    } finally {
      if (active.current?.controller === controller) {
        active.current = null;
        if (!controller.signal.aborted) setRunning(false);
      }
    }
  }

  function send(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const text = prompt.trim();
    if (active.current || retry || !text) return;
    setPrompt('');
    setAllowsProposal(false);
    const body: Turn = {
      prompt: text, intent: intentFor(text, place),
      place_id: place || null, timezone: Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC',
      allow_action_request: mayPropose && allowsProposal,
    };
    const earlier = conversation.current?.place === place ? conversation.current : undefined;
    if (earlier && earlier.turns >= TURN_CAP) body.continue_from = earlier.id;
    else if (earlier) body.conversation_id = earlier.id;
    void stream({ key: uuidv4(), body });
  }

  return <div className="om-legacy-chat">
    {rows.length > 0 && <div role="log" aria-label="Conversation" aria-busy={running}><ol className="om-legacy-turns">
      {rows.map(row => <li key={row.key}>
        <p className="om-legacy-bubble om-legacy-bubble-user"><strong>You</strong><span>{row.prompt}</span></p>
        {row.reply && <div className="om-legacy-bubble"><strong>Legacy</strong><Markdown source={row.reply} /></div>}
        {row.carried && <p role="note" className="om-hint">Continued from your earlier conversation. Legacy kept a short recap, and nothing was lost.</p>}
        {row.reply && !running && <div className="om-legacy-controls">
          <ReadAloud text={row.reply} speak={(text, signal) => gateway.legacy.speak(text, signal)} />
          <CopyReply text={row.reply} />
        </div>}
        <SourceList sources={row.sources} references={row.references} />
        {row.approvals.map(id => <Link key={id} to={`/approvals?highlight=${encodeURIComponent(id)}`}>Review approval {id}</Link>)}
        {row.error && <p role="alert" className="om-legacy-error">{row.error}</p>}
        {row.stopped && <p role="note" className="om-hint">Reply stopped.</p>}
      </li>)}
    </ol></div>}
    {running && <div className="om-legacy-controls">
      <p role="status" className="om-hint">Legacy is answering…</p>
      <Button size="sm" onClick={stop}>Stop reply</Button>
    </div>}
    {retry && <div className="om-legacy-controls">
      <Button size="sm" onClick={() => void stream(retry)}>Retry reply</Button>
      <Button size="sm" variant="ghost" onClick={() => setRetry(undefined)}>Dismiss</Button>
    </div>}
    <form onSubmit={send} className="om-legacy-composer">
      <label>Message Legacy
        <textarea value={prompt} onChange={event => setPrompt(event.target.value)} maxLength={3000} rows={3}
          placeholder="What needs me?" className="om-input" />
      </label>
      <div className="om-legacy-controls">
        <label>Place
          <select className="om-input" value={place} onChange={event => setPlace(event.target.value)}>
            <option value="">All places</option>
            {place && !sites.data?.some(site => site.id === place) && <option value={place}>{place}</option>}
            {sites.data?.map(site => <option key={site.id} value={site.id}>{site.name}</option>)}
          </select>
        </label>
        {mayPropose && <label><input type="checkbox" checked={allowsProposal}
          onChange={event => setAllowsProposal(event.target.checked)} /> Allow an approval request</label>}
        <Button type="submit" variant="primary" disabled={!prompt.trim() || Boolean(retry)} busy={running}>Send</Button>
      </div>
      {saved && !running && <Link to="/legacy">New conversation</Link>}
      {!saved && rows.length > 0 && <Button variant="ghost" size="sm" disabled={running} onClick={() => {
        conversation.current = undefined;
        setRows([]);
        setRetry(undefined);
      }}>New conversation</Button>}
      {sites.error && <p className="om-hint">Could not load places. <Button size="sm" onClick={() => void sites.reload()}>Retry places</Button></p>}
    </form>
  </div>;
}
