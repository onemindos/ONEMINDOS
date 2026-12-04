// SPDX-License-Identifier: Apache-2.0
// P4: play the box's voice. The box makes the WAV (espeak-ng); the phone writes it to its cache, plays it, and removes it.
import { createAudioPlayer, setAudioModeAsync } from 'expo-audio';
import { File, Paths } from './files';

export interface Playing {
  /** Silence it now (audio only). */
  stop(): void;
  /** Resolves when it finished or was stopped. */
  done: Promise<void>;
}

export async function playWav(bytes: Uint8Array): Promise<Playing> {
  const file = new File(Paths.cache, `legacy-voice-${Date.now()}.wav`);
  file.create({ overwrite: true });
  file.write(bytes);
  await setAudioModeAsync({ allowsRecording: false, playsInSilentMode: true });
  const player = createAudioPlayer({ uri: file.uri });
  let finish: () => void = () => undefined;
  const done = new Promise<void>((resolve) => { finish = resolve; });
  let over = false;
  const end = () => {
    if (over) return;
    over = true;
    try { sub.remove(); player.pause(); player.remove(); } catch { /* already gone */ }
    try { file.delete(); } catch { /* cache is cleared by the OS anyway */ }
    finish();
  };
  const sub = player.addListener('playbackStatusUpdate', (status) => { if (status.didJustFinish) end(); });
  player.play();
  return { stop: end, done };
}
