// SPDX-License-Identifier: Apache-2.0
// Photos on the box: what OneMind holds of your photos and how safe each one is, one photo in full, the ones with
// a place, what this phone has sent, and the Photos on/off switch (turning it on or off asks an owner to approve).
import { useNavigation } from '@react-navigation/native';
import { useState } from 'react';
import { Image, Pressable, Text, View } from 'react-native';
import { OP } from '../api/client';
import type { PhotoItem, PhotoLevel } from '../api/types';
import { formatBytes, requestError } from '../lib/manage';
import { useLoad, type Loaded } from '../lib/useLoad';
import { uuidv4 } from '../lib/uuid';
import { useSignedIn } from '../session';
import { Badge, Button, Card, H1, H2, Loading, Notice, P, Screen, s } from '../ui/bits';
import { font, space, useTheme } from '../ui/theme';
import type { PhotoBackupState } from './context';
import { usePhotoBackup } from './context';

const LEVEL: Record<PhotoLevel, { label: string; tone: 'ok' | 'warn' }> = {
  on_box: { label: 'On the box only', tone: 'warn' },
  in_backup: { label: 'In a backup', tone: 'warn' },
  in_verified_backup: { label: 'In a backup, restore-checked', tone: 'ok' },
};

function emptyLibraryHint(backup: PhotoBackupState, sw: Loaded<{ enabled: boolean } | undefined>) {
  if (sw.loading) return 'Checking whether Photos is turned on.';
  if (sw.error || !sw.data) return 'The Photos switch status is unavailable.';
  if (!sw.data.enabled) return 'Photos is turned off on this box.';
  switch (backup.availability.state) {
    case 'checking': return 'Checking whether this phone can send photos.';
    case 'not_in_catalog': return 'This box does not offer phone backup. Photos already received by the library can still be viewed here.';
    case 'not_installed': return 'An owner can install the Photos service in Market to receive photos from this phone.';
    case 'not_running': return 'The Photos service must be running to receive photos from this phone.';
    case 'needs_https': return 'Connect to your box over HTTPS to send photos from this phone.';
    case 'ok':
      if (backup.permission === 'denied') return 'Allow OneMind to access photos in your phone settings to send photos.';
      return backup.settings.enabled
        ? 'Photos appear here when your phone finishes sending them.'
        : 'Turn on photo backup to send selected photos from this phone.';
  }
}

