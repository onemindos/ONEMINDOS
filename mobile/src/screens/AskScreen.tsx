// SPDX-License-Identifier: Apache-2.0
// The Ask tab (E5): chat with Legacy, answered on the box. The answer streams in with the panels and records it used.
// Push-to-talk turns speech into text on the box and puts it in the field to check before sending. A request Legacy
// raises only goes to Needs you: nothing on this screen changes the box.
import { useNavigation, useRoute, type RouteProp } from '@react-navigation/native';
import { useEffect, useRef, useState } from 'react';
import { Pressable, ScrollView, Text, TextInput, View } from 'react-native';
import { OP } from '../api/client';
import type { ChatMessage } from '../ask/legacy';
import { useLegacyChat } from '../ask/useLegacyChat';
import { CommandSheet } from '../ask/CommandSheet';
import { DictationKey } from '../dictation/DictationKey';
import { useVoice } from '../ask/useVoice';
import type { TabParams } from '../nav';
import { useSignedIn } from '../session';
import { TalkView } from '../talk/TalkView';
import { Badge, Button, Card, H1, Notice, P, Screen, s } from '../ui/bits';
import { font, space, useTheme } from '../ui/theme';

function Bubble({ m, onOpen }: { m: ChatMessage; onOpen: (id: string) => void }) {
  const t = useTheme();
  const mine = m.role === 'you';
  return (
    <View testID={`ask-${m.role}`} style={{ alignSelf: mine ? 'flex-end' : 'flex-start', maxWidth: '92%', backgroundColor: mine ? t.accentSoft : t.card, borderColor: t.border, borderWidth: 1, borderRadius: 14, padding: space.md, gap: space.sm }}>
      <Text style={{ color: t.muted, fontSize: font.sm }}>{mine ? 'You' : 'Legacy'}</Text>
      {m.text ? <Text selectable style={{ color: t.text, fontSize: font.md }}>{m.text}</Text> : m.streaming ? <Text style={{ color: t.muted }}>Legacy is thinking…</Text> : null}
      {m.sources.length ? (
        <View style={s.wrap} testID="ask-sources">
          <P muted small>Used:</P>
          {m.sources.map((x) => <Badge key={x} label={x} tone="info" />)}
        </View>
      ) : null}
      {m.approvals.map((a) => (
        <Button key={a.actionId} testID={`ask-approval-${a.actionId}`} variant="secondary" label="Sent to Needs you: review it" onPress={() => onOpen(a.actionId)} />
      ))}
      {m.carriedRecap ? <Notice text="Continued from your earlier conversation. Legacy kept a short recap, and nothing was lost." tone="info" /> : null}
      {m.error ? <Notice text={m.error} tone="warn" /> : null}
    </View>
  );
}

