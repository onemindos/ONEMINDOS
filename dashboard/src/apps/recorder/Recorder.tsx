// SPDX-License-Identifier: Apache-2.0
import { useEffect, useMemo, useRef, useState } from 'react';
import { Link, useLocation, useSearchParams } from 'react-router';
import { uuid4, type components } from '@onemind/sdk';
import { Button, Card, PageHeader } from '@onemind/ui';
import { FilesApi } from '../../files/api';
import { viaSdk } from '../../lib/gateway';
import { usePoll } from '../../lib/hooks';
import { useSignedIn } from '../../session';
import { useBuiltinClient } from '../registry';
import { playbackPath, recordingFilename, recordingPlaybackHref } from './attachment';

type Draft = { file: File; key: string };
const capturePath = '/apps/recorder/capture';
const limit = 24 * 1024 * 1024;
const format = (type: string) => type.startsWith('audio/mp4') ? 'm4a' : type.startsWith('audio/ogg') ? 'ogg' : 'webm';

export function Recorder() {
  const { person, token, account, principal } = useSignedIn();
  const { pathname } = useLocation();
  const [query] = useSearchParams();
  const attachment = recordingFilename(query.get('file'));
  const invalidLink = !attachment && (query.has('file') || pathname === playbackPath);
  // The permission belongs to the loaded document. An SPA route change cannot grant it.
  const documentUrl = performance.getEntriesByType?.('navigation')[0]?.name;
  const fresh = !!documentUrl && new URL(documentUrl).pathname === pathname;
  const capture = fresh && pathname === capturePath;
  const playback = fresh && pathname === playbackPath;
  return <RecorderPanel key={JSON.stringify([person, attachment, capture, playback, invalidLink])}
    token={token} capture={capture} playback={playback} invalidLink={invalidLink}
    root={account?.id || principal?.id ? `home:${account?.id ?? principal?.id}` : undefined}
    attachment={attachment} />;
}

