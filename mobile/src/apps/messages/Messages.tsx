// SPDX-License-Identifier: Apache-2.0
import { useFocusEffect } from '@react-navigation/native';
import { useCallback, useRef, useState } from 'react';
import { TextInput } from 'react-native';
import { useSignedIn } from '../../session';
import type { MessagesChat, MessagesCommand } from '../../api/client';
import { uuidv4 } from '../../lib/uuid';
import { Button, Card, Loading, P } from '../../ui/bits';
import { useTheme } from '../../ui/theme';

export function Messages() {
  const { label, principal } = useSignedIn();
  return <PersonMessages key={JSON.stringify([label, principal?.id])} />;
}

function PersonMessages() {
  const [room, setRoom] = useState('');
  const [before, setBefore] = useState('');
  return <ChatView key={JSON.stringify([room, before])} room={room} before={before} setRoom={setRoom} setBefore={setBefore} />;
}

function ChatView({ room, before, setRoom, setBefore }: {
  room: string; before: string; setRoom: (value: string) => void; setBefore: (value: string) => void;
}) {
  const { api } = useSignedIn();
  const theme = useTheme();
  const [chat, setChat] = useState<MessagesChat | null>();
  const [pending, setPending] = useState(false);
  const attempt = useRef<{ body: string; key: string } | null>(null);
  const [reload, retry] = useState(0);
  const [error, setError] = useState('');
  const [name, setName] = useState('');
  const [invite, setInvite] = useState('');
  const [text, setText] = useState('');
  useFocusEffect(useCallback(() => {
    let focused = true;
    let inFlight = false;
    const refresh = () => {
      if (inFlight) return;
      inFlight = true;
      void Promise.resolve(api.messagesChat?.(room, before)).then(
        (value) => { if (focused) setChat(value ?? null); },
        () => { if (focused) setChat(null); },
      ).finally(() => { inFlight = false; });
    };
    refresh();
    const timer = before ? undefined : setInterval(refresh, 5000);
    return () => { focused = false; clearInterval(timer); };
  }, [api, room, before, reload]));

  async function submit(body: MessagesCommand) {
    if (!api.submitMessagesChat) return false;
    const encoded = JSON.stringify(body);
    const key = attempt.current?.body === encoded ? attempt.current.key : uuidv4();
    attempt.current = { body: encoded, key };
    setPending(true);
    setError('');
    try {
      await api.submitMessagesChat(body, key);
      attempt.current = null;
      setBefore('');
      retry((n) => n + 1);
      return true;
    } catch {
      setError('The box could not complete the Messages request.');
      return false;
    } finally {
      setPending(false);
    }
  }

  const inputStyle = { color: theme.text, borderColor: theme.border, borderWidth: 1, padding: 12 };
  if (chat === undefined) return <Loading what="Messages" />;
  if (!chat) return <><P>Could not read Messages from this box.</P><Button label="Retry" onPress={() => retry(reload + 1)} /></>;
  if (chat.state === 'not_set_up') return <P>Messages is not set up on this box yet.</P>;
  return <>
    {error ? <P>{error}</P> : null}
    {chat.state === 'activation_required' ? <Button disabled={pending} label="Activate Messages"
      onPress={() => void submit({ action: 'activate' })} /> : room ? <>
      <Button label="All conversations" onPress={() => { setRoom(''); setBefore(''); }} />
      {chat.older ? <Button label="Older messages" onPress={() => setBefore(chat.older ?? '')} /> : null}
      {before ? <Button label="Latest messages" onPress={() => setBefore('')} /> : null}
      {chat.messages?.map((message) => <Card key={message.id}>
        <P small muted>{message.sender === chat.address ? 'You' : message.sender}</P>
        <P>{message.text}</P>
      </Card>)}
      <TextInput accessibilityLabel="Message" style={inputStyle} value={text} onChangeText={setText} multiline maxLength={4000} />
      <Button label="Send" disabled={pending || !text.trim()} onPress={() => void submit({
        action: 'send', room_id: room, text,
      }).then((ok) => { if (ok) setText(''); })} />
    </> : <>
      <P>Share your Messages address to receive invitations.</P>
      <P>{chat.address}</P>
      {chat.rooms?.map((item) => <Card key={item.id}>
        <P>{item.name}</P>
        <Button label={item.invited ? 'Accept invitation' : 'Open conversation'} disabled={pending} onPress={() => {
          if (item.invited) void submit({ action: 'join', room_id: item.id });
          else setRoom(item.id);
        }} />
      </Card>)}
      <P>Conversation name</P>
      <TextInput accessibilityLabel="Conversation name" style={inputStyle} value={name} onChangeText={setName} maxLength={80} />
      <P>Invite addresses, separated by spaces</P>
      <TextInput accessibilityLabel="Invite addresses" style={inputStyle} value={invite} onChangeText={setInvite}
        autoCapitalize="none" autoCorrect={false} />
      <Button label="Create private conversation" disabled={pending || !name.trim() || !invite.trim()}
        onPress={() => void submit({ action: 'create', name, invite: invite.trim().split(/\s+/) })
          .then((ok) => { if (ok) { setName(''); setInvite(''); } })} />
    </>}
  </>;
}
