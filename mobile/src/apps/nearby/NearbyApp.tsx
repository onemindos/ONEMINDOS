// SPDX-License-Identifier: Apache-2.0
import { useFocusEffect } from '@react-navigation/native';
import type { components, operations } from '@onemind/sdk';
import { useCallback, useRef, useState } from 'react';
import { TextInput } from 'react-native';
import { sdkOf } from '../../api/client';
import { uuidv4 } from '../../lib/uuid';
import { useSignedIn } from '../../session';
import { Button, Card, H2, Loading, Notice, P } from '../../ui/bits';
import { radius, space as spacing, useTheme } from '../../ui/theme';

type NearbyView = components['schemas']['NearbyView'];
type Change = operations['nearby.change']['requestBody']['content']['application/json'];

export function NearbyApp() {
  const { api, principal } = useSignedIn();
  const sdk = sdkOf(api);
  const theme = useTheme();
  const [data, setData] = useState<NearbyView | null>();
  const [busy, setBusy] = useState(false);
  const previous = useRef<{ body: string; key: string } | undefined>(undefined);
  const [error, setError] = useState('');
  const [path, setPath] = useState('');
  const [space, setSpace] = useState<'home' | 'shared'>('home');
  const [recipient, setRecipient] = useState('');
  const root = space === 'home' && principal ? `home:${principal.id}` : 'shared';

  const load = useCallback(() => sdk?.call<NearbyView>({ method: 'GET', path: '/v1/nearby-share' }), [sdk]);
  useFocusEffect(useCallback(() => {
    let here = true;
    void load()?.then(view => { if (here) setData(view); }, () => { if (here) setData(null); });
    return () => { here = false; };
  }, [load]));

  const refresh = () => void load()?.then(setData, () => setData(null));
  async function send(body: Change) {
    if (busy || !sdk) return;
    setBusy(true);
    setError('');
    try {
      const signature = JSON.stringify(body);
      if (previous.current?.body !== signature) previous.current = { body: signature, key: uuidv4() };
      const view = await sdk.call<NearbyView>({
        method: 'POST', path: '/v1/nearby-share', body, headers: { 'Idempotency-Key': previous.current.key },
      });
      previous.current = undefined;
      setData(view);
      if (body.action === 'offer') setPath('');
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not update the file offer.');
    } finally {
      setBusy(false);
    }
  }

  if (!sdk || data === null) return <>
    <P>Could not open Nearby Share. Connect to your box over LAN or mesh.</P>
    <Button label="Retry" onPress={refresh} />
  </>;
  if (data === undefined) return <Loading what="file offers" />;

  return <>
    <Card>
      <H2>Offer a file</H2>
      <P>Choose a file already in Files. Offers expire after 10 minutes.</P>
      {data.people.map(person => <Button key={person.id}
        label={person.same_account ? 'Another sign-in on my account' : person.name}
        variant={recipient === person.id ? 'primary' : 'secondary'} onPress={() => setRecipient(person.id)} />)}
      <Button variant="secondary" label={space === 'home' ? 'Files Home · Switch to Shared' : 'Shared · Switch to Files Home'}
        onPress={() => setSpace(space === 'home' ? 'shared' : 'home')} />
      <TextInput accessibilityLabel="File path" placeholder="File path" placeholderTextColor={theme.muted} value={path}
        style={{ color: theme.text, borderColor: theme.border, borderWidth: 1,
          borderRadius: radius, minHeight: 44, paddingHorizontal: spacing.md }}
        maxLength={4096} autoCapitalize="none" onChangeText={setPath} />
      <Button label="Offer file" disabled={busy || !recipient || !path || (space === 'home' && !principal)}
        onPress={() => void send({ action: 'offer', to: recipient, root, path })} />
    </Card>
    <H2>File offers</H2>
    {error && <Notice text={error} tone="warn" />}
    <Button label="Refresh file offers" variant="secondary" disabled={busy} onPress={refresh} />
    {!data.offers.length && <P muted>No file offers for this sign-in.</P>}
    {data.offers.map(offer => <Card key={offer.id}>
      <P>{offer.name}</P>
      <P muted>{offer.incoming ? 'From' : 'To'} {offer.peer} · {offer.size.toLocaleString()} bytes</P>
      {offer.state === 'offered' ? offer.incoming ? <>
        <Button label="Accept and save" disabled={busy} onPress={() => void send({ action: 'accept', id: offer.id })} />
        <Button label="Decline" disabled={busy} variant="secondary" onPress={() => void send({ action: 'decline', id: offer.id })} />
      </> : <Button label="Withdraw" disabled={busy} variant="secondary" onPress={() => void send({ action: 'withdraw', id: offer.id })} />
        : <P>{offer.saved_path ? `In Files Home at ${offer.saved_path}` : offer.state}</P>}
    </Card>)}
  </>;
}