function RecorderPanel({ token, capture, playback, invalidLink, root, attachment }: {
  token: string; capture: boolean; playback: boolean; invalidLink: boolean; root?: string; attachment?: string;
}) {
  const files = useMemo(() => new FilesApi(token), [token]);
  const gateway = useBuiltinClient();
  const status = usePoll(() => viaSdk(() => gateway.call<components['schemas']['RecorderStatus']>({
    method: 'GET', path: '/v1/recorder',
  })), 0);
  const machine = useRef<MediaRecorder | null>(null);
  const alive = useRef(true);
  const uploaded = useRef<string | null>(null);
  const [draft, setDraft] = useState<Draft>();
  const [audio, setAudio] = useState('');
  const [title, setTitle] = useState('');
  const [note, setNote] = useState<string>();
  const [recording, setRecording] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
      const current = machine.current;
      if (current && current.state !== 'inactive') current.stop();
      current?.stream.getTracks().forEach((track) => track.stop());
    };
  }, []);
  useEffect(() => () => { if (audio) URL.revokeObjectURL(audio); }, [audio]);

  async function start() {
    if (!capture) return;
    setPending(true);
    setError('');
    let source: MediaStream | undefined;
    try {
      source = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (!alive.current) { source.getTracks().forEach((track) => track.stop()); return; }
      const mimeType = ['audio/webm;codecs=opus', 'audio/mp4', 'audio/ogg;codecs=opus'].find(MediaRecorder.isTypeSupported);
      if (!mimeType) throw new Error('This browser has no supported recording format.');
      const recorder = new MediaRecorder(source, { mimeType });
      const parts: Blob[] = [];
      let count = 0;
      let tooLarge = false;
      recorder.ondataavailable = (event) => {
        count += event.data.size;
        if (count <= limit) parts.push(event.data);
        else {
          tooLarge = true;
          if (recorder.state !== 'inactive') recorder.stop();
        }
      };
      recorder.onstop = () => {
        recorder.stream.getTracks().forEach((track) => track.stop());
        if (!alive.current) return;
        setRecording(false);
        if (tooLarge || !count) { setError(tooLarge ? 'Recording exceeded 24 MiB.' : 'The microphone did not produce audio.'); return; }
        const key = uuid4();
        const file = new File(parts, `recording-${key}.${format(mimeType)}`, { type: mimeType });
        setDraft({ file, key });
        setAudio(URL.createObjectURL(file));
      };
      recorder.onerror = () => { if (alive.current) setError('The microphone stopped before recording finished.'); };
      machine.current = recorder;
      recorder.start(1000);
      uploaded.current = null;
      setAudio('');
      setDraft(undefined);
      setNote(undefined);
      setRecording(true);
    } catch (e) {
      source?.getTracks().forEach((track) => track.stop());
      setError(e instanceof Error ? e.message : 'Microphone could not start.');
    } finally { if (alive.current) setPending(false); }
  }

  async function save(transcribe: boolean) {
    if (!draft || !root) return;
    setPending(true);
    setError('');
    try {
      if (uploaded.current !== draft.file.name) {
        await files.upload(draft.file, root, '/', () => undefined);
        uploaded.current = draft.file.name;
      }
      const saved = await viaSdk(() => gateway.call<components['schemas']['SavedRecording']>({
        method: 'POST', path: '/v1/recorder', timeoutMs: 110000, headers: { 'Idempotency-Key': draft.key + (transcribe ? '-text' : '-audio') },
        body: { filename: draft.file.name, title: title.trim(), transcribe } satisfies components['schemas']['SaveRecording'],
      }));
      if (!saved.note_id) throw new Error("The hub did not return a note.");
      setNote(saved.note_id);
    } catch (e) { setError(e instanceof Error ? e.message : 'The recording could not be saved.'); }
    finally { setPending(false); }
  }

  async function load() {
    if (!playback || !root || !attachment) return;
    setPending(true);
    setError('');
    try {
      const blob = await files.fetchBlob(root, '/' + attachment);
      if (alive.current) setAudio(URL.createObjectURL(blob));
    } catch { setError('This recording is unavailable in your Files.'); }
    finally { setPending(false); }
  }

  const available = typeof navigator.mediaDevices?.getUserMedia === 'function' && typeof MediaRecorder !== 'undefined';
  return <div className="dash-stack">
    <PageHeader title="Recorder" />
    {error && <p role="alert">{error}</p>}
    <Card>
      {audio && <audio controls src={audio} aria-label="Recorded audio" />}
      {invalidLink ? <p>This recording link is missing or invalid.</p>
        : attachment ? playback ? <Button disabled={!root || pending} onClick={() => void load()}>Load recording</Button>
          : <Link reloadDocument target="_self" to={recordingPlaybackHref(attachment)} className="om-btn om-btn-primary">Open saved recording</Link>
        : !capture ? <Link reloadDocument target="_self" to={capturePath} className="om-btn om-btn-primary">Open microphone capture</Link> : <>
        {!available && <p>Recording needs microphone access in a supported browser.</p>}
        {recording
          ? <Button onClick={() => machine.current?.stop()}>Stop recording</Button>
          : <Button disabled={!available || pending} onClick={() => void start()}>Start recording</Button>}
        {draft && !recording && !note && <>
          <label>Note title<input className="om-input" maxLength={200} value={title}
            onChange={(event) => setTitle(event.target.value)} /></label>
          <div className="dash-row">
            <Button disabled={!title.trim() || !root || pending || !status.data?.transcription_configured}
              onClick={() => void save(true)}>Transcribe and save to Notes</Button>
            <Button disabled={!title.trim() || !root || pending} onClick={() => void save(false)}>Save audio to Notes</Button>
          </div>
          {status.data && !status.data.transcription_configured && <p>Local transcription is not set up on this box yet.</p>}
          {pending && <p role="status">Saving your recording…</p>}
        </>}
        {note && <Link reloadDocument target="_self" to={`/apps/notes/records/${encodeURIComponent(note)}`}>Open saved note</Link>}
      </>}
    </Card>
  </div>;
}
