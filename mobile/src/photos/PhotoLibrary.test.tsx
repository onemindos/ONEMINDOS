// SPDX-License-Identifier: Apache-2.0
// Photos on the box: the library, one photo, places, and the Photos switch (an owner approval), from a fake gateway.
import { NavigationContainer } from '@react-navigation/native';
import { fireEvent, render, screen } from '@testing-library/react-native';
import type { ReactNode } from 'react';
import { Features, OP } from '../api/client';
import { HubDataProvider } from '../data';
import { SessionProvider, useSession, type SessionDeps } from '../session';
import type { Connection } from '../storage';
import { v0Api } from '../test/fakes';
import { PhotoLibraryScreen } from './PhotoLibraryScreen';
import { PhotoBackupContext } from './context';
import type { Availability } from './discovery';

const LIVE: Connection = { mode: 'live', hubUrl: 'https://hub.example', token: 't' };
const OWNER = { principal: { id: 'owner', kind: 'person' as const, role: 'owner' as const }, capabilities: [], token: null, session: null, passkeys: 0 };
function Gate({ children }: { children: ReactNode }) {
  const s = useSession().session;
  return s && s.features.source !== 'unknown' ? children : null;
}
const ITEM = { id: 'p1', file_name: 'IMG_1.jpg', level: 'in_verified_backup' as const, size: 2_000_000, taken_at: '2026-12-01T10:00:00Z' };

async function mount(over: Parameters<typeof v0Api>[0] = {}, availability: Availability = { state: 'checking' }) {
  const api = v0Api({
    features: async () => new Features([OP.me, OP.photosLibrary, OP.photosPins, OP.photosSwitch], 'openapi'), me: async () => OWNER, actions: async () => [],
    photosLibrary: async () => ({ items: [ITEM], next_cursor: null }), photoDetails: async () => ({ width: 4000, height: 3000 }),
    photoThumbnailRequest: (id: string) => ({ url: `https://hub.example/t/${id}`, headers: {} }), photoContentRequest: (id: string) => ({ url: `https://hub.example/c/${id}`, headers: {} }),
    ...over,
  });
  const deps: SessionDeps = { load: async () => LIVE, save: async () => undefined, clear: async () => undefined, makeApi: () => api };
  const backup = { availability, ledger: { sourceId: 'src1' } } as never;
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
    expect(await screen.findByText('No photos on the box yet.')).toBeTruthy();
    expect(screen.queryByRole('button', { name: 'Open Photo backup' })).toBeNull();
  });

  it('distinguishes an enabled empty library from an unavailable phone backup receiver', async () => {
    await mount({
      photosLibrary: async () => ({ items: [], next_cursor: null }),
      photosSwitch: async () => ({ enabled: true, can_change: true, operator_off: false, owner_switch_on: true, pending_action_id: null }),
    }, { state: 'not_in_catalog' });
    expect(await screen.findByText('Phone photo backup is unavailable on this box.')).toBeTruthy();
    expect(await screen.findByText('On')).toBeTruthy();
    expect(screen.queryByRole('button', { name: 'Open Photo backup' })).toBeNull();
  });

  it('offers a route to Photo backup when the receiver is available', async () => {
    await mount({ photosLibrary: async () => ({ items: [], next_cursor: null }) }, { state: 'ok', baseUrl: LIVE.hubUrl });
    expect(await screen.findByRole('button', { name: 'Open Photo backup' })).toBeTruthy();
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
