// SPDX-License-Identifier: Apache-2.0
import { useNavigation, type NavigationProp } from '@react-navigation/native';
import { useEffect, useRef, useState } from 'react';
import { TextInput } from 'react-native';
import { File } from '../../device/files';
import { usePlayback, useRecorder } from '../../device/mic';
import { asLocalFile, nativeFiles } from '../../files/native';
import { uploadLocalFile } from '../../lib/filesTransfer';
import { uuidv4 } from '../../lib/uuid';
import type { RootParams } from '../../nav';
import { useSignedIn } from '../../session';
import { Button, Card, P } from '../../ui/bits';
import { useTheme } from '../../ui/theme';

const limit = 24 * 1024 * 1024;
const fileName = /^recording-[a-f0-9-]{36}\.(?:m4a|webm|ogg|wav|mp4)$/;
type Draft = { uri: string; name: string; key: string };

export function Recorder({ attachment }: { attachment?: string }) {
  const { api, me, principal } = useSignedIn();
  const nav = useNavigation<NavigationProp<RootParams>>();
  const theme = useTheme();
  const recorder = useRecorder();
  const native = useRef(recorder);
  native.current = recorder;
  const active = useRef(false);
  const alive = useRef(true);
  const uploaded = useRef('');
  const [draft, setDraft] = useState<Draft>();
  const [title, setTitle] = useState('');
  const [note, setNote] = useState('');
  const [recording, setRecording] = useState(false);
  const [savedAudio, setSavedAudio] = useState<string>();
  const [allowed, setAllowed] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState('');
  const playback = usePlayback(savedAudio ?? draft?.uri ?? null);
  const account = me?.principal.id ?? principal?.id;
  const root = account ? `home:${account}` : undefined;
  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
      if (active.current) void native.current.stop().catch(() => undefined);
    };
  }, []);
  useEffect(() => {
    let current = true;
    void api.recorderStatus?.().then(
      (status) => { if (current) setAllowed(status.transcription_configured); },
      () => { if (current) setAllowed(false); },
    );
    return () => { current = false; };
  }, [api]);

  async function start() {
    setPending(true);
    setError('');
    try {
      if (await recorder.start() !== 'Allowed') { setError('Allow microphone use to record audio.'); return; }
      if (!alive.current) { await recorder.stop(); return; }
      playback.pause();
      active.current = true;
      setDraft(undefined);
      setSavedAudio(undefined);
      setNote('');
      uploaded.current = '';
      setRecording(true);
    } catch { setError('The microphone could not start.'); }
    finally { if (alive.current) setPending(false); }
  }

  async function stop() {
    setPending(true);
    setError('');
    try {
      const uri = await recorder.stop();
      if (!uri) { setError('No recording was saved by the microphone.'); return; }
      const key = uuidv4();
      setDraft({ uri, key, name: `recording-${key}.m4a` });
    } catch { setError('The recording could not be stopped.'); }
    finally { active.current = false; setRecording(false); setPending(false); }
  }

  async function save(transcribe: boolean) {
    if (!draft || !root || !api.saveRecording) return;
    setPending(true);
    setError('');
    try {
      if (uploaded.current !== draft.name) {
        const file = asLocalFile(new File(draft.uri), draft.name);
        if (file.size < 1 || file.size > limit) { setError('Recordings must be between 1 byte and 24 MiB.'); return; }
        await uploadLocalFile(api, file, root, '/');
        uploaded.current = draft.name;
      }
      const saved = await api.saveRecording({ filename: draft.name, title: title.trim(), transcribe },
        draft.key + (transcribe ? '-text' : '-audio'));
      if (!saved.note_id) throw new Error("The hub did not return a note.");
      setNote(saved.note_id);
    } catch { setError('The recording could not be saved.'); }
    finally { setPending(false); }
  }

  async function load() {
    if (!root || !attachment || !fileName.test(attachment)) return;
    setPending(true);
    setError('');
    try { setSavedAudio(await nativeFiles.download(api.filesDownloadRequest(root, '/' + attachment), attachment)); }
    catch { setError('This recording is unavailable in your Files.'); }
    finally { setPending(false); }
  }

  return <Card>
    {error ? <P>{error}</P> : null}
    {draft || savedAudio ? <Button label="Play recording" onPress={playback.play} disabled={pending} /> : null}
    {draft || savedAudio ? <Button label="Pause playback" onPress={playback.pause} disabled={pending} /> : null}
    {attachment ? <Button label="Load recording" onPress={() => void load()} disabled={!root || pending} /> : <>
      <Button label={recording ? 'Stop recording' : 'Start recording'} disabled={pending}
        onPress={() => void (recording ? stop() : start())} />
      {draft && !note ? <>
        <P>Note title</P>
        <TextInput accessibilityLabel="Note title" maxLength={200} value={title} onChangeText={setTitle}
          style={{ borderWidth: 1, borderColor: theme.border, color: theme.text, padding: 12 }} />
        <Button label="Transcribe and save to Notes" onPress={() => void save(true)}
          disabled={!allowed || pending || !root || !title.trim()} />
        <Button label="Save audio to Notes" onPress={() => void save(false)} disabled={pending || !root || !title.trim()} />
        {!allowed ? <P>Local transcription is not set up on this box yet.</P> : null}
      </> : null}
      {note ? <Button label="Open saved note" onPress={() => nav.navigate('BuiltinApp', { id: 'notes', recordId: note })} /> : null}
    </>}
  </Card>;
}
