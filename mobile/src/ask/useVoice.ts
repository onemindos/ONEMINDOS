// SPDX-License-Identifier: Apache-2.0
// Push-to-talk for Ask (E5). The phone only records; the words come from the speech engine on the box (the Whisper
// worker behind the Recorder app), so no audio leaves the home. If the box has no engine, this says so and stays off.
import { useEffect, useRef, useState } from 'react';
import { File } from '../device/files';
import { useRecorder } from '../device/mic';
import { asLocalFile } from '../files/native';
import { uploadLocalFile } from '../lib/filesTransfer';
import { uuidv4 } from '../lib/uuid';
import { useSignedIn } from '../session';
import { transcriptFromNote } from './legacy';

export type VoiceState = 'checking' | 'unavailable' | 'idle' | 'recording' | 'working';
const LIMIT = 24 * 1024 * 1024;

export function useVoice(onWords: (text: string) => void) {
  const { api, me, principal } = useSignedIn();
  const recorder = useRecorder();
  const native = useRef(recorder);
  native.current = recorder;
  const live = useRef(false);
  const alive = useRef(true);
  const [state, setState] = useState<VoiceState>('checking');
  const [message, setMessage] = useState('');
  const account = me?.principal.id ?? principal?.id;

  useEffect(() => {
    alive.current = true;
    let current = true;
    if (!api.recorderStatus || !api.saveRecording) setState('unavailable');
    else void api.recorderStatus().then(
      (s) => { if (current) setState(s.transcription_configured ? 'idle' : 'unavailable'); },
      () => { if (current) setState('unavailable'); },
    );
    return () => {
      current = false;
      alive.current = false;
      if (live.current) void native.current.stop().catch(() => undefined);
    };
  }, [api]);

  async function begin() {
    if (state !== 'idle') return;
    setMessage('');
    try {
      if (await recorder.start() !== 'Allowed') { setMessage('Allow microphone use to talk to Legacy.'); return; }
      live.current = true;
      if (alive.current) setState('recording'); else await recorder.stop();
    } catch { setMessage('The microphone could not start.'); }
  }

  async function end() {
    if (!live.current) return;
    live.current = false;
    setState('working');
    try {
      const uri = await recorder.stop();
      if (!uri || !account || !api.saveRecording) { setMessage('No recording was made.'); return; }
      const key = uuidv4();
      const name = `recording-${key}.m4a`;
      const file = asLocalFile(new File(uri), name);
      if (file.size < 1 || file.size > LIMIT) { setMessage('That recording is empty or too long.'); return; }
      await uploadLocalFile(api, file, `home:${account}`, '/');
      const saved = await api.saveRecording({ filename: name, title: 'Ask Legacy (voice)', transcribe: true }, key);
      const note = saved.note_id && api.builtinRecord ? await api.builtinRecord('notes', saved.note_id) : undefined;
      const words = transcriptFromNote(String((note as { body?: string } | undefined)?.body ?? ''));
      if (words) onWords(words); else setMessage('The box heard no words. Try again closer to the microphone.');
    } catch { setMessage('The box could not turn that into words. Type the question instead.'); }
    finally { if (alive.current) setState('idle'); }
  }

  /** Slide to cancel: stop the microphone and throw the clip away. Nothing is uploaded. */
  async function cancel() {
    if (!live.current) return;
    live.current = false;
    try { await recorder.stop(); } catch { /* the clip is discarded either way */ }
    if (alive.current) { setState('idle'); setMessage('Cancelled. Nothing was sent.'); }
  }

  return { state, message, begin, end, cancel };
}
