// SPDX-License-Identifier: Apache-2.0
// P4: talking with Legacy. Hold the disc to talk (slide up to lock hands-free, slide left to cancel); the box turns the
// clip into words, Legacy answers on the box with its sources, and the answer is read aloud only because you spoke.
// Tap the disc to silence it. A change Legacy proposes shows as a plan card that only points to Needs you.
// Voice never approves and never stops: approve words are refused and Stop words open the Stop sheet.
import { useEffect, useMemo, useRef, useState } from 'react';
import { AccessibilityInfo, Animated, Modal, PanResponder, Pressable, ScrollView, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import type { Action } from '../api/types';
import type { ChatMessage } from '../ask/legacy';
import { useLegacyChat } from '../ask/useLegacyChat';
import { useVoice } from '../ask/useVoice';
import { useControls } from '../control/Controls';
import { actionTitle, RISK_LABEL } from '../lib/approvals';
import { useSignedIn } from '../session';
import { Badge, Button, Card, Notice, P, s } from '../ui/bits';
import { font, space, useTheme } from '../ui/theme';
import { classifySpoken, discLabel, holdIntent, SAY, shouldSpeak, type HoldIntent } from './talk';
import { useSpeaker } from './useSpeaker';

type Chat = ReturnType<typeof useLegacyChat>;

/** What Legacy proposed, read back from the box. The request is already filed; this card can only open it in Needs you. */
function PlanCard({ id, onOpen }: { id: string; onOpen: (id: string) => void }) {
  const { api } = useSignedIn();
  const [action, setAction] = useState<Action | undefined>();
  useEffect(() => {
    let live = true;
    void api.action(id).then((a) => { if (live) setAction(a); }, () => undefined);
    return () => { live = false; };
  }, [api, id]);
  const where = action?.target ? `${action.target.kind} ${action.target.id}` : undefined;
  return (
    <Card testID={`talk-plan-${id}`}>
      <P>{action ? actionTitle(action) : 'A change Legacy proposed'}</P>
      {where ? <P muted small>On {where}</P> : null}
      <View style={s.wrap}>
        {action?.risk ? <Badge label={RISK_LABEL[action.risk]} tone="warn" /> : null}
        <Badge label="Needs your approval" tone="info" />
      </View>
      <P muted small>The request is filed. Nothing changes until you review it, hold, and confirm with your fingerprint or face.</P>
      <Button testID={`talk-plan-open-${id}`} variant="secondary" label="Review in Needs you" onPress={() => onOpen(id)} />
    </Card>
  );
}

function Line({ m, onOpen }: { m: ChatMessage; onOpen: (id: string) => void }) {
  const t = useTheme();
  const mine = m.role === 'you';
  return (
    <View testID={`talk-${m.role}`} style={{ alignSelf: mine ? 'flex-end' : 'flex-start', maxWidth: '94%', gap: space.sm }}>
      <Text style={{ color: t.muted, fontSize: font.sm }}>{mine ? 'You' : 'Legacy'}</Text>
      {m.text ? <Text selectable style={{ color: t.text, fontSize: font.lg }}>{m.text}</Text> : m.streaming ? <Text style={{ color: t.muted }}>Legacy is answering…</Text> : null}
      {m.sources.length ? (
        <View style={s.wrap} testID="talk-sources">
          <P muted small>Used:</P>
          {m.sources.map((x) => <Badge key={x} label={x} tone="info" />)}
        </View>
      ) : null}
      {m.approvals.map((a) => <PlanCard key={a.actionId} id={a.actionId} onOpen={onOpen} />)}
      {m.carriedRecap ? <Notice text="Continued from your earlier conversation. Legacy kept a short recap, and nothing was lost." tone="info" /> : null}
      {m.error ? <Notice text={m.error} tone="warn" /> : null}
    </View>
  );
}

export function TalkView({ chat, onClose, onOpenApproval }: { chat: Chat; onClose: () => void; onOpenApproval: (id: string) => void }) {
  const t = useTheme();
  const controls = useControls();
  const speaker = useSpeaker();
  const [notice, setNotice] = useState('');
  const [intent, setIntent] = useState<HoldIntent>('hold');
  const [locked, setLocked] = useState(false);
  const [reduceMotion, setReduceMotion] = useState(false);
  const pulse = useRef(new Animated.Value(0)).current;

  const voice = useVoice((words) => {
    void heard(words);
  });
  const voiceRef = useRef(voice);
  voiceRef.current = voice;
  const speakerRef = useRef(speaker);
  speakerRef.current = speaker;

  async function heard(words: string) {
    setNotice('');
    switch (classifySpoken(words)) {
      case 'quiet':
        speakerRef.current.silence();
        return;
      case 'stop':
        // The Stop sheet, where a person holds to confirm. Closing first keeps two sheets from stacking.
        onClose();
        controls.openStop();
        return;
      case 'approve':
        setNotice(SAY.approve);
        return;
      default: {
        const sent = await chat.send(words, true);
        if (shouldSpeak(true, sent.answer, speakerRef.current.offered)) void speakerRef.current.say(sent.answer);
      }
    }
  }

  useEffect(() => {
    let live = true;
    void AccessibilityInfo.isReduceMotionEnabled().then((v) => { if (live) setReduceMotion(v); }).catch(() => undefined);
    const sub = AccessibilityInfo.addEventListener('reduceMotionChanged', setReduceMotion);
    return () => { live = false; sub.remove(); };
  }, []);

  const listening = voice.state === 'recording';
  useEffect(() => {
    if (reduceMotion || !listening) { pulse.setValue(0); return; }
    const loop = Animated.loop(Animated.sequence([
      Animated.timing(pulse, { toValue: 1, duration: 700, useNativeDriver: true }),
      Animated.timing(pulse, { toValue: 0, duration: 700, useNativeDriver: true }),
    ]));
    loop.start();
    return () => loop.stop();
  }, [listening, reduceMotion, pulse]);

  const lockedRef = useRef(false);
  lockedRef.current = locked;
  const start = async () => {
    speakerRef.current.silence();
    setNotice('');
    await voiceRef.current.begin();
  };
  const pan = useMemo(() => PanResponder.create({
    onStartShouldSetPanResponder: () => true,
    onPanResponderGrant: () => {
      // A press on the disc while Legacy talks silences it and does nothing else; a locked recording is sent by a tap.
      if (lockedRef.current) return;
      void start();
    },
    onPanResponderMove: (_e, g) => { if (!lockedRef.current) setIntent(holdIntent(g.dx, g.dy)); },
    onPanResponderRelease: (_e, g) => {
      setIntent('hold');
      if (lockedRef.current) { setLocked(false); void voiceRef.current.end(); return; }
      const outcome = holdIntent(g.dx, g.dy);
      if (outcome === 'lock') setLocked(true);
      else if (outcome === 'cancel') void voiceRef.current.cancel();
      else void voiceRef.current.end();
    },
    onPanResponderTerminate: () => { setIntent('hold'); if (!lockedRef.current) void voiceRef.current.cancel(); },
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }), []);

  const off = voice.state === 'unavailable' || voice.state === 'checking';
  const stateName = off ? 'off'
    : locked ? 'locked'
    : listening ? 'listening'
    : voice.state === 'working' ? 'transcribing'
    : chat.busy ? 'answering'
    : speaker.state === 'speaking' || speaker.state === 'fetching' ? 'speaking'
    : 'idle';
  const label = discLabel(stateName);
  const ring = stateName === 'listening' || stateName === 'locked' ? t.accent : stateName === 'answering' || stateName === 'transcribing' ? t.info : t.borderStrong;

  // Screen readers cannot hold: "activate" starts a locked recording, and the next "activate" sends it.
  const activate = () => {
    if (speaker.state !== 'idle') { speaker.silence(); return; }
    if (locked) { setLocked(false); void voice.end(); return; }
    if (voice.state === 'idle') { setLocked(true); void start(); }
  };

  return (
    <Modal visible animationType="slide" onRequestClose={onClose} accessibilityViewIsModal>
      <SafeAreaView style={{ flex: 1, backgroundColor: t.bg }}>
        <View testID="talk" style={{ flex: 1, padding: space.lg, gap: space.md }}>
          <View style={[s.row, { justifyContent: 'space-between' }]}>
            <Text accessibilityRole="header" style={{ color: t.text, fontSize: font.xl, fontWeight: font.semibold }}>Talk to Legacy</Text>
            <Button testID="talk-close" variant="secondary" label="Close" onPress={onClose} />
          </View>
          {chat.notSetUp ? <Notice text={SAY.noModel} tone="warn" /> : null}
          {voice.state === 'unavailable' ? <Notice testID="talk-no-speech" text={SAY.noSpeech} tone="warn" /> : null}
          <ScrollView style={{ flex: 1 }} contentContainerStyle={{ gap: space.lg }} accessibilityLiveRegion="polite">
            {chat.messages.length === 0 && !off ? <P muted>Hold the disc and ask. Your question is turned into words on your box, and Legacy answers there too.</P> : null}
            {chat.messages.map((m) => <Line key={m.id} m={m} onOpen={onOpenApproval} />)}
          </ScrollView>
          {notice ? <Notice testID="talk-notice" text={notice} tone="info" /> : null}
          {voice.message ? <Notice text={voice.message} tone="warn" /> : null}
          {speaker.note ? <Notice text={speaker.note} tone="info" /> : null}
          {chat.continued > 0 ? <P muted small>This conversation went past five turns, so it carries on in a new one with a recap.</P> : null}
          <View style={{ alignItems: 'center', gap: space.sm }}>
            <Text testID="talk-hint" style={{ color: t.muted, fontSize: font.sm }}>
              {stateName === 'listening' ? (intent === 'lock' ? 'Release to lock' : intent === 'cancel' ? 'Release to cancel' : 'Release to send · slide up to lock · slide left to cancel')
                : stateName === 'locked' ? 'Tap the disc to send'
                : stateName === 'speaking' ? 'Tap the disc to silence'
                : stateName === 'transcribing' ? 'Turning your words into text…'
                : stateName === 'answering' ? 'Legacy is answering…'
                : off ? '' : 'Hold to talk'}
            </Text>
            <View {...(off ? {} : pan.panHandlers)}>
              <Pressable
                testID="talk-disc" accessibilityRole="button" accessibilityLabel={label}
                accessibilityState={{ disabled: off, busy: stateName === 'answering' || stateName === 'transcribing' }}
                accessibilityActions={[{ name: 'activate' }]} onAccessibilityAction={activate}
                disabled={off} onPress={() => { if (speaker.state !== 'idle') speaker.silence(); }}
                style={{ width: 96, height: 96, borderRadius: 48, borderWidth: 6, borderColor: ring, backgroundColor: t.card, alignItems: 'center', justifyContent: 'center', opacity: off ? 0.5 : 1 }}
              >
                <Animated.View style={{ width: 40, height: 40, borderRadius: 20, backgroundColor: ring, opacity: listening && !reduceMotion ? pulse.interpolate({ inputRange: [0, 1], outputRange: [0.5, 1] }) : 1 }} />
              </Pressable>
            </View>
            {reduceMotion || stateName !== 'idle' ? <Text style={{ color: t.muted, fontSize: font.sm }} testID="talk-state-word">{stateName === 'idle' ? 'OneMind' : stateName}</Text> : null}
          </View>
        </View>
      </SafeAreaView>
    </Modal>
  );
}
