// SPDX-License-Identifier: Apache-2.0
// Choose what to back up: the whole library, or some albums.
import { useCallback, useEffect, useRef, useState } from 'react';
import { AppState, Linking, Switch, Text, View } from 'react-native';
import { Button, Card, Loading, Notice, P, Screen, s } from '../ui/bits';
import { useTheme } from '../ui/theme';
import { type AlbumAccess, usePhotoBackup } from './context';

type AlbumState = AlbumAccess | { kind: 'loading' | 'error' };

export function PhotoAlbumsScreen() {
  const t = useTheme();
  const { loadAlbums, settings, updateSettings } = usePhotoBackup();
  const [state, setState] = useState<AlbumState>({ kind: 'loading' });
  const [settingsFailed, setSettingsFailed] = useState(false);
  const loading = useRef(false);
  const load = useCallback(async (request = false) => {
    // The permission dialog can resume the app while a request is already running.
    if (loading.current) return;
    loading.current = true;
    setState({ kind: 'loading' });
    try {
      setState(await loadAlbums(request));
    } catch {
      setState({ kind: 'error' });
    } finally {
      loading.current = false;
    }
  }, [loadAlbums]);

  useEffect(() => {
    void load();
    const subscription = AppState.addEventListener('change', (status) => {
      if (status === 'active') void load();
    });
    return () => subscription.remove();
  }, [load]);
  const all = settings.albums === 'all';
  const chosen = new Set(all ? [] : settings.albums);

  const toggle = (id: string, on: boolean) => {
    const next = new Set(chosen);
    if (on) next.add(id);
    else next.delete(id);
    void updateSettings({ albums: [...next] });
  };

  return (
    <Screen testID="photo-albums">
      <Card>
        <View style={[s.row, { alignItems: 'center' }]}>
          <View style={{ flexShrink: 1 }}>
            <Text style={{ color: t.text, fontSize: 16, fontWeight: '600' }}>All photos and videos</Text>
            <P muted small>
              Everything in the library, including items added later.
            </P>
          </View>
          <Switch accessibilityLabel="All photos and videos" value={all} onValueChange={(on) => void updateSettings({ albums: on ? 'all' : [] })} testID="albums-all" />
        </View>
      </Card>
      {!all && chosen.size === 0 ? <P muted small>Pick at least one album, or nothing is backed up.</P> : null}
      {state.kind === 'loading' && <Loading what="albums" />}
      {state.kind === 'error' && (
        <Card>
          <Notice tone="warn" text="Could not load the albums on this phone." />
          <Button label="Try again" onPress={() => void load()} />
        </Card>
      )}
      {state.kind === 'undetermined' && (
        <Card>
          <P>Allow photo access to see the albums on this phone.</P>
          <Button label="Allow photo access" onPress={() => void load(true)} />
        </Card>
      )}
      {(state.kind === 'denied' || (state.kind === 'ready' && state.limited)) && (
        <Card>
          <P>{state.kind === 'denied' ? 'Allow photo access in phone settings to see your albums.' : 'OneMind can see only the photos and videos you allowed.'}</P>
          <Button label="Open phone settings" variant="secondary" onPress={() => {
            setSettingsFailed(false);
            void Linking.openSettings().catch(() => setSettingsFailed(true));
          }} />
          {settingsFailed && <Notice text="Open your phone’s Settings and choose OneMind to change access." />}
        </Card>
      )}
      {state.kind === 'ready' && (
        <Card>
          {state.albums.length === 0 && <P muted>No albums with photos or videos are available to OneMind.</P>}
          {state.albums.map((a) => (
            <View key={a.id} style={[s.row, { alignItems: 'center', opacity: all ? 0.5 : 1 }]}>
              <View style={{ flexShrink: 1 }}>
                <Text style={{ color: t.text, fontSize: 15 }}>{a.title}</Text>
                <P muted small>
                  {a.count} item{a.count === 1 ? '' : 's'}
                </P>
              </View>
              <Switch accessibilityLabel={a.title} value={all || chosen.has(a.id)} disabled={all} onValueChange={(on) => toggle(a.id, on)} testID={`album-${a.id}`} />
            </View>
          ))}
          {state.albums.length > 0 && <P muted small>An item in several chosen albums is sent once.</P>}
        </Card>
      )}
    </Screen>
  );
}
