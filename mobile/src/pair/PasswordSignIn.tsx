// SPDX-License-Identifier: Apache-2.0
// #1726: the owner (or anyone with an account) signs in on the phone with the username and password made on
// the box, after pairing. The password goes only to the paired box (lib/signin passwordSignIn); the box applies
// the dashboard's own limits. The authenticator code field appears when the box asks for it.
import { useState } from 'react';
import { StyleSheet, Text, TextInput, View } from 'react-native';
import { loadThisPhone } from '../lib/install';
import { PasswordSignInError, passwordSignIn } from '../lib/signin';
import type { LiveConnection } from '../storage';
import { Button, P, s as base } from '../ui/bits';
import { font, radiusControl, space, useTheme } from '../ui/theme';
import type { BoxPin } from './pair';

const host = (url: string) => url.replace(/^https:\/\//, '');

export function PasswordSignIn({
  hubUrl,
  pin,
  busy,
  run,
  connect,
}: {
  /** The address in the Hub address field; it must still be the pinned box's. */
  hubUrl: string;
  pin: BoxPin;
  busy: boolean;
  run: (fn: () => Promise<void>) => Promise<void>;
  connect: (c: LiveConnection) => Promise<void>;
}) {
  const t = useTheme();
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [totp, setTotp] = useState('');
  const [needTotp, setNeedTotp] = useState(false);

  const submit = () =>
    run(async () => {
      try {
        const phone = await loadThisPhone().catch(() => undefined);
        const c = await passwordSignIn(hubUrl, pin, { username, password, ...(needTotp ? { totp } : {}) }, {
          ...(phone ? { deviceName: phone.name, installId: phone.installId } : {}),
        });
        setPassword('');
        await connect(c);
      } catch (e) {
        if (e instanceof PasswordSignInError && (e.kind === 'totp_required' || e.kind === 'totp_invalid')) setNeedTotp(true);
        if (e instanceof PasswordSignInError && e.kind === 'totp_invalid') setTotp('');
        throw e;
      }
    });

  const input = [st.input, { color: t.text, borderColor: t.border, backgroundColor: t.card }];
  return (
    <View testID="password-card" style={{ gap: space.sm }}>
      <Text style={{ color: t.text, fontSize: font.md, fontWeight: font.semibold }}>I already have an account</Text>
      <P muted small>{`Sign in with the username and password you made on the box. They go only to the box at ${host(pin.hubUrl)}.`}</P>
      <TextInput
        testID="signin-username"
        style={input}
        value={username}
        onChangeText={setUsername}
        placeholder="Username"
        placeholderTextColor={t.subtle}
        autoCapitalize="none"
        autoCorrect={false}
        textContentType="username"
        autoComplete="username"
      />
      <TextInput
        testID="signin-password"
        style={input}
        value={password}
        onChangeText={setPassword}
        placeholder="Password"
        placeholderTextColor={t.subtle}
        secureTextEntry
        textContentType="password"
        autoComplete="password"
      />
      {needTotp && (
        <TextInput
          testID="signin-totp"
          style={input}
          value={totp}
          onChangeText={setTotp}
          placeholder="6-digit code from your authenticator app"
          placeholderTextColor={t.subtle}
          keyboardType="number-pad"
          textContentType="oneTimeCode"
          autoComplete="one-time-code"
          maxLength={8}
        />
      )}
      <View style={base.wrap}>
        <Button
          testID="password-sign-in"
          label={busy ? 'Signing in…' : 'Sign in with username and password'}
          disabled={busy || !username.trim() || !password || (needTotp && !totp.trim())}
          onPress={() => void submit()}
        />
      </View>
    </View>
  );
}

const st = StyleSheet.create({
  input: { borderWidth: 1, borderRadius: radiusControl, paddingHorizontal: space.md, paddingVertical: space.md, fontSize: font.md, minHeight: 44 },
});
