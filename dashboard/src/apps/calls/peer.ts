// SPDX-License-Identifier: Apache-2.0
import type { components } from '@onemind/sdk';

export type Call = components['schemas']['CallView'];

export interface CallMedia {
  id: string;
  peer: RTCPeerConnection;
  local: MediaStream;
  remote: MediaStream;
  answered: boolean;
}

export async function connectMedia(call: Call): Promise<CallMedia> {
  const peer = new RTCPeerConnection({ iceTransportPolicy: 'relay', iceServers: [call.ice] });
  let local: MediaStream | undefined;
  try {
    local = await navigator.mediaDevices.getUserMedia({ audio: true, video: call.mode === 'video' });
    const remote = new MediaStream();
    peer.ontrack = ({ track }) => remote.addTrack(track);
    for (const track of local.getTracks()) peer.addTrack(track, local);
    return { id: call.id, peer, local, remote, answered: false };
  } catch (error) {
    peer.close();
    for (const track of local?.getTracks() ?? []) track.stop();
    throw error;
  }
}

export function closeMedia(media: CallMedia) {
  media.peer.close();
  for (const track of media.local.getTracks()) track.stop();
}

export async function localDescription(peer: RTCPeerConnection, remoteOffer?: string) {
  if (remoteOffer) await peer.setRemoteDescription({ type: 'offer', sdp: remoteOffer });
  await peer.setLocalDescription(remoteOffer ? await peer.createAnswer() : await peer.createOffer());
  if (peer.iceGatheringState !== 'complete') await new Promise<void>((resolve, reject) => {
    const finish = (error?: Error) => {
      window.clearTimeout(timeout);
      peer.removeEventListener('icegatheringstatechange', change);
      if (error) reject(error);
      else resolve();
    };
    const change = () => { if (peer.iceGatheringState === 'complete') finish(); };
    const timeout = window.setTimeout(() => finish(new Error('The local relay did not answer.')), 8_000);
    peer.addEventListener('icegatheringstatechange', change);
    change();
  });
  const sdp = peer.localDescription?.sdp;
  if (!sdp || !/^a=candidate:.* typ relay\b/m.test(sdp)) throw new Error('No media route through the box relay.');
  return sdp;
}
