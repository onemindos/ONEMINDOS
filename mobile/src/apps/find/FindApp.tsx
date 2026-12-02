// SPDX-License-Identifier: Apache-2.0
import { useIsFocused } from '@react-navigation/native';
import type { components } from '@onemind/sdk';
import { useAudioPlayer } from 'expo-audio';
import { useCallback, useEffect, useRef, useState } from 'react';
import { AppState, View } from 'react-native';
import { sdkOf } from '../../api/client';
import { currentPosition, requestLocationPermission } from '../../device/location';
import { uuidv4 } from '../../lib/uuid';
import { useIsLocked } from '../../lock/LockProvider';
import { useSignedIn } from '../../session';
import { EmptyState } from '../../ui/atlas';
import { Button, Card, H2, Loading, P } from '../../ui/bits';

type FindView = components['schemas']['FindView'];
type FindUpdate = components['schemas']['FindUpdate'];
type FindConsent = components['schemas']['FindConsent'];
type Action = components['schemas']['Action'];
const RING_POLL_MS = 10_000;
// An original, bundled three-note chime. Playback never fetches a remote asset.
const chime = require('./chime.wav');

function displayTime(at: string | null) {
  return at ? new Date(at).toLocaleString() : 'Unknown';
}

export function FindApp() {
  const sdk = sdkOf(useSignedIn().api);
  const focused = useIsFocused();
  const locked = useIsLocked();
  const [active, setActive] = useState(AppState.currentState === 'active');
  const [data, setData] = useState<FindView | null>();
  const [notice, setNotice] = useState<string>();
  const [busy, setBusy] = useState(false);
  const player = useAudioPlayer(chime);

  const mounted = useRef(false);
  const canUseScreen = useRef(false);
  canUseScreen.current = focused && !locked;
  const canAct = () => mounted.current && canUseScreen.current && AppState.currentState === 'active';
  const operating = useRef(false);
  const readVersion = useRef(0);

  useEffect(() => {
    mounted.current = true;
    const state = AppState.addEventListener('change', (next) => setActive(next === 'active'));
    return () => {
      state.remove();
      mounted.current = false;
    };
  }, []);

  const refresh = useCallback(async (afterChange = false) => {
    if (!sdk || (operating.current && !afterChange) || AppState.currentState !== 'active') return;
    const version = ++readVersion.current;
    try {
      const view = await sdk.call<FindView>({ method: 'GET', path: '/v1/find' });
      if (readVersion.current === version) setData(view);
    } catch {
      if (readVersion.current === version) setData(null);
    }
  }, [sdk]);

  useEffect(() => {
    if (!sdk || !active || !focused || locked) return;
    void refresh();
    const poll = setInterval(() => void refresh(), RING_POLL_MS);
    return () => {
      clearInterval(poll);
      readVersion.current++;
    };
  }, [active, focused, locked, refresh, sdk]);

  async function act(change: () => Promise<string | undefined>, failure: string) {
    if (operating.current || !canAct()) return;
    operating.current = true;
    readVersion.current++;
    setBusy(true);
    setNotice(undefined);
    try {
      const message = await change();
      if (mounted.current) setNotice(message);
    } catch {
      if (mounted.current) setNotice(failure);
    } finally {
      if (canAct()) await refresh(true);
      operating.current = false;
      if (mounted.current) setBusy(false);
    }
  }

  if (!sdk) return <P>Find is unavailable on this box.</P>;
  if (!active || locked || !focused) return null;
  if (data === undefined) return <Loading what="devices" />;
  if (data === null) return <>
    <P>Could not reach Find on this box.</P>
    <Button label="Retry" onPress={() => void refresh()} />
  </>;

  const { current, devices } = data;
  const ringId = current?.ring_id;
  const updateDevice = (body: FindUpdate) => sdk.call<FindConsent>({
    method: 'PUT', path: '/v1/find/device', body, headers: { 'Idempotency-Key': uuidv4() },
  });
  return <>
    <Card>
      <H2>This phone</H2>
      {current ? <>
        <P>Share a position when you choose. Turning off location sharing removes the saved position from this box.</P>
        <Button label={current.location_enabled ? 'Turn off location sharing' : 'Allow location sharing'}
          variant="secondary" disabled={busy}
          onPress={() => void act(async () => {
            await updateDevice({ location_enabled: !current.location_enabled });
            return current.location_enabled ? 'Shared location cleared.' : 'Location sharing is allowed on this phone.';
          }, 'Could not change location sharing on this box.')} />
        {current.location_enabled && <Button label="Share current location" disabled={busy}
          onPress={() => void act(async () => {
            const grant = await requestLocationPermission();
            if (grant !== 'Allowed') return 'Allow location in phone settings before sharing.';
            if (!canAct()) return undefined;
            const { latitude, longitude } = await currentPosition();
            if (!canAct()) return undefined;
            await updateDevice({ latitude, longitude });
            return 'This phone shared its location with the box.';
          }, 'Could not share this phone’s location.')} />}
        <P muted>Open Find on this phone to see ring requests.</P>
        <Button label={current.ring_enabled ? 'Turn off ring requests' : 'Allow ring requests'}
          variant="secondary" disabled={busy}
          onPress={() => void act(async () => {
            await updateDevice({ ring_enabled: !current.ring_enabled });
            return current.ring_enabled ? 'Ring requests are off.' : 'Ring requests are allowed on this phone.';
          }, 'Could not change ring requests on this box.')} />
        {current.ring_enabled && current.ring_pending && ringId && <View accessibilityLiveRegion="polite">
          <P>This phone received a ring request.</P>
          <Button label="Play requested sound" disabled={busy}
            onPress={() => void act(async () => {
              if (!player.isLoaded) return 'The sound is loading. Try again.';
              await player.seekTo(0);
              if (!canAct()) return undefined;
              await updateDevice({ acknowledge_ring: ringId });
              if (!canAct()) return undefined;
              player.play();
              return 'Ring request acknowledged.';
            }, 'Could not play this request. Refresh Find and try again.')} />
        </View>}
      </> : <P>Sign in with a paired phone to share its location or receive ring requests.</P>}
      {notice && <View accessibilityLiveRegion="polite"><P>{notice}</P></View>}
    </Card>
    <H2>Devices</H2>
    {devices.length === 0 && <EmptyState title="No devices available to this account" hint="Pair a phone or laptop from Settings to see it here." />}
    {devices.map((device) => <Card key={device.id}>
      <P>{device.label}{device.current ? ' (this phone)' : ''}</P>
      <P muted small>Last seen {displayTime(device.last_seen_at)}</P>
      {device.ring_available && !device.current && <Button label={`Request sound on ${device.label}`} disabled={busy}
        variant="secondary" onPress={() => void act(async () => {
          await sdk.call<Action>({
            method: 'POST', path: `/v1/find/devices/${encodeURIComponent(device.id)}/ring`,
            headers: { 'Idempotency-Key': uuidv4() },
          });
          return 'Sound request submitted. Review it in Approvals.';
        }, 'Could not request a sound on this device.')} />}
      {device.location && <>
        <P muted small>Location shared {displayTime(device.location.recorded_at)}</P>
        <P>{device.location.latitude.toFixed(5)}, {device.location.longitude.toFixed(5)}</P>
      </>}
    </Card>)}
  </>;
}
