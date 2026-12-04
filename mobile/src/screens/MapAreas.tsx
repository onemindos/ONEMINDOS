// SPDX-License-Identifier: Apache-2.0
// G2 offline areas: the map packs the box holds, each one downloadable to the phone and removable again. Only the box is
// asked; nothing here reaches the internet. With no packs the card says how a pack gets onto the box.
import { useCallback, useState } from 'react';
import { Text, View } from 'react-native';
import { bytesWord, downloadPack, localPacks, removePack } from '../lib/mapPacks';
import { useLoad } from '../lib/useLoad';
import { useSignedIn } from '../session';
import { Button, Card, H2, Loading, Notice, P } from '../ui/bits';
import { font, space, useTheme } from '../ui/theme';

export function MapAreas({ using, onUse }: { using?: string; onUse: (id: string | undefined) => void }) {
  const t = useTheme();
  const { api } = useSignedIn();
  const packs = useLoad(() => api.mapPacks(), [api]);
  const [local, setLocal] = useState<Record<string, number>>(() => localPacks());
  const [busy, setBusy] = useState<string | undefined>();
  const [error, setError] = useState<string | undefined>();
  const refresh = useCallback(() => setLocal(localPacks()), []);

  const get = async (id: string) => {
    const pack = packs.data?.packs.find((p) => p.id === id);
    if (!pack) return;
    setBusy(id);
    setError(undefined);
    try {
      await downloadPack(api, pack);
      refresh();
      onUse(id);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'The download failed.');
    } finally {
      setBusy(undefined);
    }
  };
  const drop = (id: string) => {
    removePack(id);
    refresh();
    if (using === id) onUse(undefined);
  };

  if (packs.loading && !packs.data) return <Loading what="map areas" />;
  return (
    <Card testID="map-areas">
      <H2>Offline map areas</H2>
      {error && <Notice tone="warn" text={error} />}
      {packs.error && !packs.data && <Notice tone="warn" text="The box did not list its map areas. Try again later." />}
      {packs.data && packs.data.packs.length === 0 && (
        <P muted>Your box has no map areas yet. Add one on the box (Map, Offline areas) and it appears here to keep on this phone.</P>
      )}
      {packs.data?.packs.map((p) => {
        const have = local[p.id] === p.bytes;
        return (
          <View key={p.id} testID={`area-${p.id}`} style={{ gap: space.xs }}>
            <Text style={{ color: t.text, fontSize: font.md, fontWeight: font.semibold }}>{p.region}</Text>
            <Text style={{ color: t.muted, fontSize: font.sm }}>
              {bytesWord(p.bytes)} · {have ? (using === p.id ? 'on the map' : 'kept on this phone') : 'on the box only'}
            </Text>
            <View style={{ flexDirection: 'row', gap: space.sm }}>
              {have ? (
                <>
                  <Button testID={`use-${p.id}`} label={using === p.id ? 'Showing' : 'Show on map'} variant="secondary" disabled={using === p.id} onPress={() => onUse(p.id)} />
                  <Button testID={`drop-${p.id}`} label="Remove from phone" variant="secondary" onPress={() => drop(p.id)} />
                </>
              ) : (
                <Button testID={`get-${p.id}`} label={busy === p.id ? 'Downloading…' : `Download ${bytesWord(p.bytes)}`} disabled={!!busy} onPress={() => void get(p.id)} />
              )}
            </View>
          </View>
        );
      })}
    </Card>
  );
}
