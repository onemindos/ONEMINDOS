// SPDX-License-Identifier: Apache-2.0
import { uuid4, type components, type operations } from '@onemind/sdk';
import { Button, Card, EmptyState, PageHeader } from '@onemind/ui';
import { useEffect, useRef, useState } from 'react';
import { viaSdk } from '../../lib/gateway';
import { usePoll } from '../../lib/hooks';
import { Load } from '../../pages/parts';
import { useBuiltinClient } from '../registry';
import { closeMedia, connectMedia, localDescription, type Call, type CallMedia } from './peer';

type CallsView = components['schemas']['CallsView'];
type Signal = operations['calls.signal']['requestBody']['content']['application/json'];

export function CallsScreen() {
  const api = useBuiltinClient();
  const status = usePoll(() => viaSdk(() => api.call<CallsView>({ method: 'GET', path: '/v1/calls' })), 2_000);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');
  const [media, setMedia] = useState<CallMedia>();
  const mediaRef = useRef<CallMedia | undefined>(undefined);
  const active = useRef(false);

  const signal = (body: Signal) => viaSdk(() => api.call<CallsView>({
    method: 'POST', path: '/v1/calls', body, headers: { 'Idempotency-Key': uuid4() },
  }));
  const close = () => {
    if (mediaRef.current) closeMedia(mediaRef.current);
    mediaRef.current = undefined;
    if (active.current) setMedia(undefined);
  };
  useEffect(() => {
    active.current = true;
    return () => {
      active.current = false;
      if (mediaRef.current) closeMedia(mediaRef.current);
    };
  }, []);

  const call = status.data?.call;
  const answered = call?.answer;
  useEffect(() => {
    if (!media) return;
    const disconnected = () => {
      if (media.peer.connectionState !== 'failed' || mediaRef.current !== media) return;
      closeMedia(media);
      mediaRef.current = undefined;
      setMedia(undefined);
      setNotice('The local relay connection failed. Hang up and try the call again.');
    };
    media.peer.addEventListener('connectionstatechange', disconnected);
    return () => media.peer.removeEventListener('connectionstatechange', disconnected);
  }, [media]);
  useEffect(() => {
    if (busy || !media) return;
    if (call?.id !== media.id) {
      closeMedia(media);
      mediaRef.current = undefined;
      setMedia(undefined);
      setNotice('Call ended.');
      return;
    }
    if (!call.outgoing || !answered || media.answered) return;
    media.answered = true;
    void media.peer.setRemoteDescription({ type: 'answer', sdp: answered }).catch(() => {
      closeMedia(media);
      if (mediaRef.current !== media) return;
      mediaRef.current = undefined;
      setMedia(undefined);
      setNotice('Could not connect the call through the box relay.');
    });
  }, [answered, busy, call, media]);

  async function begin(start: () => Promise<Call | null | undefined>, description: 'offer' | 'answer') {
    if (busy) return;
    setNotice('');
    setBusy(true);
    let current: Call | null | undefined;
    let sent = false;
    try {
      current = await start();
      if (!current) throw new Error('This call is no longer available.');
      if (!active.current) return;
      const connected = await connectMedia(current);
      if (!active.current) {
        closeMedia(connected);
        return;
      }
      mediaRef.current = connected;
      setMedia(connected);
      const sdp = await localDescription(connected.peer, description === 'answer' ? current.offer ?? undefined : undefined);
      if (active.current) {
        await signal({ action: description, id: current.id, sdp });
        sent = true;
      }
    } catch (error) {
      if (active.current) setNotice(error instanceof Error ? error.message : 'Could not connect the call.');
    } finally {
      // A failed negotiation or a screen left while permission was open cannot leave a live device.
      if (current && (!active.current || !sent)) {
        close();
        await signal({ action: 'end', id: current.id }).catch(() => undefined);
      }
      if (active.current) {
        await status.reload();
        if (active.current) setBusy(false);
      }
    }
  }

  async function end(id: string) {
    close();
    setBusy(true);
    try {
      await signal({ action: 'end', id });
      setNotice('Call ended.');
    } catch {
      setNotice('Local media stopped. Could not confirm that the box ended the call.');
    } finally {
      await status.reload();
      if (active.current) setBusy(false);
    }
  }

  const supportsMedia = window.isSecureContext && typeof RTCPeerConnection !== 'undefined' && !!navigator.mediaDevices?.getUserMedia;
  return <div className="dash-stack">
    <PageHeader title="Calls" />
    {notice && <p role="status">{notice}</p>}
    <Load res={status} what="Calls">{(view) => {
      // configured is the box's real check (the relay secret and the app switched on); say why, never offer a dial.
      if (!view.configured) return <EmptyState icon="apps" title="Calls is not available on this box yet">
        The box's call relay is not set up, or Calls is switched off. The relay's secret is made when the box starts: restart the box, then check that the Calls relay is running under System, Services.
      </EmptyState>;
      if (!supportsMedia) return <EmptyState icon="apps" title="Calls needs a secure browser connection">
        Open the dashboard over HTTPS in a browser with camera and microphone support.
      </EmptyState>;
      if (!view.call) return view.people.length ? <div className="dash-stack">
        {view.people.map(person => <Card key={person.id} title={person.name}>
          <div className="dash-row">
            <Button disabled={busy || !!status.error} onClick={() => void begin(async () => (await signal({ action: 'dial', to: person.id, mode: 'voice' })).call, 'offer')}>Voice call</Button>
            <Button disabled={busy || !!status.error} onClick={() => void begin(async () => (await signal({ action: 'dial', to: person.id, mode: 'video' })).call, 'offer')}>Video call</Button>
          </div>
        </Card>)}
      </div> : <EmptyState icon="apps" title="No people available for calls">Invite another adult to this box.</EmptyState>;
      const selected = view.call;
      const incoming = !selected.outgoing && !selected.answer;
      return <Card title={selected.peer.name}>
        {media && (selected.mode === 'video'
          ? <video autoPlay playsInline controls aria-label="Call video" ref={node => { if (node) node.srcObject = media.remote; }} />
          : <audio autoPlay controls aria-label="Call audio" ref={node => { if (node) node.srcObject = media.remote; }} />)}
        <p role="status">{incoming ? 'Incoming call' : selected.answer ? 'Call accepted' : 'Waiting for an answer'}</p>
        {incoming && <Button disabled={busy || !!status.error} onClick={() => void begin(async () => selected, 'answer')}>
          {selected.mode === 'video' ? 'Join video call' : 'Join voice call'}
        </Button>}
        <Button disabled={busy} onClick={() => void end(selected.id)}>{incoming ? 'Decline' : 'Hang up'}</Button>
      </Card>;
    }}</Load>
  </div>;
}