export function AskScreen() {
  const t = useTheme();
  const nav = useNavigation();
  const { api, features } = useSignedIn();
  const offered = features.has(OP.legacyTurn) && !!api.legacyTurn;
  const [briefing, setBriefing] = useState('');
  const [text, setText] = useState('');
  const [sheet, setSheet] = useState(false);
  const [talking, setTalking] = useState(false);
  const chat = useLegacyChat();
  const { messages, busy, notSetUp } = chat;
  // A hold on the OneMind disc lands here with a fresh `talk` stamp: open the talk view once per stamp.
  const talkStamp = useRoute<RouteProp<TabParams, 'Ask'>>().params?.talk;
  const seenTalk = useRef<number | undefined>(undefined);
  const voice = useVoice((words) => setText((old) => (old ? `${old} ${words}` : words)));

  useEffect(() => {
    let current = true;
    if (offered && api.legacyBriefing) void api.legacyBriefing().then((b) => { if (current) setBriefing(b.text); }, () => undefined);
    return () => { current = false; };
  }, [api, offered]);

  useEffect(() => {
    if (talkStamp !== undefined && talkStamp !== seenTalk.current && offered) {
      seenTalk.current = talkStamp;
      setTalking(true);
    }
  }, [talkStamp, offered]);

  async function send() {
    const prompt = text.trim();
    if (!prompt || busy) return;
    setText('');
    await chat.send(prompt, false);
  }

  const openApproval = (id: string) => nav.navigate('Tabs', { screen: 'Approvals', params: { id, reviewKey: Date.now() } } as never);

  return (
    <>
      <Screen testID="ask">
        <View style={s.row}>
          <H1>Ask</H1>
          {features.has(OP.search) ? <Button testID="ask-search" variant="secondary" label="Search" onPress={() => setSheet(true)} /> : null}
        </View>
        <CommandSheet visible={sheet} onClose={() => setSheet(false)} />
        <Button testID="open-brief" label="Your brief and moments" variant="secondary" onPress={() => nav.navigate('Brief' as never)} />
        {!offered ? (
          <Card>
            <P>This box does not offer Legacy chat yet.</P>
            <P muted>Ask on your box's dashboard. Anything that needs a decision still arrives under Needs you.</P>
          </Card>
        ) : (
          <>
            {notSetUp ? <Notice text={notSetUp} tone="warn" /> : null}
            {briefing ? <Card testID="ask-briefing"><P>{briefing}</P></Card> : null}
            {messages.length === 0 && !notSetUp ? <P muted>Ask Legacy about your box: what needs you, what ran overnight, where something is. Answers are written on the box.</P> : null}
            <ScrollView contentContainerStyle={{ gap: space.md }}>
              {messages.map((m) => <Bubble key={m.id} m={m} onOpen={openApproval} />)}
            </ScrollView>
            <TextInput
              testID="ask-input" accessibilityLabel="Ask Legacy" value={text} onChangeText={setText} multiline maxLength={3000}
              placeholder="Ask or open anything…" placeholderTextColor={t.muted}
              style={{ borderWidth: 1, borderColor: t.borderStrong, borderRadius: 12, color: t.text, padding: space.md, minHeight: 48, fontSize: font.md }}
            />
            <View style={s.row}>
              <Button testID="ask-open-talk" variant="secondary" label="Talk to Legacy" onPress={() => setTalking(true)} />
              <Button testID="ask-send" label={busy ? 'Answering…' : 'Send'} onPress={() => void send()} disabled={busy || !text.trim()} />
              <Pressable
                testID="ask-talk" accessibilityRole="button" accessibilityLabel="Hold to talk"
                accessibilityState={{ disabled: voice.state !== 'idle' && voice.state !== 'recording' }}
                disabled={voice.state !== 'idle' && voice.state !== 'recording'}
                onPressIn={() => void voice.begin()} onPressOut={() => void voice.end()}
                style={{ minHeight: 48, minWidth: 48, paddingHorizontal: space.lg, borderRadius: 12, borderWidth: 1, borderColor: t.borderStrong, backgroundColor: voice.state === 'recording' ? t.danger : t.card, alignItems: 'center', justifyContent: 'center', opacity: voice.state === 'unavailable' || voice.state === 'checking' ? 0.55 : 1 }}
              >
                <Text style={{ color: voice.state === 'recording' ? t.dangerText : t.text, fontWeight: font.semibold }}>
                  {voice.state === 'recording' ? 'Release to send' : voice.state === 'working' ? 'Listening…' : 'Hold to talk'}
                </Text>
              </Pressable>
            </View>
            {talking ? <TalkView chat={chat} onClose={() => setTalking(false)} onOpenApproval={openApproval} /> : null}
            {voice.state === 'unavailable' ? <P muted small>Speech is not set up on this box, so talking is off. Type your question.</P> : null}
            {voice.message ? <Notice text={voice.message} tone="warn" /> : null}
            {voice.state !== 'unavailable' ? <P muted small>Spoken questions are turned into words on your box and kept as a voice note under Notes.</P> : null}
          </>
        )}
        <DictationKey />
      </Screen>
    </>
  );
}
