// SPDX-License-Identifier: Apache-2.0
// "Your boxes" (G5): every box this phone is paired with, which way each is reached, and a switch. Used in
// Settings (switch, add another) and on the Connect screen (switch back after signing out).
import { useState } from 'react';
import { Text, View } from 'react-native';
import { useHubData } from '../data';
import { connectionPath, hubReachability, type PathKind } from '../lib/path';
import { useSession } from '../session';
import { Badge, Button, Notice, P, s, type Tone } from '../ui/bits';
import { font, useTheme } from '../ui/theme';

const PATH_TONE: Record<PathKind, Tone> = { lan: 'ok', mesh: 'info', outside: 'warn', unknown: 'neutral' };

/** The active session shares its last refresh with the box button in the top bar. */
export function PathBadge({ hubUrl }: { hubUrl: string }) {
  const { error, fetchedAt } = useHubData();
  const path = connectionPath(hubUrl);
  const reachability = hubReachability(error !== undefined, fetchedAt);
  const connected = reachability === 'connected';
  const status = connected ? 'Connected' : reachability === 'offline' ? 'Offline' : 'Checking connection';
  const label = connected ? path.label : `${fetchedAt === undefined ? 'Saved address' : 'Last path'} · ${path.label}`;
  return (
    <View testID="path-badge" accessible accessibilityLabel={`${status}. ${label}`} style={s.wrap}>
      <Badge label={status} tone={connected ? 'ok' : 'neutral'} />
      <Badge label={label} tone={connected ? PATH_TONE[path.kind] : 'neutral'} />
    </View>
  );
}

export function BoxesSection({ canAdd, savedOnly }: { canAdd?: boolean; savedOnly?: boolean }) {
  const t = useTheme();
  const { boxes, session, switchBox, startAddBox } = useSession();
  const [busy, setBusy] = useState<string>();
  const [error, setError] = useState<string>();
  const here = session?.connection.hubUrl;
  if (boxes.length === 0 && !canAdd) return null;

  const pick = async (id: string) => {
    setBusy(id);
    setError(undefined);
    try {
      await switchBox(id);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(undefined);
    }
  };

  return (
    <View testID="boxes" style={{ gap: 8 }}>
      {error && <Notice tone="bad" text={error} />}
      {boxes.map((b) => {
        const current = !!here && new URL(b.hubUrl).origin === new URL(here).origin;
        return (
          <View key={b.id} testID={`box-${b.id}`} style={{ gap: 4 }}>
            <View style={s.row}>
              <View style={{ flexShrink: 1 }}>
                <Text style={{ color: t.text, fontSize: font.md, fontWeight: font.semibold }}>{b.label}</Text>
                <P muted small>{new URL(b.hubUrl).host}</P>
              </View>
              {current && here && !savedOnly ? (
                <PathBadge hubUrl={here} />
              ) : (
                <Badge label={`Saved address · ${connectionPath(b.addresses[0] ?? b.hubUrl).label}`} />
              )}
            </View>
            {!current && (
              <View style={s.wrap}>
                <Button
                  testID={`switch-${b.id}`}
                  variant="secondary"
                  label={busy === b.id ? 'Connecting…' : `Switch to ${b.label}`}
                  disabled={!!busy}
                  onPress={() => void pick(b.id)}
                />
              </View>
            )}
          </View>
        );
      })}
      {canAdd && (
        <View style={s.wrap}>
          <Button testID="add-box" variant="secondary" label="Add another box" onPress={startAddBox} />
        </View>
      )}
      {boxes.length > 1 && <P muted small>Switching boxes clears this phone’s offline copy of the other box; it fills again from the box you switch to.</P>}
    </View>
  );
}
