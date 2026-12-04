// SPDX-License-Identifier: Apache-2.0
// P4: read an answer aloud with the box's voice, only when the person spoke. The audio is made on the box and never
// sent anywhere else. One tap silences it. With no voice engine on the box the answer stays text and says why.
import { useCallback, useEffect, useRef, useState } from 'react';
import { ApiError } from '../api/types';
import { playWav, type Playing } from '../device/speaker';
import { useSignedIn } from '../session';
import { SAY, speakable } from './talk';

export type SpeakerState = 'idle' | 'fetching' | 'speaking';

export function useSpeaker() {
  const { api } = useSignedIn();
  const [state, setState] = useState<SpeakerState>('idle');
  const [note, setNote] = useState('');
  const playing = useRef<Playing | undefined>(undefined);
  const abort = useRef<AbortController | undefined>(undefined);
  const turn = useRef(0);
  const alive = useRef(true);
  const offered = !!api.legacySpeak;

  const silence = useCallback(() => {
    turn.current += 1;
    abort.current?.abort();
    playing.current?.stop();
    playing.current = undefined;
    if (alive.current) setState('idle');
  }, []);

  useEffect(() => {
    alive.current = true;
    return () => { alive.current = false; silence(); };
  }, [silence]);

  const say = useCallback(async (text: string) => {
    const words = speakable(text);
    if (!words || !api.legacySpeak) return;
    silence();
    const mine = turn.current;
    abort.current = new AbortController();
    setNote('');
    setState('fetching');
    try {
      const wav = await api.legacySpeak(words, abort.current.signal);
      if (turn.current !== mine) return;
      playing.current = await playWav(wav);
      if (turn.current !== mine) { playing.current.stop(); return; }
      setState('speaking');
      await playing.current.done;
    } catch (e) {
      if (turn.current !== mine) return;
      setNote(e instanceof ApiError && e.status === 503 ? SAY.noVoice : 'The box could not read that aloud. The answer is above.');
    } finally {
      if (turn.current === mine && alive.current) setState('idle');
    }
  }, [api, silence]);

  return { state, note, offered, say, silence };
}
