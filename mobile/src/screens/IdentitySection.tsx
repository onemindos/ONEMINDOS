// SPDX-License-Identifier: Apache-2.0
// Settings → You: who the hub says you are (§12.6 /v1/me) and passkeys on this phone.
import { useState } from 'react';
import { View } from 'react-native';
import { OP } from '../api/client';
import { ApiError } from '../api/types';
import { loadThisPhone, type ThisPhone } from '../lib/install';
import { platformPasskeys } from '../lib/passkeys';
import { creationOptionsFrom, PasskeyError, passkeyMessage, rpIdFor } from '../lib/webauthn';
import { useSignedIn } from '../session';
import { Button, Card, H2, Notice, P, Row, s } from '../ui/bits';

const SESSION_METHOD_LABELS = new Map([
  ['password', 'Password'],
  ['password+totp', 'Password and authenticator'],
  ['passkey', 'Passkey'],
  ['enrolment', 'Enrolment code'],
]);

export function IdentitySection({ phone }: { phone: ThisPhone | undefined }) {
  const { api, me, principal, features, connection, canDecide, refreshIdentity } = useSignedIn();
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ text: string; ok: boolean }>();
  const hubUrl = connection.hubUrl;
  const canRegister = features.has(OP.passkeyRegisterOptions) && principal?.kind === 'person';
  const passkeys = platformPasskeys();

  async function addPasskey() {
    setBusy(true);
    setMsg(undefined);
    try {
      if (!passkeys?.supported()) throw new PasskeyError('not_supported', 'no platform authenticator');
      const opts = await api.passkeyRegisterOptions();
      const webauthn = await passkeys.create(creationOptionsFrom(opts, rpIdFor(hubUrl)));
      // This install's name and id, the same as its sign-in and push, so My devices keeps them together (#715).
      const me = phone ?? (await loadThisPhone());
      const r = await api.passkeyRegister({ credential: webauthn, label: me.name, install_id: me.installId });
      setMsg({ text: `Passkey "${r.label}" added. Approvals from this phone now use it.`, ok: true });
      await refreshIdentity();
    } catch (e) {
      const text =
        e instanceof PasskeyError
          ? passkeyMessage(e, rpIdFor(hubUrl)).replace('Nothing was approved or changed.', 'No passkey was added.')
          : e instanceof ApiError
            ? `The hub refused: ${e.message}`
            : String(e);
      setMsg({ text, ok: false });
    } finally {
      setBusy(false);
    }
  }

  const who = me?.principal.display_name ?? principal?.id;
  const session = me?.session;
  const method = SESSION_METHOD_LABELS.get(session?.auth_method ?? '');
  // The stored auth flag tracks renewal. Only the hub's session says which credential was used.
  const signIn = method ?? (session || connection.auth === 'passkey' ? 'OneMind session' : 'Access token');
  return (
    <>
      <H2>You</H2>
      <Card testID="identity">
        <Row label="You are" value={principal ? `${who} (${principal.role}${principal.kind !== 'person' ? `, ${principal.kind}` : ''})` : 'known to the hub only'} />
        <Row label="Can approve" value={canDecide === 'yes' ? 'yes' : canDecide === 'no' ? 'no' : 'the hub decides when you try'} />
        <Row label="Signed in with" value={signIn} />
        {me && <Row label="Passkeys on your account" value={String(me.passkeys)} />}
        {!features.has(OP.me) && (
          <P muted small>This hub has no "who am I" route yet, so the app learns your role from the hub's answers.</P>
        )}
        {canRegister && (
          <>
            <P muted small>
              A passkey lives in this phone's secure hardware and is unlocked with Face ID, your fingerprint or your screen lock.
              Once you have one, every approval asks for it (decision F-2).
            </P>
            {msg && <Notice tone={msg.ok ? 'ok' : 'bad'} text={msg.text} />}
            <View style={s.wrap}>
              <Button testID="add-passkey" variant="secondary" label={busy ? 'Adding…' : 'Add a passkey on this phone'} disabled={busy} onPress={() => void addPasskey()} />
            </View>
          </>
        )}
      </Card>
    </>
  );
}
