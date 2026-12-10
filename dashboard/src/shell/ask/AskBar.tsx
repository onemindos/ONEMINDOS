// SPDX-License-Identifier: Apache-2.0
import { useContext, useEffect, useId, useRef, useState, type FormEvent, type RefObject } from 'react';
import { useNavigate } from 'react-router';
import { Button, Dialog, LegacyMark, PageHeader } from '@onemind/ui';
import { openUrl } from '../../data/adapters';
import { useHub } from '../../data/hub';
import { openAppOrSay } from '../../lib/openApp';
import { useGateway } from '../../lib/gateway';
import { useSignedIn } from '../../session';
import { useShell } from '../Shell';
import { VoiceMic } from '../voice/VoiceMic';
import { useTalkKey } from '../keys/useTalkKey';
import { usePushToTalk } from '../voice/usePushToTalk';
import { href } from '../routes';
import { SpacesInfoContext } from '../spacesInfo';
import { useOptionalSpacesController } from '../spaces/SpacesController';
import { getJson } from '../../pages/records';
import { searchHub, type HubAction, type HubSearchResult } from './hubSearch';
import { findPanels, layoutCommand, normalize, openPanel, runLayoutCommand } from './layoutCommands';
import { applyVoiceAction, previewVoiceAction, resolveVoicePanels, type VoiceAction } from './voicePanels';
import './ask.css';

function askIntent(value: string) {
  const query = normalize(value);
  const app = query.startsWith('open ');
  const space = /^(?:switch to|go to) /.test(query);
  return { name: query.replace(/^(?:open|switch to|go to|show) /, ''), scope: app ? 'app' : space ? 'space' : 'either' };
}

