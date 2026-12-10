// SPDX-License-Identifier: Apache-2.0
import { act, renderHook, waitFor } from '@testing-library/react-native';
import type { ReactNode } from 'react';
import { INSTANCE } from './api/fixtures';
import { ApiError, type Instance } from './api/types';
import { readBoxLastSeen } from './boxes/boxes';
import { HubDataProvider, useHubData } from './data';
import { SessionProvider, useSession } from './session';
import { v0Api } from './test/fakes';
import type { Connection } from './storage';

const forbidden = () => Promise.reject(new ApiError(403, 'permission_denied', 'missing scope'));
const LIVE: Connection = { mode: 'live', hubUrl: 'https://onemind.local:8443', token: 't' };

function wrap(api: ReturnType<typeof v0Api>, clear: jest.Mock, connection = LIVE) {
  function Gate({ children }: { children: ReactNode }) {
    const { session } = useSession();
    return session ? <HubDataProvider intervalMs={0}>{children}</HubDataProvider> : null;
  }
  return ({ children }: { children: ReactNode }) => (
    <SessionProvider deps={{ load: async () => connection, save: async () => undefined, clear, makeApi: () => api }}>
      <Gate>{children}</Gate>
    </SessionProvider>
  );
}

describe('hub data for a person with few scopes (§12.6 role defaults)', () => {
  it('a child without nodes:read or actions:read still sees the instance and shared apps, with no error and no sign-out', async () => {
    const clear = jest.fn(async () => undefined);
    const api = v0Api({ nodes: forbidden, actions: forbidden });
    const { result } = await renderHook(() => useHubData(), { wrapper: wrap(api, clear) });
    await waitFor(() => expect(result.current?.loading).toBe(false));
    expect(result.current.instance).toEqual(INSTANCE);
    expect(result.current.apps?.length).toBeGreaterThan(0);
    expect(result.current.nodes).toBeUndefined();
    expect(result.current.actions).toBeUndefined();
    expect(result.current.error).toBeUndefined();
    expect(result.current.pendingCount).toBe(0);
    expect(clear).not.toHaveBeenCalled();
  });

  it('any other failure still marks the refresh as failed', async () => {
    const clear = jest.fn(async () => undefined);
    const api = v0Api({ nodes: () => Promise.reject(new ApiError(503, 'unavailable', 'starting')) });
    const { result } = await renderHook(() => useHubData(), { wrapper: wrap(api, clear) });
    await waitFor(() => expect(result.current?.loading).toBe(false));
    expect(result.current.error?.code).toBe('unavailable');
  });
});

it('does not remember a box reply arriving after the forget hook while disconnect is still in progress', async () => {
  const connection = { ...LIVE, hubUrl: 'https://pending-disconnect.example' };
  let reply!: (answer: Instance) => void;
  const pending = new Promise<Instance>(resolve => { reply = resolve; });
  let finishClear!: () => void;
  const clear = jest.fn(() => new Promise<void>(resolve => { finishClear = resolve; }));
  const instance = jest.fn(() => pending);
  const api = v0Api({ instance });
  const { result } = await renderHook(() => ({ data: useHubData(), disconnect: useSession().disconnect }), {
    wrapper: wrap(api, clear, connection),
  });
  await waitFor(() => expect(instance).toHaveBeenCalled());

  let disconnecting!: Promise<void>;
  await act(async () => { disconnecting = result.current.disconnect(); });
  await waitFor(() => expect(clear).toHaveBeenCalled());
  await act(async () => { reply(INSTANCE); });
  expect(result.current.data.lastSeenBox).toBeUndefined();
  expect(await readBoxLastSeen(connection)).toBeUndefined();
  await act(async () => { finishClear(); await disconnecting; });
  expect(await readBoxLastSeen(connection)).toBeUndefined();
});
