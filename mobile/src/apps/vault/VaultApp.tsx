// SPDX-License-Identifier: Apache-2.0
// Vault (G6d): the owner's sealed credentials. The phone lists NAMES and versions only. The box never returns a
// value and this screen never shows one. Adding or rotating seals the typed value on this phone to the box's key
// (as the install secrets form does) and files a request an owner approves in Needs you. The typed value is
// cleared the moment it is sealed.
import { useState } from 'react';
import { Text, TextInput, View } from 'react-native';
import { OP } from '../../api/client';
import { arr, obj, str, useHubRead } from '../../lib/hubRead';
import { requestError } from '../../lib/manage';
import { sealValues } from '../../lib/seal';
import { uuidv4 } from '../../lib/uuid';
import { useSignedIn } from '../../session';
import { ReadGate } from '../../screens/HubRead';
import { EmptyState } from '../../ui/atlas';
import { Badge, Button, Card, H2, Notice, P, s } from '../../ui/bits';
import { font, radiusControl, space, touchTarget, useTheme } from '../../ui/theme';

const NAME = /^[a-z][a-z0-9_-]{0,63}$/;

export function VaultApp() {
  const t = useTheme();
  const { api, features, principal } = useSignedIn();
  const read = useHubRead('/v1/vault/credentials', OP.vaultCredentials);
  const [target, setTarget] = useState<{ name?: string; version: number }>();
  const [name, setName] = useState('');
  const [value, setValue] = useState('');
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ text: string; tone: 'ok' | 'bad' }>();
  const canChange = features.has(OP.vaultChange) && features.has(OP.secretsPublicKey) && typeof api.postJson === 'function' && typeof api.secretsPublicKey === 'function';
  if (principal && principal.role !== 'owner') return <Notice tone="warn" text="Only an owner can open the Vault." />;

  const entryName = target?.name ?? name;
  const problem = !target ? undefined : !NAME.test(entryName) ? 'A name is lower case letters, digits, - and _, and starts with a letter.' : value.length < 4 ? 'The value is at least 4 characters.' : undefined;

  async function send() {
    if (!target || problem || busy) return;
    setBusy(true);
    setMsg(undefined);
    const typed = value;
    setValue('');
    try {
      const pk = await api.secretsPublicKey!();
      const sealed = await sealValues(pk, `@vault/${entryName}`, { credential: { value: typed } });
      await api.postJson!('/v1/vault/credentials', { name: entryName, expected_version: target.version, sealed }, uuidv4());
      setMsg({ text: `Request sent for ${entryName}. Nothing changes until an owner approves it in Needs you.`, tone: 'ok' });
      setTarget(undefined);
      setName('');
      await read.reload();
    } catch (e) {
      setMsg({ text: requestError(e, 'that credential change').text, tone: 'bad' });
    } finally {
      setBusy(false);
    }
  }

  const input = { color: t.text, borderColor: t.border, borderWidth: 1, borderRadius: radiusControl, paddingHorizontal: space.md, minHeight: touchTarget, fontSize: font.md };
  return (
    <View style={{ gap: 12 }} testID="vault">
      <P muted>Sealed credentials kept on your box. Values are never shown, on the phone or anywhere else. Changes wait for an owner's approval.</P>
      <ReadGate read={read} what="the vault" owner>
        {(d) => {
          const rows = arr(d).map(obj).filter((c) => str(c.name));
          return rows.length === 0 ? <EmptyState testID="vault-empty" title="The vault is empty" hint="Add a credential below; it is sealed on this phone first." /> : (
            <>{rows.map((c) => (
              <Card key={str(c.name)} testID={`vault-${str(c.name)}`}>
                <View style={s.row}>
                  <Text style={{ color: t.text, fontSize: font.md, fontWeight: font.semibold }}>{str(c.name)}</Text>
                  <Badge label={`version ${String(c.version ?? '?')}`} />
                </View>
                {canChange && <Button testID={`vault-rotate-${str(c.name)}`} variant="secondary" label="Rotate" disabled={busy} onPress={() => { setTarget({ name: str(c.name), version: Number(c.version) || 1 }); setValue(''); setMsg(undefined); }} />}
              </Card>
            ))}</>
          );
        }}
      </ReadGate>
      {canChange && !target && <Button testID="vault-add" label="Add a credential" disabled={busy} onPress={() => { setTarget({ version: 0 }); setValue(''); setMsg(undefined); }} />}
      {target && (
        <Card testID="vault-form">
          <H2>{target.name ? `Rotate ${target.name}` : 'Add a credential'}</H2>
          {!target.name && <TextInput testID="vault-name" accessibilityLabel="Name" placeholder="name, for example github_token" placeholderTextColor={t.muted} autoCapitalize="none" autoCorrect={false} maxLength={64} value={name} onChangeText={setName} style={input} />}
          <TextInput testID="vault-value" accessibilityLabel="New value" placeholder="new value" placeholderTextColor={t.muted} secureTextEntry autoCapitalize="none" autoCorrect={false} autoComplete="off" maxLength={8192} value={value} onChangeText={setValue} style={input} />
          {problem && (name || value) ? <P muted small>{problem}</P> : null}
          <View style={s.wrap}>
            <Button testID="vault-send" label={busy ? 'Sealing…' : target.name ? 'Request rotation' : 'Request addition'} disabled={busy || !!problem} onPress={() => void send()} />
            <Button variant="secondary" label="Cancel" disabled={busy} onPress={() => { setTarget(undefined); setValue(''); setName(''); }} />
          </View>
        </Card>
      )}
      {msg && <Notice tone={msg.tone} text={msg.text} />}
    </View>
  );
}
