// SPDX-License-Identifier: Apache-2.0
import { uuid4, type components, type operations } from '@onemind/sdk';
import { Button, Card, PageHeader } from '@onemind/ui';
import { useRef, useState, type FormEvent } from 'react';
import { useBuiltinClient } from '../registry';
import { viaSdk } from '../../lib/gateway';
import { usePoll } from '../../lib/hooks';
import { Load } from '../../pages/parts';
import { useSignedIn } from '../../session';

type Chat = components['schemas']['Chat'];
type Command = operations['messages.chat.submit']['requestBody']['content']['application/json'];
type Receipt = components['schemas']['ChatReceipt'];

export function Messages() {
  const { person } = useSignedIn();
  return <PersonMessages key={person} />;
}

function PersonMessages() {
  const [room, setRoom] = useState('');
  const [before, setBefore] = useState('');
  return <MessagesView key={JSON.stringify([room, before])} room={room} before={before}
    setRoom={setRoom} setBefore={setBefore} />;
}

function MessagesView({ room, before, setRoom, setBefore }: {
  room: string; before: string; setRoom: (room: string) => void; setBefore: (before: string) => void;
}) {
  const client = useBuiltinClient();
  const [pending, setPending] = useState(false);
  const attempt = useRef<{ body: string; key: string } | null>(null);
  const [error, setError] = useState('');
  const conversation = usePoll(() => {
    const query = new URLSearchParams();
    if (room) query.set('room', room);
    if (before) query.set('before', before);
    return viaSdk(() => client.call<Chat>({ method: 'GET', path: '/v1/messages/chat?' + query }));
  }, before ? 0 : 5000);

  async function submit(body: Command) {
    setError('');
    const encoded = JSON.stringify(body);
    const key = attempt.current?.body === encoded ? attempt.current.key : uuid4();
    attempt.current = { body: encoded, key };
    setPending(true);
    try {
      const receipt = await viaSdk(() => client.call<Receipt>({
        method: 'POST', path: '/v1/messages/chat', body, headers: { 'Idempotency-Key': key },
      }));
      // Read the latest rooms after joining so its membership is reflected in the directory.
      attempt.current = null;
      setBefore('');
      void conversation.reload();
      return receipt;
    } catch {
      setError('The box could not complete the Messages request.');
      return null;
    } finally {
      setPending(false);
    }
  }

  async function newRoom(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    const invite = String(data.get('invite')).split(/\s+/).filter(Boolean);
    if (await submit({ action: 'create', name: String(data.get('name')), invite })) form.reset();
  }

  async function send(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    if (await submit({ action: 'send', room_id: room, text: String(new FormData(form).get('text')) })) form.reset();
  }

  return <div className="dash-stack">
    <PageHeader title="Messages" />
    {error && <p role="alert">{error}</p>}
    <Load res={conversation} what="Messages">{(chat) => {
      if (chat.state === 'not_set_up') return <p>Messages is not set up on this box yet.</p>;
      if (chat.state === 'activation_required') return <Button disabled={pending}
        onClick={() => void submit({ action: 'activate' })}>Activate Messages</Button>;
      if (room) return <>
        <div><Button onClick={() => { setRoom(''); setBefore(''); }}>All conversations</Button></div>
        {chat.older && <div><Button onClick={() => setBefore(chat.older ?? '')}>Older messages</Button></div>}
        {before && <div><Button onClick={() => setBefore('')}>Latest messages</Button></div>}
        {!chat.messages?.length && <p>No messages here yet.</p>}
        {chat.messages?.map((message) => <Card key={message.id}>
          <small>{message.sender === chat.address ? 'You' : message.sender}</small>
          <p style={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>{message.text}</p>
        </Card>)}
        <form onSubmit={(event) => void send(event)} className="dash-stack">
          <label>Message<textarea className="om-input" name="text" required maxLength={4000} /></label>
          <div><Button type="submit" disabled={pending}>Send</Button></div>
        </form>
      </>;
      return <>
        <p>Share your Messages address to receive invitations.</p>
        <p style={{ overflowWrap: 'anywhere' }}>{chat.address}</p>
        {!chat.rooms?.length && <p>No conversations yet.</p>}
        {chat.rooms?.map((item) => <Card key={item.id}>
          <p>{item.name}</p>
          {item.invited ? <Button disabled={pending} onClick={() => void submit({ action: 'join', room_id: item.id })}>
            Accept invitation
          </Button> : <Button onClick={() => setRoom(item.id)}>Open conversation</Button>}
        </Card>)}
        <form onSubmit={(event) => void newRoom(event)} className="dash-stack">
          <label>Conversation name<input className="om-input" name="name" required maxLength={80} /></label>
          <label>Invite addresses, separated by spaces<input className="om-input" name="invite" required /></label>
          <div><Button type="submit" disabled={pending}>Create private conversation</Button></div>
        </form>
      </>;
    }}</Load>
  </div>;
}
