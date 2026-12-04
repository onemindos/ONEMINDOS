// SPDX-License-Identifier: Apache-2.0
// Settings > Lock OneMind (issue #704).
import { useState } from 'react';
import { View } from 'react-native';
import { Button, Card, H2, Notice, P, Row, s } from '../ui/bits';
import { authenticate } from './auth';
import { useDeepGate } from './deepAction';
import { RELOCK_MS, useLock } from './LockProvider';

export function LockSection() {
  const { available, enabled, setEnabled } = useLock();
  const { allowPin, setAllowPin } = useDeepGate();
  const [msg, setMsg] = useState<string>();
  const [pinMsg, setPinMsg] = useState<string>();
  const toggle = async () => {
    setMsg(undefined);
    if (!(await setEnabled(!enabled))) setMsg('Not changed: unlock was cancelled or failed.');
  };
  const togglePin = async () => {
    setPinMsg(undefined);
    // Changing this weakens the check, so it is itself behind an unlock.
    if (!(await authenticate(allowPin ? 'Unlock to require a fingerprint or face again' : 'Unlock to allow the phone PIN for deeper actions', 'deep-pin'))) {
      setPinMsg('Not changed: unlock was cancelled or failed.');
      return;
    }
    await setAllowPin(!allowPin).catch(() => setPinMsg('Could not save this choice. It stays as it was.'));
  };
  return (
    <>
      <H2>Lock OneMind</H2>
      <Card testID="lock-section">
        <Row label="Lock" value={enabled ? 'on' : 'off'} />
        <P muted small>
          {`With the lock on, OneMind asks for your face, fingerprint or phone PIN when it opens and after ${RELOCK_MS / 1000} s in the background. Photo backup and alerts keep working while it is locked.`}
        </P>
        {available === false && <Notice tone="warn" text="Set up a screen lock or fingerprint on this phone first." />}
        {msg && <Notice tone="warn" text={msg} />}
        <View style={s.wrap}>
          <Button
            testID="lock-toggle"
            variant="secondary"
            label={enabled ? 'Turn lock off' : 'Turn lock on'}
            disabled={!enabled && !available}
            onPress={() => void toggle()}
          />
        </View>
      </Card>
      <Card testID="deep-actions-section">
        <P>Deeper actions</P>
        <P muted small>
          Approving a request, letting agents work again, showing or replacing a Vault secret, adding a device to your network and any physical action each ask for a fresh fingerprint or face check, every time. Stopping never asks, so Stop is always one hold away.
        </P>
        <Row label="Phone PIN instead of fingerprint or face" value={allowPin ? 'allowed' : 'not allowed'} />
        <P muted small>Off by default. Turn it on only if this phone has no fingerprint or face unlock; physical actions are safest with it off.</P>
        {pinMsg && <Notice tone="warn" text={pinMsg} />}
        <View style={s.wrap}>
          <Button testID="deep-pin-toggle" variant="secondary" label={allowPin ? 'Require fingerprint or face' : 'Allow the phone PIN'} onPress={() => void togglePin()} />
        </View>
      </Card>
    </>
  );
}
