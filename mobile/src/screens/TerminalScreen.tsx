// SPDX-License-Identifier: Apache-2.0
// Owner terminal (G9): an SSH shell on the box from the phone, over the mesh only. Owner role only. Its key is
// made on this phone, locked behind the phone's biometrics, and enrolled on the box through an approval
// (`ssh.key.add`, a request that waits in Needs you; this screen never approves it). Every session is reported
// to the audit log. The SSH engine is plugged in by the build (src/ssh/engine.ts); without one this screen
// says so and does not connect.
import { useCallback, useEffect, useRef, useState } from 'react';
import { ScrollView, Text, TextInput, View } from 'react-native';
import { OP } from '../api/client';
import type { Action } from '../api/types';
import { useHubData } from '../data';
import { requestError } from '../lib/manage';
import { useLoad } from '../lib/useLoad';
import { uuidv4 } from '../lib/uuid';
import { useSignedIn } from '../session';
import { getSshEngine, type SshSession } from '../ssh/engine';
import { createKey, keyMessage, loadRecord, saveRecord, SshKeyError, type SshKeyRecord } from '../ssh/keyStore';
import { meshHost, openTerminal, plain, SSH_PORT, SSH_USER } from '../ssh/terminal';
import { Badge, Button, Card, H2, Notice, P, Row, s } from '../ui/bits';
import { font, useTheme } from '../ui/theme';
import { ScreenFrame } from './ScreenFrame';

const MAX_OUTPUT = 20000;
const frame = { testID: 'terminal', title: 'Terminal' };

