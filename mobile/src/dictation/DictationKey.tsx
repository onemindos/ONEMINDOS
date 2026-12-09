// SPDX-License-Identifier: Apache-2.0
// Phone dictation key (G1f, founder 2026-12-02): hold, speak, release. The clip goes to the box's own speech
// worker; the text comes back and each dictation is kept on the box as a Notes record. Nothing runs in the cloud.
import { useNavigation, type NavigationProp } from '@react-navigation/native';
import { useCallback, useEffect, useRef, useState } from 'react';
import { Pressable, Share, Text } from 'react-native';
import type { DictationStatus } from '../api/client';
import { File } from '../device/files';
import { useRecorder } from '../device/mic';
import type { RootParams } from '../nav';
import { useSignedIn } from '../session';
import { Button, Card, H2, P } from '../ui/bits';
import { font, radiusControl, useTheme } from '../ui/theme';

export function DictationKey() {
  const { api } = useSignedIn();
  const nav = useNavigation<NavigationProp<RootParams>>();
  const theme = useTheme();
  const recorder = useRecorder();
  const native = useRef(recorder);
  native.current = recorder;
  const holding = useRef(false);
  const [status, setStatus] = useState<DictationStatus>();
  const [unknown, setUnknown] = useState(false);
  const [recording, setRecording] = useState(false);
  const [busy, setBusy] = useState(false);
  const [text, setText] = useState('');
  const [error, setError] = useState('');

  useEffect(() => {
    let current = true;
    if (!api.dictationStatus) { setUnknown(true); return; }
    api.dictationStatus().then(
      (s) => { if (current) setStatus(s); },
      () => { if (current) setUnknown(true); },
    );
    return () => { current = false; };
  }, [api]);

  const start = useCallback(async () => {
    holding.current = true;
    setError('');
    try {
      if (await native.current.start() !== 'Allowed') { holding.current = false; setError('Allow microphone use to dictate.'); return; }
      if (!holding.current) { await native.current.stop().catch(() => undefined); return; }
      setRecording(true);
    } catch { holding.current = false; setError('The microphone could not start.'); }
  }, []);

  const stop = useCallback(async () => {
    if (!holding.current) return;
    holding.current = false;
    setRecording(false);
    setBusy(true);
    try {
      const uri = await native.current.stop();
      if (!uri || !api.dictationTranscribe) { setError('Nothing was recorded.'); return; }
      const result = await api.dictationTranscribe({ audio: await new File(uri).base64(), format: 'm4a', save: true });
      setText(result.text);
      if (!result.text) setError('No speech was heard. Hold the key and try again.');
    } catch (e) {
      setError(e instanceof Error && e.message ? e.message : 'The box could not turn that into text.');
    } finally { setBusy(false); }
  }, [api]);

  useEffect(() => () => {
    if (holding.current) void native.current.stop().catch(() => undefined);
  }, []);

  if (unknown) return <Card testID="dictation">
    <H2>Dictation</H2>
    <P>This box does not offer dictation yet.</P>
  </Card>;
  const ready = status?.state === 'ready';
  return <Card testID="dictation">
    <H2>Dictation</H2>
    {!status ? <P muted>Checking the box's speech engine…</P> : null}
    {status && !ready ? <>
      <P>{status.message}</P>
      <Button label="Open Models" variant="secondary" onPress={() => nav.navigate('DictationModels')} />
    </> : null}
    {ready ? <>
      <Pressable
        testID="dictation-key"
        accessibilityRole="button"
        accessibilityLabel="Hold to dictate"
        accessibilityHint="Hold, speak, then release to turn your voice into text"
        disabled={busy}
        onPressIn={() => void start()}
        onPressOut={() => void stop()}
        style={{ minHeight: 96, borderRadius: radiusControl, alignItems: 'center', justifyContent: 'center',
          backgroundColor: recording ? theme.danger : theme.action, opacity: busy ? 0.55 : 1 }}>
        <Text style={{ color: recording ? theme.dangerText : theme.actionText, fontWeight: font.semibold, fontSize: font.sm }}>
          {busy ? 'Turning speech into text…' : recording ? 'Listening… release to finish' : 'Hold to dictate'}
        </Text>
      </Pressable>
      <P muted small>Speech is turned into text on your box{status.active_model ? ` (${status.active_model})` : ''}. Nothing leaves your network.</P>
    </> : null}
    {error ? <P>{error}</P> : null}
    {text ? <>
      <P>{text}</P>
      <Button label="Share or copy text" variant="secondary" onPress={() => void Share.share({ message: text })} />
    </> : null}
    {status ? <Button label="Dictation history and models" variant="secondary" onPress={() => nav.navigate('DictationModels')} /> : null}
  </Card>;
}
