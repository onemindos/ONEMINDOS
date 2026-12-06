// SPDX-License-Identifier: Apache-2.0
import { afterEach, expect, it, vi } from 'vitest';
import { closeMedia, connectMedia, localDescription, type Call } from './peer';

const sdp = 'v=0\r\na=candidate:1 1 udp 10 192.0.2.1 49160 typ relay\r\n';
const call: Call = {
  id: 'current-call', mode: 'voice', outgoing: false,
  peer: { id: 'other-person', name: 'Other person' },
  ice: { urls: ['turn:relay.example.test:3479?transport=udp'], username: 'test', credential: 'sample' },
  offer: sdp, answer: null,
};

afterEach(() => vi.unstubAllGlobals());

it('uses only the configured local relay and releases all requested devices', async () => {
  const stop = vi.fn();
  const peer = { addTrack: vi.fn(), close: vi.fn() };
  const rtc = vi.fn(function () { return peer; });
  const getUserMedia = vi.fn(async () => ({ getTracks: () => [{ stop }] }));
  vi.stubGlobal('navigator', { mediaDevices: { getUserMedia } });
  vi.stubGlobal('MediaStream', class {});
  vi.stubGlobal('RTCPeerConnection', rtc);

  const media = await connectMedia(call);
  expect(rtc).toHaveBeenCalledWith({ iceTransportPolicy: 'relay', iceServers: [call.ice] });
  expect(getUserMedia).toHaveBeenCalledWith({ audio: true, video: false });
  closeMedia(media);
  expect(peer.close).toHaveBeenCalledOnce();
  expect(stop).toHaveBeenCalledOnce();
});

it('answers the received SDP and refuses a non-relay route', async () => {
  const initial = { type: 'answer', sdp };
  const peer = {
    iceGatheringState: 'complete',
    localDescription: initial,
    setRemoteDescription: vi.fn(),
    createAnswer: vi.fn(async () => initial),
    setLocalDescription: vi.fn(),
  };
  const connection = peer as unknown as RTCPeerConnection;
  await expect(localDescription(connection, sdp)).resolves.toBe(sdp);
  expect(peer.setRemoteDescription).toHaveBeenCalledWith({ type: 'offer', sdp });
  expect(peer.setLocalDescription).toHaveBeenCalledWith(initial);
  peer.localDescription = { type: 'answer', sdp: sdp.replace('typ relay', 'typ host') };
  await expect(localDescription(connection, sdp)).rejects.toThrow('No media route through the box relay.');
});