export function PhotoLibraryScreen() {
  const t = useTheme();
  const { api, features } = useSignedIn();
  const backup = usePhotoBackup();
  const nav = useNavigation();
  const sourceId = backup.ledger?.sourceId;
  const [items, setItems] = useState<PhotoItem[]>([]);
  const [next, setNext] = useState<string | null | undefined>();
  const first = useLoad(async () => {
    const page = await api.photosLibrary!();
    setItems(page.items);
    setNext(page.next_cursor);
    return page;
  }, [api]);
  const sw = useLoad(() => (features.has(OP.photosSwitch) && api.photosSwitch ? api.photosSwitch() : Promise.resolve(undefined)), [api]);
  const pins = useLoad(() => (features.has(OP.photosPins) && api.photoPins ? api.photoPins() : Promise.resolve([])), [api]);
  const receipts = useLoad(() => (sourceId && api.photoReceipts ? api.photoReceipts(sourceId) : Promise.resolve(undefined)), [api, sourceId]);
  const [open, setOpen] = useState<{ item: PhotoItem; details?: Record<string, unknown>; error?: string; full?: boolean }>();
  const [msg, setMsg] = useState<{ text: string; ok: boolean }>();

  async function more() {
    if (!next) return;
    try { const page = await api.photosLibrary!(next); setItems((x) => [...x, ...page.items]); setNext(page.next_cursor); } catch (e) { setMsg({ text: requestError(e, 'reading more photos').text, ok: false }); }
  }
  async function show(item: PhotoItem) {
    setOpen({ item });
    try { setOpen({ item, details: await api.photoDetails!(item.id) }); } catch (e) { setOpen({ item, error: requestError(e, 'reading the details').text }); }
  }
  async function flip(enabled: boolean) {
    setMsg(undefined);
    try { await api.setPhotosSwitch!(enabled, uuidv4()); setMsg({ text: `Asked to turn Photos ${enabled ? 'on' : 'off'}. It changes when an owner approves in Needs you.`, ok: true }); } catch (e) { setMsg({ text: requestError(e, 'changing the Photos switch').text, ok: false }); }
    await sw.reload();
  }

  if (first.loading) return <Loading what="photos" />;
  const sv = sw.error ? undefined : sw.data;
  const thumb = (id: string) => api.photoThumbnailRequest!(id, 256);
  return (
    <Screen testID="photo-library">
      <H1>Photos on the box</H1>
      {msg ? <Notice tone={msg.ok ? 'info' : 'bad'} text={msg.text} /> : null}
      {sv ? (
        <Card testID="photos-switch">
          <View style={s.row}>
            <Text style={{ color: t.text, fontSize: font.md }}>Photos on this box</Text>
            <Badge label={sv.enabled ? 'On' : 'Off'} tone={sv.enabled ? 'ok' : 'neutral'} />
          </View>
          {sv.operator_off ? <P muted small>The person who runs this box turned Photos off.</P> : null}
          {sv.pending_action_id ? <P muted small>A change is waiting for an owner to approve.</P> : null}
          {sv.can_change && !sv.operator_off && !sv.pending_action_id && api.setPhotosSwitch ? <Button testID="photos-switch-flip" variant="secondary" label={sv.owner_switch_on ? 'Turn Photos off' : 'Turn Photos on'} onPress={() => void flip(!sv.owner_switch_on)} /> : null}
          {!sv.can_change ? <P muted small>Only an owner can change this.</P> : null}
        </Card>
      ) : null}
      {first.error ? <Notice tone="bad" text={requestError(first.error, 'reading the photo library').text} /> : null}
      {!first.error && items.length === 0 ? (
        <Card>
          <H2>No photos on the box yet</H2>
          <P muted>{emptyLibraryHint(backup, sw)}</P>
          {sv?.enabled && backup.availability.state === 'ok' ? (
            <Button label="Photo backup settings" variant="secondary" onPress={() => nav.navigate('PhotoBackup')} />
          ) : null}
        </Card>
      ) : null}
      <View style={s.wrap}>
        {items.map((it) => (
          <Pressable key={it.id} testID={`photo-${it.id}`} accessibilityRole="button" accessibilityLabel={it.file_name} onPress={() => void show(it)}>
            <Image source={{ uri: thumb(it.id).url, headers: thumb(it.id).headers }} style={{ width: 96, height: 96, borderRadius: 8, backgroundColor: t.card }} resizeMode="cover" />
          </Pressable>
        ))}
      </View>
      {next ? <Button testID="photos-more" variant="secondary" label="Show more" onPress={() => void more()} /> : null}
      {open ? (
        <Card testID="photo-detail">
          <H2>{open.item.file_name}</H2>
          <View style={s.row}><Badge label={LEVEL[open.item.level].label} tone={LEVEL[open.item.level].tone} /><Text style={{ color: t.muted, fontSize: font.sm }}>{formatBytes(open.item.size)}</Text></View>
          <P muted small>Taken {new Date(open.item.taken_at).toLocaleString()}</P>
          {open.error ? <Notice tone="bad" text={open.error} /> : null}
          {open.details && typeof open.details.width === 'number' && typeof open.details.height === 'number' ? <P muted small>{String(open.details.width)} by {String(open.details.height)}</P> : null}
          {open.full ? (
            <Image testID="photo-full" accessibilityLabel={open.item.file_name} source={{ uri: api.photoContentRequest!(open.item.id).url, headers: api.photoContentRequest!(open.item.id).headers }} style={{ width: '100%', height: 320, borderRadius: 8 }} resizeMode="contain" />
          ) : <Button testID="photo-view" variant="secondary" label="View the whole photo" onPress={() => setOpen({ ...open, full: true })} />}
          <Button variant="secondary" label="Done" onPress={() => setOpen(undefined)} />
        </Card>
      ) : null}
      {(pins.data ?? []).length > 0 ? (
        <Card testID="photo-pins">
          <H2>With a place</H2>
          <P muted small>{pins.data!.length} photo{pins.data!.length === 1 ? ' has' : 's have'} a place on the map.</P>
        </Card>
      ) : null}
      {receipts.data ? (
        <Card testID="photo-receipts">
          <H2>Sent from this phone</H2>
          <P muted small>{receipts.data.items.length} item{receipts.data.items.length === 1 ? '' : 's'} on the box, {receipts.data.items.filter((r) => r.level === 'in_verified_backup').length} in a backup that was restore-checked.</P>
        </Card>
      ) : null}
    </Screen>
  );
}
