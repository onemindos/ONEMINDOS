// SPDX-License-Identifier: Apache-2.0
// Photos on the box: the library, one photo, places, and the Photos switch (an owner approval), from a fake gateway.
import { NavigationContainer } from '@react-navigation/native';
import { act, fireEvent, render, screen } from '@testing-library/react-native';
import type { ReactNode } from 'react';
import { Features, OP } from '../api/client';
import { HubDataProvider } from '../data';
import { SessionProvider, useSession, type SessionDeps } from '../session';
import type { Connection } from '../storage';
import { v0Api } from '../test/fakes';
import { PhotoLibraryScreen } from './PhotoLibraryScreen';
import { discoverPhotos, type Availability } from './discovery';
import { makeApps } from '../api/fixtures';
import { PhotoBackupContext } from './context';

const LIVE: Connection = { mode: 'live', hubUrl: 'https://hub.example', token: 't' };
const OWNER = { principal: { id: 'owner', kind: 'person' as const, role: 'owner' as const }, capabilities: [], token: null, session: null, passkeys: 0 };
function Gate({ children }: { children: ReactNode }) {
  const s = useSession().session;
  return s && s.features.source !== 'unknown' ? children : null;
}
const ITEM = { id: 'p1', file_name: 'IMG_1.jpg', level: 'in_verified_backup' as const, size: 2_000_000, taken_at: '2026-12-01T10:00:00Z' };

async function mount(over: Parameters<typeof v0Api>[0] = {}, ops: string[] = [OP.me, OP.photosLibrary, OP.photosPins, OP.photosSwitch], availability: Availability = { state: 'not_in_catalog' }) {
  const api = v0Api({
    features: async () => new Features(ops, 'openapi'), me: async () => OWNER, actions: async () => [],
    photosLibrary: async () => ({ items: [ITEM], next_cursor: null }), photoDetails: async () => ({ width: 4000, height: 3000 }),
    photoThumbnailRequest: (id: string) => ({ url: `https://hub.example/t/${id}`, headers: {} }), photoContentRequest: (id: string) => ({ url: `https://hub.example/c/${id}`, headers: {} }),
    ...over,
  });
  const deps: SessionDeps = { load: async () => LIVE, save: async () => undefined, clear: async () => undefined, makeApi: () => api };
  const backup = { ledger: { sourceId: 'src1' }, availability, settings: { enabled: false } } as never;
  await render(
    <SessionProvider deps={deps}>
      <Gate>
        <HubDataProvider intervalMs={0}>
          <PhotoBackupContext.Provider value={backup}>
            <NavigationContainer><PhotoLibraryScreen /></NavigationContainer>
          </PhotoBackupContext.Provider>
        </HubDataProvider>
      </Gate>
    </SessionProvider>,
  );
  return api;
}

describe('Photos on the box', () => {
  it('shows the library and one photo with how safe it is', async () => {
    await mount();
    await fireEvent.press(await screen.findByTestId('photo-p1'));
    expect(await screen.findByText('In a backup, restore-checked')).toBeTruthy();
    expect(screen.getByText('4000 by 3000')).toBeTruthy();
    await fireEvent.press(screen.getByTestId('photo-view'));
    expect(screen.getByTestId('photo-full')).toBeTruthy();
  });

  it('says plainly when nothing is on the box yet', async () => {
    await mount({ photosLibrary: async () => ({ items: [], next_cursor: null }) });
    expect(await screen.findByText(/No photos on the box yet/)).toBeTruthy();
  });

  it.each([
    [{ state: 'not_in_catalog' } as const, false],
    [{ state: 'not_running', status: 'stopped' } as const, false],
    [{ state: 'needs_https', hubUrl: 'http://box.example' } as const, false],
    [{ state: 'ok', baseUrl: 'https://hub.example' } as const, true],
  ])('offers backup setup only when the library and phone receiver are available (%j)', async (availability, canSend) => {
    await mount({
      photosLibrary: async () => ({ items: [], next_cursor: null }),
      photosSwitch: async () => ({ enabled: true, can_change: true, operator_off: false, owner_switch_on: true, pending_action_id: null }),
    }, undefined, availability);
    expect(await screen.findByText('No photos on the box yet')).toBeTruthy();
    expect(await screen.findByText('On')).toBeTruthy();
    expect(!!screen.queryByText(/Turn on photo backup/)).toBe(canSend);
    expect(!!screen.queryByRole('button', { name: 'Photo backup settings' })).toBe(canSend);
  });

  it('waits for the Photos switch and keeps setup hidden if the switch read fails', async () => {
    let fail!: (reason: Error) => void;
    await mount({
      photosLibrary: async () => ({ items: [], next_cursor: null }),
      photosSwitch: () => new Promise((_, reject) => { fail = reject; }),
    }, undefined, { state: 'ok', baseUrl: LIVE.hubUrl });
    expect(await screen.findByText('Checking whether Photos is turned on.')).toBeTruthy();
    expect(screen.queryByText('Photo backup settings')).toBeNull();
    await act(async () => fail(new Error('offline')));
    expect(await screen.findByText('The Photos switch status is unavailable.')).toBeTruthy();
    expect(screen.queryByText(/Turn on photo backup/)).toBeNull();
    expect(screen.queryByText('Photo backup settings')).toBeNull();
  });

  it('shows service guidance for the stopped catalog row returned by the gateway', async () => {
    const row = { ...makeApps()[0]!, id: 'photos', installed: false, status: 'stopped' };
    await mount({
      photosLibrary: async () => ({ items: [], next_cursor: null }),
      photosSwitch: async () => ({ enabled: true, can_change: true, operator_off: false, owner_switch_on: true, pending_action_id: null }),
    }, undefined, discoverPhotos(LIVE, [row]));
    expect(await screen.findByText(/service must be running/)).toBeTruthy();
    expect(screen.queryByText(/install the Photos service/)).toBeNull();
  });

  it('counts photos with a place and what this phone sent', async () => {
    await mount({
      photoPins: async () => [{ id: 'p1', file_name: 'a', lat: 1, lon: 2, taken_at: '2026-12-01T10:00:00Z' }],
      photoReceipts: async () => ({ items: [{ client_key: 'k', hash: 'h', level: 'in_verified_backup', received_at: '2026-12-01T10:00:00Z' }], next_cursor: null }),
    });
    expect(await screen.findByText('1 photo has a place on the map.')).toBeTruthy();
    expect(await screen.findByText('1 item on the box, 1 in a backup that was restore-checked.')).toBeTruthy();
  });

  it('asks an owner to turn Photos off', async () => {
    const setPhotosSwitch = jest.fn(async () => ({}) as never);
    await mount({ photosSwitch: async () => ({ enabled: true, can_change: true, operator_off: false, owner_switch_on: true, pending_action_id: null }), setPhotosSwitch });
    await fireEvent.press(await screen.findByTestId('photos-switch-flip'));
    expect(await screen.findByText(/Asked to turn Photos off/)).toBeTruthy();
    expect(setPhotosSwitch).toHaveBeenCalledWith(false, expect.any(String));
  });

  it('does not offer the switch to someone who cannot change it', async () => {
    await mount({ photosSwitch: async () => ({ enabled: true, can_change: false, operator_off: false, owner_switch_on: true, pending_action_id: null }) });
    expect(await screen.findByText('Only an owner can change this.')).toBeTruthy();
    expect(screen.queryByTestId('photos-switch-flip')).toBeNull();
  });
});
