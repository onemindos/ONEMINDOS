// SPDX-License-Identifier: Apache-2.0
// Hold to talk: record from the microphone while the key or the button is held (15 s at most),
// send the clip once, and hand the words back. The clip lives in memory only: it is not stored
// in the browser and the gateway does not write it to disk. Voice only ever produces text.
import { useCallback, useEffect, useRef, useState } from 'react';
import { ApiError } from '../../api/types';
import type { OneMindApi } from '../../api/client';

export const MAX_CLIP_MS = 15_000;
export type TalkState = 'idle' | 'listening' | 'sending';

export interface PushToTalk {
  supported: boolean;
  state: TalkState;
  note: string;
  start: () => void;
  stop: () => void;
}

const canRecord = () => typeof navigator !== 'undefined' && !!navigator.mediaDevices?.getUserMedia && typeof MediaRecorder !== 'undefined';

export function talkNote(e: unknown): string {
  if (e instanceof ApiError && e.reason === 'engine_unavailable') return 'Voice is not set up on this box: it needs the local Whisper worker. Type the command instead.';
  if (e instanceof ApiError && e.status === 429) return 'The box is still listening to the last clip. Try again in a moment.';
  if (e instanceof DOMException && (e.name === 'NotAllowedError' || e.name === 'SecurityError')) return 'The microphone is blocked for this page. Allow it in the browser to use voice.';
  if (e instanceof DOMException && e.name === 'NotFoundError') return 'No microphone was found.';
  return 'Voice did not work this time. Type the command instead.';
}

export function usePushToTalk(api: Pick<OneMindApi, 'voiceCommand'>, labels: () => string[], onText: (text: string) => void): PushToTalk {
  const [state, setState] = useState<TalkState>('idle');
  const [note, setNote] = useState('');
  const held = useRef(false);
  const mounted = useRef(false);
  const recorder = useRef<MediaRecorder | undefined>(undefined);
  const cap = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const latest = useRef({ api, labels, onText });
  latest.current = { api, labels, onText };
  const supported = !!api.voiceCommand && canRecord();

  const finish = useCallback(() => {
    clearTimeout(cap.current);
    cap.current = undefined;
    if (recorder.current?.state === 'recording') recorder.current.stop();
  }, []);

  const start = useCallback(() => {
    if (!supported || held.current || recorder.current) return;
    held.current = true;
    setNote('');
    navigator.mediaDevices.getUserMedia({ audio: true }).then((stream) => {
      const release = () => stream.getTracks().forEach((t) => t.stop());
      if (!held.current) { release(); return; } // let go before the microphone opened
      const chunks: Blob[] = [];
      const rec = new MediaRecorder(stream);
      recorder.current = rec;
      rec.ondataavailable = (e) => { if (e.data.size) chunks.push(e.data); };
      rec.onstop = () => {
        release();
        recorder.current = undefined;
        held.current = false;
        if (!mounted.current) return;
        const clip = new Blob(chunks, { type: rec.mimeType || 'audio/webm' });
        chunks.length = 0;
        if (!clip.size) { setState('idle'); return; }
        setState('sending');
        const { api: a, labels: l, onText: done } = latest.current;
        a.voiceCommand!(clip, l()).then(
          (text) => { setState('idle'); if (text.trim()) done(text); else setNote('Nothing was heard. Hold the key, speak, then let go.'); },
          (e: unknown) => { setState('idle'); setNote(talkNote(e)); },
        );
      };
      rec.start();
      setState('listening');
      cap.current = setTimeout(finish, MAX_CLIP_MS);
    }, (e: unknown) => { held.current = false; setState('idle'); setNote(talkNote(e)); });
  }, [supported, finish]);

  const stop = useCallback(() => { held.current = false; finish(); }, [finish]);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      held.current = false;
      finish();
    };
  }, [finish]);
  return { supported, state, note, start, stop };
}