export function TerminalScreen() {
  const t = useTheme();
  const { api, features, principal, connection } = useSignedIn();
  const { actions, reload: reloadHub } = useHubData();
  const hubUrl = connection?.hubUrl ?? '';
  const isOwner = principal?.kind === 'person' && principal.role === 'owner';
  const served = features.has(OP.ssh) && features.has(OP.sshKeyAdd);
  const box = useLoad(() => (isOwner && served ? api.sshState() : Promise.resolve(undefined)), [api, isOwner, served]);
  const mesh = useLoad(() => (features.has(OP.mesh) ? api.mesh() : Promise.resolve(undefined)), [api, features]);
  const [rec, setRec] = useState<SshKeyRecord | null>();
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ text: string; tone: 'ok' | 'bad' | 'warn' }>();
  const [session, setSession] = useState<SshSession>();
  const [out, setOut] = useState('');
  const [line, setLine] = useState('');
  const live = useRef<SshSession | undefined>(undefined);

  useEffect(() => {
    void loadRecord(hubUrl).then(setRec);
  }, [hubUrl]);
  // A screen that goes away takes its session with it (and writes the closing audit row).
  useEffect(() => () => void live.current?.close(), []);

  const connect = useCallback(async () => {
    if (!rec) return;
    setBusy(true);
    setMsg(undefined);
    try {
      const sess = await openTerminal(api, rec, mesh.data);
      live.current = sess;
      sess.onData((d) => setOut((o) => (o + plain(d)).slice(-MAX_OUTPUT)));
      sess.onClose((why) => {
        live.current = undefined;
        setSession(undefined);
        setMsg({ text: `The session ended${why ? `: ${why}` : '.'}`, tone: 'warn' });
      });
      setOut('');
      setSession(sess);
    } catch (e) {
      setMsg({ text: e instanceof SshKeyError ? keyMessage(e) : (e as Error).message, tone: 'bad' });
    } finally {
      setBusy(false);
    }
  }, [api, rec, mesh.data]);

  async function enrol(existing?: SshKeyRecord) {
    setBusy(true);
    setMsg(undefined);
    try {
      const k = existing ?? (await createKey(hubUrl, 'OneMind phone'));
      const a: Action = await api.requestSshKey({ publicKey: k.line, label: k.label, reason: 'Terminal key made on this phone', idempotencyKey: uuidv4() });
      const next = { ...k, actionId: a.id };
      await saveRecord(next);
      setRec(next);
      setMsg({ text: 'Request sent. Your box trusts nothing yet: it waits in Needs you until an owner approves it.', tone: 'ok' });
      await reloadHub();
    } catch (e) {
      setMsg({ text: e instanceof SshKeyError ? keyMessage(e) : requestError(e, 'a terminal key').text, tone: 'bad' });
    } finally {
      setBusy(false);
    }
  }

  async function send(text: string) {
    try {
      await session?.write(text);
    } catch (e) {
      setMsg({ text: `Could not send: ${(e as Error).message}`, tone: 'bad' });
    }
  }

  if (rec === undefined || box.loading || mesh.loading) return <ScreenFrame {...frame} loading="terminal" />;
  if (!isOwner) {
    return (
      <ScreenFrame {...frame}>
        <Notice tone="warn" text="Only an owner may open a terminal on the box." />
      </ScreenFrame>
    );
  }
  if (!served) {
    return (
      <ScreenFrame {...frame}>
        <Notice tone="warn" text="This box does not offer SSH management to the phone yet." />
      </ScreenFrame>
    );
  }

  const host = meshHost(mesh.data);
  const svc = box.data?.service;
  const trusted = !!rec && (box.data?.keys ?? []).some((k) => k.fingerprint === rec.fingerprint);
  const request = rec?.actionId ? ((actions ?? []).find((a) => a.id === rec.actionId) as Action | undefined) : undefined;
  const engine = getSshEngine();

  if (session) {
    return (
      <ScreenFrame {...frame}>
        <View style={s.wrap}>
          <Badge label={`${SSH_USER}@${host}`} tone="ok" />
          <Badge label="over the mesh" />
        </View>
        <ScrollView testID="terminal-output" style={{ maxHeight: 360, backgroundColor: t.card, borderRadius: 8, padding: 8 }}>
          <Text selectable style={{ color: t.text, fontFamily: 'monospace', fontSize: font.sm }}>{out || 'Connected. Type a command below.'}</Text>
        </ScrollView>
        <TextInput
          testID="terminal-input"
          value={line}
          onChangeText={setLine}
          autoCapitalize="none"
          autoCorrect={false}
          placeholder="command"
          placeholderTextColor={t.muted}
          style={{ color: t.text, borderColor: t.border, borderWidth: 1, borderRadius: 8, padding: 10, fontFamily: 'monospace' }}
          onSubmitEditing={() => {
            void send(`${line}\n`);
            setLine('');
          }}
        />
        <View style={s.wrap}>
          <Button
            testID="terminal-send"
            label="Send"
            onPress={() => {
              void send(`${line}\n`);
              setLine('');
            }}
          />
          <Button testID="terminal-ctrl-c" variant="secondary" label="Ctrl-C" onPress={() => void send('\u0003')} />
          <Button testID="terminal-close" variant="secondary" label="Disconnect" onPress={() => void session.close()} />
        </View>
        <P muted small>Line terminal: colours and full-screen programs are not drawn. This session is written to the audit log.</P>
      </ScreenFrame>
    );
  }

  return (
    <ScreenFrame {...frame}>
      <P muted>A shell on your box as {SSH_USER}, only over your mesh. The key lives on this phone behind your fingerprint or face, and your box trusts it only after an owner approves.</P>
      <Card>
        <Row label="Box SSH" value={svc ? (svc.available ? svc.state.replace(/_/g, ' ') : 'not available') : 'unknown'} />
        <Row label="Mesh address" value={host ?? 'none yet'} />
        <Row label="Engine in this build" value={engine ? 'yes' : 'none'} />
        <Row label="Terminal key" value={rec ? rec.fingerprint : 'not made'} />
      </Card>
      {svc && !svc.available && <Notice tone="warn" text={svc.message ?? 'The box cannot manage SSH right now.'} />}
      {svc?.available && !svc.enabled && <Notice tone="warn" text="SSH is switched off on the box. Switch it on from the dashboard (it needs an approval)." />}
      {!host && <Notice tone="warn" text="This box has no mesh name yet, so the terminal has nowhere safe to connect. Join the mesh first." />}
      {!engine && <Notice tone="warn" text="This build has no SSH engine yet, so it cannot open a terminal. You can still make the key and enrol it." />}

      <H2>Key</H2>
      {!rec ? (
        <Button testID="terminal-make-key" label={busy ? 'Working…' : 'Make a key and ask my box to trust it'} disabled={busy} onPress={() => void enrol()} />
      ) : trusted ? (
        <Notice tone="ok" text="Your box trusts this phone's key." />
      ) : (
        <>
          <Notice
            tone="info"
            text={
              request
                ? request.state === 'awaiting_approval'
                  ? 'Waiting for an owner to approve this key in Needs you.'
                  : `Your request is ${request.state.replace(/_/g, ' ')}.`
                : rec.actionId
                  ? 'The request is no longer open. If it was approved, refresh below.'
                  : 'The key exists but no request was sent.'
            }
          />
          <View style={s.wrap}>
            <Button testID="terminal-refresh" variant="secondary" label="Check again" onPress={() => void box.reload()} />
            <Button testID="terminal-ask-again" variant="secondary" label="Ask again" disabled={busy} onPress={() => void enrol(rec)} />
          </View>
        </>
      )}
      {trusted && (
        <Button testID="terminal-connect" label={busy ? 'Unlocking…' : 'Connect'} disabled={busy || !host || !engine || !svc?.running} onPress={() => void connect()} />
      )}
      {msg && <Notice tone={msg.tone} text={msg.text} />}
      <P muted small>Port {SSH_PORT}. The box allows no password login and limits new connections per address.</P>
    </ScreenFrame>
  );
}
