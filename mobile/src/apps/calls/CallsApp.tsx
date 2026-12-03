// SPDX-License-Identifier: Apache-2.0
import { Linking } from 'react-native';
import { useState } from 'react';
import { useSignedIn } from '../../session';
import { Button, P } from '../../ui/bits';

export function CallsApp() {
  const { connection } = useSignedIn();
  const [failed, setFailed] = useState(false);
  return <>
    <P>Sign in to this box in a secure browser to make a voice or video call.</P>
    <Button label="Open Calls in browser" onPress={() => {
      setFailed(false);
      void Linking.openURL(new URL('/apps/calls/live', connection.hubUrl).toString()).catch(() => setFailed(true));
    }} />
    {failed && <P>Could not open your box in the browser.</P>}
  </>;
}
