// SPDX-License-Identifier: Apache-2.0
import { useEffect, useState } from 'react';
import { Image, KeyboardAvoidingView, Platform, Pressable, ScrollView, StyleSheet, Text, TextInput, useColorScheme, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { ApiError } from '../api/types';
import { loadThisPhone } from '../lib/install';
import { platformPasskeys } from '../lib/passkeys';
import { passkeySignIn, passkeysPossible, PasswordSignInError, SignInError } from '../lib/signin';
import { PasskeyError, passkeyMessage, rpIdFor } from '../lib/webauthn';
import { BoxesSection } from '../boxes/BoxesSection';
import { JoinScanner } from '../pair/JoinScanner';
import { enrolWithCode, loadPin, PairError, pairPhone, trustNotice, type BoxPin } from '../pair/pair';
import { PasswordSignIn } from '../pair/PasswordSignIn';
import { useSession } from '../session';
import { Button, Card, H1, H2, Notice, P, s as base } from '../ui/bits';
import { font, radiusControl, space, useTheme } from '../ui/theme';

const MARK = { light: require('../../assets/brand/mark-color-256.png'), dark: require('../../assets/brand/mark-on-dark-256.png') };
const DEFAULT_HUB = 'https://onemind.local';
const SHORT_PAIRING_CODE = /^[a-z0-9]{4}-[a-z0-9]{4}-[a-z0-9]{4}$/i;

/** Plain HTTP to anything but this device sends the bearer token readable on the network. */
export function insecureHub(url: string): boolean {
  const v = url.trim().toLowerCase();
  if (!v.startsWith('http://')) return false;
  return !/^http:\/\/(localhost|127\.0\.0\.1|\[::1\])(:|\/|$)/.test(v);
}

function messageFor(e: unknown, hubUrl: string): string {
  if (e instanceof SignInError || e instanceof PairError || e instanceof PasswordSignInError) return e.message;
  if (e instanceof PasskeyError) return passkeyMessage(e, rpIdFor(hubUrl)).replace('approve on the dashboard', 'use an access token below').replace('Approve on the dashboard', 'Use an access token below');
  if (e instanceof ApiError) {
    if (e.code === 'unauthenticated') return 'The hub did not accept this token.';
    if (e.code === 'network') return 'Could not reach the box. Check that it is on, join the same Wi-Fi, and check its address.';
    return `The hub answered with an error: ${e.message}`;
  }
  return e instanceof Error ? e.message : String(e);
}

export function ConnectScreen() {
  const t = useTheme();
  return (
    <SafeAreaView testID="connect-safe-area" edges={['bottom', 'left', 'right']} style={{ flex: 1, backgroundColor: t.bg }}>
      <ConnectForm />
    </SafeAreaView>
  );
}

function ConnectForm() {
  const t = useTheme();
  const scheme = useColorScheme();
  const { connect, expiredHub, addingBox, cancelAddBox } = useSession();
  const [hubUrl, setHubUrl] = useState(expiredHub ?? DEFAULT_HUB);
  const [token, setToken] = useState('');
  const [showToken, setShowToken] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  const [joinText, setJoinText] = useState('');
  const [scanning, setScanning] = useState(false);
  const [paired, setPaired] = useState<{ pin: BoxPin; code: string }>();
  // Always starts empty: the pairing code is never an enrolment code (#1726).
  const [enrol, setEnrol] = useState({ code: '', username: '', password: '' });
  const [invited, setInvited] = useState(false);
  /** The box this phone paired with earlier (secure store); password sign-in goes only there. */
  const [storedPin, setStoredPin] = useState<BoxPin>();

  useEffect(() => {
    if (addingBox) return;
    let live = true;
    void loadPin().then((p) => {
      if (!live) return;
      setStoredPin(p);
      // Show the paired box's address instead of the onemind.local default (S24 live test of #1727).
      if (p) setHubUrl((v) => (v === DEFAULT_HUB ? p.hubUrl : v));
    });
    return () => {
      live = false;
    };
  }, [addingBox]);

  async function run(fn: () => Promise<void>) {
    setBusy(true);
    setError(undefined);
    try {
      await fn();
    } catch (e) {
      setError(messageFor(e, hubUrl));
      if (e instanceof SignInError || e instanceof PasskeyError) setShowToken(true);
    } finally {
      setBusy(false);
    }
  }

  /** Verify the scanned address and spend the one-use ticket before offering sign-in. */
  const pairWith = (text: string) =>
    run(async () => {
      setScanning(false);
      setPaired(undefined);
      if (SHORT_PAIRING_CODE.test(text.trim()))
        throw new PairError('code', 'Open Pairing text in Pair your phone on the box and paste the full text here. You can also scan the pairing QR.');
      const pairing = await pairPhone(text);
      setPaired(pairing);
      setStoredPin(pairing.pin);
      setHubUrl(pairing.pin.hubUrl);
      setJoinText('');
      setEnrol({ code: '', username: '', password: '' });
      setInvited(false);
    });

  const signInWithPasskey = () =>
    run(async () => {
      // The name and install id this phone's passkey and push also carry, so My devices shows one device (#715).
      const phone = await loadThisPhone();
      await connect(await passkeySignIn(hubUrl, platformPasskeys(), { deviceName: phone.name, installId: phone.installId }));
    });

  const joinWithEnrolment = () =>
    run(async () => {
      if (!paired) return;
      if (enrol.code.trim().toLowerCase() === paired.code.trim().toLowerCase())
        throw new PairError(
          'code',
          'That is the pairing code from the box, not an enrolment code. If you already have an account on this box, sign in with your username and password above.',
        );
      await connect(await enrolWithCode(paired.pin.hubUrl, enrol));
    });

  let expiredHost: string | undefined;
  try {
    expiredHost = expiredHub ? new URL(expiredHub).host : undefined;
  } catch {
    expiredHost = expiredHub;
  }

  const input = [st.input, { color: t.text, borderColor: t.border, backgroundColor: t.card }];
  const signInPin = paired?.pin ?? storedPin;
  const passkeyOk = passkeysPossible(hubUrl);
  let hubHost = hubUrl;
  try {
    hubHost = new URL(hubUrl.trim()).host || hubUrl;
  } catch {
    /* shown as typed */
  }
  return (
    <KeyboardAvoidingView style={{ flex: 1, backgroundColor: t.bg }} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
      <ScrollView contentContainerStyle={{ padding: space.lg, paddingTop: space.xl * 2.5, gap: space.md }} keyboardShouldPersistTaps="handled">
        <Image
          source={scheme === 'dark' ? MARK.dark : MARK.light}
          style={{ width: 72, height: 72 }}
          accessibilityRole="image"
          accessibilityLabel="OneMind"
          testID="brand-mark"
        />
        <H1>{addingBox ? 'Add another box' : 'Connect to your OneMind'}</H1>
        {addingBox && <Button testID="cancel-add-box" variant="secondary" label="Cancel" onPress={() => void cancelAddBox()} />}
        <P muted>Your phone talks only to your own hub. Nothing goes through a OneMind cloud.</P>
        {expiredHost && <Notice tone="warn" text={`Your sign-in to ${expiredHost} ended. Sign in again.`} />}
        {error && <Notice tone="bad" text={error} />}
        {!addingBox && <BoxesSection savedOnly />}
        <Card testID="pair-card">
          <H2>Pair with your box</H2>
          {scanning ? (
            <JoinScanner onCode={(text) => void pairWith(text)} onManual={() => setScanning(false)} />
          ) : paired ? (
            <View style={{ gap: space.sm }}>
              <Notice tone="ok" text={trustNotice(paired.pin)} />
              <Text style={{ color: t.muted, fontSize: font.sm }}>
                Pairing code <Text testID="join-short-code">{paired.code}</Text> accepted. It was used once to pair this phone and is not needed again.
              </Text>
              <PasswordSignIn pin={paired.pin} busy={busy} run={run} connect={connect} />
              {!invited ? (
                <Pressable testID="show-enrol" accessibilityRole="button" onPress={() => setInvited(true)} style={{ minHeight: 44, justifyContent: 'center' }}>
                  <Text style={{ color: t.accent, fontSize: font.sm, fontWeight: font.semibold }}>I was invited (enrolment code from the owner)</Text>
                </Pressable>
              ) : (
                <View testID="enrol-card" style={{ gap: space.sm }}>
                  <Text style={{ color: t.text, fontSize: font.md, fontWeight: font.semibold }}>I was invited (enrolment code from the owner)</Text>
                  <P muted small>Only for a new person: the owner makes an enrolment code for you under People on the dashboard. It is not the pairing code above.</P>
                  <TextInput
                    testID="enrol-code"
                    style={input}
                    value={enrol.code}
                    onChangeText={(code) => setEnrol((v) => ({ ...v, code }))}
                    placeholder="Enrolment code"
                    placeholderTextColor={t.subtle}
                    autoCapitalize="none"
                    autoCorrect={false}
                  />
                  <TextInput
                    testID="enrol-username"
                    style={input}
                    value={enrol.username}
                    onChangeText={(username) => setEnrol((v) => ({ ...v, username }))}
                    placeholder="Username (if the owner did not pick one)"
                    placeholderTextColor={t.subtle}
                    autoCapitalize="none"
                    autoCorrect={false}
                    textContentType="username"
                  />
                  <TextInput
                    testID="enrol-password"
                    style={input}
                    value={enrol.password}
                    onChangeText={(password) => setEnrol((v) => ({ ...v, password }))}
                    placeholder="Choose a password"
                    placeholderTextColor={t.subtle}
                    secureTextEntry
                    textContentType="newPassword"
                  />
                  <View style={base.wrap}>
                    <Button
                      testID="enrol"
                      variant="secondary"
                      label={busy ? 'Joining…' : 'Join with the enrolment code'}
                      disabled={busy || !enrol.code.trim() || !enrol.password}
                      onPress={() => void joinWithEnrolment()}
                    />
                  </View>
                </View>
              )}
            </View>
          ) : (
            <View style={{ gap: space.sm }}>
              <P muted small>On your box, open Pair your phone during setup, or go to Network → Add a device → Phone.</P>
              <View style={base.wrap}>
                <Button testID="scan-join" label="Scan pairing QR" disabled={busy} onPress={() => setScanning(true)} />
              </View>
              <P small>Pairing text</P>
              <P muted small>If you can’t scan, open Pairing text next to the QR on your box. Copy the full text and paste it here.</P>
              <TextInput
                testID="join-code"
                accessibilityLabel="Pairing text"
                style={input}
                value={joinText}
                onChangeText={setJoinText}
                editable={!busy}
                autoCapitalize="none"
                autoCorrect={false}
              />
              <View style={base.wrap}>
                <Button
                  testID="use-join-code"
                  variant="secondary"
                  label={busy ? 'Checking…' : 'Pair with this text'}
                  disabled={busy || !joinText.trim()}
                  onPress={() => void pairWith(joinText)}
                />
              </View>
              {signInPin && <PasswordSignIn pin={signInPin} busy={busy} run={run} connect={connect} />}
            </View>
          )}
        </Card>
        <Card>
          <Text style={{ color: t.muted, fontSize: 13 }}>Hub address</Text>
          <TextInput
            testID="hub-url"
            style={input}
            value={hubUrl}
            onChangeText={(value) => { setHubUrl(value); setPaired(undefined); }}
            editable={!busy}
            placeholder={DEFAULT_HUB}
            placeholderTextColor={t.subtle}
            autoCapitalize="none"
            autoCorrect={false}
            keyboardType="url"
            textContentType="URL"
          />
          {insecureHub(hubUrl) && (
            <Notice
              tone="warn"
              text="This address uses plain HTTP. Enter the box's HTTPS address."
            />
          )}
          {passkeyOk ? (
            <>
              <View style={base.wrap}>
                <Button testID="passkey-sign-in" label={busy ? 'Signing in…' : 'Sign in with a passkey'} disabled={busy || !hubUrl.trim()} onPress={() => void signInWithPasskey()} />
              </View>
              <P muted small>Face ID, your fingerprint or your screen lock confirms it is you. No password, and nothing to copy from the box.</P>
            </>
          ) : (
            <View testID="passkey-unavailable">
              <P muted small>
                {`Passkeys are not available for this box yet. A passkey needs the box to have a real name (like box.example.com); phones refuse passkeys for an address like ${hubHost || 'this one'} or a .local name. Pair with the box's code above, then sign in with your username and password. You can add a passkey later, once the box has a real name.`}
              </P>
            </View>
          )}
          {!showToken ? (
            <Pressable testID="use-token" accessibilityRole="button" onPress={() => setShowToken(true)} style={{ minHeight: 44, justifyContent: 'center' }}>
              <Text style={{ color: t.accent, fontSize: font.sm, fontWeight: font.semibold }}>Use an access token instead</Text>
            </Pressable>
          ) : (
            <View style={{ gap: space.sm }}>
              <Text style={{ color: t.muted, fontSize: font.sm }}>Access token</Text>
              <TextInput
                testID="token"
                style={input}
                value={token}
                onChangeText={setToken}
                placeholder="Token from the hub's tokens file"
                placeholderTextColor={t.subtle}
                autoCapitalize="none"
                autoCorrect={false}
                secureTextEntry
                textContentType="password"
              />
              <View style={base.wrap}>
                <Button
                  testID="connect"
                  variant="secondary"
                  label={busy ? 'Connecting…' : 'Connect with the token'}
                  disabled={busy || !hubUrl.trim() || !token.trim()}
                  onPress={() => void run(() => connect({ mode: 'live', hubUrl, token }))}
                />
              </View>
              <P muted small>
                For hubs without passkey sign-in (v0). The address and token are kept in this phone's secure store (Keychain on
                iPhone, Keystore on Android).
              </P>
            </View>
          )}
        </Card>
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

const st = StyleSheet.create({
  input: { borderWidth: 1, borderRadius: radiusControl, paddingHorizontal: space.md, paddingVertical: space.md, fontSize: font.md, minHeight: 44 },
});