function AskForm({ focus, voiceFocus, onOpened }: {
  focus?: RefObject<HTMLInputElement | null>;
  voiceFocus?: RefObject<HTMLButtonElement | null>;
  onOpened?: () => void;
}) {
  const { api, mock, token } = useSignedIn();
  const { apps } = useHub();
  const { nav, requestApp } = useShell();
  const fieldId = useId();
  const info = useContext(SpacesInfoContext);
  const store = useOptionalSpacesController();
  const gateway = useGateway(token);
  const navigate = useNavigate();
  const [value, setValue] = useState('');
  const [error, setError] = useState('');
  const [results, setResults] = useState<HubSearchResult[]>([]);
  const [searching, setSearching] = useState(false);
  const [pending, setPending] = useState<{ action: VoiceAction; preview: string } | undefined>();
  const request = useRef<AbortController | undefined>(undefined);
  // Releasing the mic transcribes the clip. The transcript stays in the field until the person submits it.
  const talk = usePushToTalk(api, () => [...nav.map(item => item.label), ...(apps.data ?? []).filter(app => app.installed).map(app => app.name ?? app.id)], heard => { setValue(heard.slice(0, 200)); setError(''); });
  useTalkKey(talk);
  const { name, scope } = askIntent(value);
  const spaces = info?.spaces ?? [];
  const panels = scope === 'space' ? [] : findPanels(store?.doc, name).slice(0, 8);
  const installed = mock ? [] : (apps.data ?? []).filter(app => app.installed);
  const matchingScreens = name && scope !== 'space' ? nav.filter(item => (
    [item.label, item.id, item.id === 'map' ? 'OneMap' : ''].some(text => normalize(text).includes(name))
  )).slice(0, 5) : [];
  const matchingSpaces = name && scope !== 'app' ? spaces.filter(item => normalize(item.name).includes(name)).slice(0, 5) : [];
  const matchingApps = name && scope !== 'space' ? installed.filter(app => normalize(app.name ?? app.id).includes(name)).slice(0, 5) : [];
  useEffect(() => () => request.current?.abort(), []);

  function open(path: string) {
    onOpened?.();
    navigate(path);
  }

  function openApp(app: (typeof installed)[number]) {
    if (app.browser) open(href.browser(app.id));
    else {
      const url = openUrl(app);
      if (url) {
        openAppOrSay(api, app.name ?? app.id, url);
        onOpened?.();
      } else open(href.manage(app.id));
    }
  }

  // A read runs now; anything that changes something is never run from here: the person names the app
  // ("start <app>") and the request goes to the approval queue like every other change.
  async function runAction(label: string, action: HubAction) {
    if (action.effect !== 'read') {
      setError(`${label} needs your approval. Say which app, for example "restart <app>", and it is sent for approval.`);
      return;
    }
    setError('');
    try {
      const body = await getJson<unknown>(gateway, action.route.slice('GET '.length) as Parameters<typeof getJson>[1]);
      const count = Array.isArray(body) ? body.length : body && typeof body === 'object' ? Object.keys(body).length : 0;
      setError(`${label}: the hub answered with ${count} ${Array.isArray(body) ? 'items' : 'fields'}.`);
    } catch {
      setError(`${label} could not run.`);
    }
  }

  function handToLegacy() {
    if (mock) {
      setError('Legacy is not connected yet. Enter an app or Space name.');
      return;
    }
    onOpened?.();
    navigate('/legacy', { state: { askDraft: value.trim(), placeId: info?.placeId } });
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!name || searching) return;

    const voice = resolveVoicePanels(store?.doc, value);
    if (voice) {
      // Preview first; showing panels is a view change, so it needs a click but no approval.
      if (voice.kind === 'ask') setError(voice.question);
      else setPending({ action: voice.action, preview: previewVoiceAction(voice.action) });
      return;
    }
    const command = layoutCommand(value);
    if (command) {
      const result = runLayoutCommand(store?.doc, command);
      if (typeof result === 'string') setError(result);
      else {
        store?.update(current => {
          const next = runLayoutCommand(current, command);
          return typeof next === 'string' ? current : next;
        });
        open('/');
      }
      return;
    }
    // "send stop to rover": files a device.command, a physical action a person approves in Approvals.
    const send = /^send ([a-z][a-z0-9._-]{0,39}) to (.+)$/i.exec(value.trim());
    if (send && !mock) {
      const devices = await gateway.integrationDevices.list().catch(() => []);
      const device = devices.find(item => [item.name, item.id].some(label => normalize(label) === normalize(send[2]!)));
      if (!device) { setError('No joined device has that name.'); return; }
      try {
        await gateway.integrationDevices.requestCommand(device.id, send[1]!.toLowerCase());
        open('/approvals');
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Could not file that request.');
      }
      return;
    }
    const action = /^(start|stop|restart) (.+)$/i.exec(value.trim());
    if (action) {
      const app = installed.find(item => [item.name ?? '', item.id].some(label => normalize(label) === normalize(action[2]!)));
      if (app) {
        const type = action[1]!.toLowerCase();
        onOpened?.();
        await requestApp(type === 'start' ? 'app.start' : type === 'stop' ? 'app.stop' : 'app.restart', app.id);
        return;
      }
    }

    if (scope !== 'app') {
      const space = spaces.find(space => [space.name, space.id].some(item => normalize(item) === name));
      if (space) {
        open(`/spaces?show=${encodeURIComponent(space.id)}`);
        return;
      }
      if (scope === 'space') {
        setError(info ? 'No Space matches that name.' : 'Spaces is not connected yet.');
        return;
      }
    }
    const app = installed.find(app => [app.name ?? '', app.id].some(item => normalize(item) === name));
    if (app) {
      openApp(app);
      return;
    }

    const screen = nav.find(screen => (
      [screen.label, screen.id, screen.id === 'map' ? 'OneMap' : ''].some(item => normalize(item) === name)
    ));
    if (screen) {
      open(screen.href);
      return;
    }
    if (name === 'legacy') {
      open('/legacy');
      return;
    }

    if (mock) { handToLegacy(); return; }
    request.current?.abort();
    const pending = new AbortController();
    request.current = pending;
    setSearching(true);
    setError('');
    setResults([]);
    try {
      const matches = await searchHub(gateway, name, pending.signal);
      if (pending.signal.aborted) return;
      if (matches.length) setResults(matches);
      else handToLegacy();
    } catch {
      if (!pending.signal.aborted) setError('Hub search is unavailable.');
    } finally {
      if (!pending.signal.aborted) setSearching(false);
    }
  }

  return <form className="ask-bar" onSubmit={submit}>
    <div className="ask-bar-entry">
      <LegacyMark size={24} />
      <label className="om-visually-hidden" htmlFor={fieldId}>Ask Legacy or open anything</label>
      <input id={fieldId} ref={focus} type="search" value={value} placeholder="Ask Legacy or open anything" maxLength={200}
        onChange={event => { request.current?.abort(); setSearching(false); setResults([]); setValue(event.currentTarget.value); setError(''); setPending(undefined); }} />
      <VoiceMic talk={talk} buttonRef={voiceFocus} className="ask-bar-mic" />
      <Button type="submit" size="sm" disabled={searching}>{searching ? 'Searching…' : 'Search'}</Button>
    </div>
    {voiceFocus && <p className="om-hint">{talk.supported
      ? 'Hold the microphone to speak. Release it to transcribe, then review the text and select Search.'
      : 'Voice is unavailable on this box or browser. You can type instead.'}</p>}
    <p className="om-hint"><strong>Legacy sees:</strong> {info?.name ?? 'Desktop'}, panels {info?.panels.length ? info.panels.join(', ') : 'none'}</p>
    {(error || talk.note) && <p role="status">{error || talk.note}</p>}
    {pending && <p role="status" aria-label="Panel preview">{pending.preview}{' '}<Button type="button" size="sm" onClick={() => {
      store?.update(current => applyVoiceAction(current, pending.action));
      setPending(undefined);
      open('/');
    }}>Show</Button> <Button type="button" variant="ghost" size="sm" onClick={() => setPending(undefined)}>Cancel</Button></p>}
    {!!(matchingScreens.length + matchingSpaces.length + matchingApps.length + panels.length + results.length) && <ul className="ask-results" aria-label="Ask results">
      {matchingApps.map(app => <li key={`app:${app.id}`}><button type="button" onClick={() => openApp(app)}>{app.name ?? app.id}<span>Installed app</span></button></li>)}
      {matchingScreens.map(item => <li key={`screen:${item.id}`}><button type="button" onClick={() => open(item.href)}>{item.label}<span>App</span></button></li>)}
      {matchingSpaces.map(space => <li key={`space:${space.id}`}><button type="button" onClick={() => open(`/spaces?show=${encodeURIComponent(space.id)}`)}>{space.name}<span>Space</span></button></li>)}
      {panels.map(panel => <li key={`panel:${panel.space.id}:${panel.index}:${panel.tab}`}><button type="button" onClick={() => {
        store?.update(current => openPanel(current, panel.space.id, panel.index, panel.tab, panel.id));
        open('/');
      }}>{panel.label}<span>{panel.space.name} · Panel {panel.index + 1}</span></button></li>)}
      {results.map(result => <li key={result.id}>{result.action
        ? <button type="button" onClick={() => void runAction(result.label, result.action!)}>{result.label}<span>{result.detail}</span></button>
        : result.path
        ? <button type="button" onClick={() => open(result.path!)}>{result.label}<span>{result.detail}</span></button>
        : <p>{result.label} · {result.detail}</p>}
        <button type="button" onClick={() => open(`/graph?item=${encodeURIComponent(result.id)}`)}>Show links</button></li>)}
    </ul>}
    {!mock && name && (error || results.length > 0) && <Button type="button" variant="ghost" size="sm" onClick={handToLegacy}>Ask Legacy</Button>}
  </form>;
}

export type AskMode = 'ask' | 'voice';

export function AskBar({ mode, onClose }: { mode: AskMode; onClose: () => void }) {
  const focus = useRef<HTMLInputElement>(null);
  const mic = useRef<HTMLButtonElement>(null);
  const voice = mode === 'voice';
  return <Dialog open title={voice ? 'Voice' : 'Ask'} size="lg" onClose={onClose} initialFocus={voice ? mic : focus}>
    <AskForm focus={focus} voiceFocus={voice ? mic : undefined} onOpened={onClose} />
  </Dialog>;
}

export function AskPage() {
  return <div className="dash-stack"><PageHeader title="Ask" /><AskForm /></div>;
}
