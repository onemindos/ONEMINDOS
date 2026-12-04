// SPDX-License-Identifier: Apache-2.0
// The command sheet against a fake box: search hits open their screen, a command only files a request, and a failed
// search says so.
import { fireEvent, render, screen } from '@testing-library/react-native';
import type { OneMindApi } from '../api/client';
import { CommandSheet } from './CommandSheet';

const mockNavigate = jest.fn();
let mockApi: Partial<OneMindApi>;
let mockCan = 'yes';
jest.mock('@react-navigation/native', () => ({ useNavigation: () => ({ navigate: mockNavigate }) }));
jest.mock('react-native-safe-area-context', () => ({ SafeAreaView: ({ children }: { children: unknown }) => children }));
jest.mock('../session', () => ({ useSignedIn: () => ({ api: mockApi, canRequest: mockCan }) }));

const apps = [{ id: 'jellyfin', name: 'Jellyfin', installed: true, status: 'running' }];
const hit = { provider: 'tips', app_id: 'tips', type: 'tip', id: 't1', title: 'Make your first backup', subtitle: 'Tips', link: 'onemind://app/tips/t1' };
const base = (over: Partial<OneMindApi> = {}) => {
  mockApi = { apps: async () => apps as never, search: async () => [hit], ...over };
};
const type = async (q: string) => {
  await render(<CommandSheet visible onClose={jest.fn()} />);
  fireEvent.changeText(screen.getByTestId('command-input'), q);
};

beforeEach(() => { mockNavigate.mockClear(); mockCan = 'yes'; });

describe('Command sheet', () => {
  it('lists what the box finds and opens it', async () => {
    base();
    await type('backup');
    fireEvent.press(await screen.findByTestId('hit-t1'));
    expect(mockNavigate).toHaveBeenCalledWith('Tips', { id: 't1' });
  });

  it('files a stop as a request that waits in Needs you, and nothing more', async () => {
    const createAction = jest.fn(async () => ({ id: 'a1' }));
    base({ search: async () => [], appPlan: (async () => ({ policy_verdict: 'allowed', plan_sha256: 'abc', plan: {} })) as never, createAction: createAction as never });
    await type('stop jellyfin');
    fireEvent.press(await screen.findByTestId('command-ask'));
    expect(await screen.findByText(/waits in Needs you/)).toBeTruthy();
    expect(createAction).toHaveBeenCalledWith(expect.objectContaining({ type: 'app.stop', params: { app_id: 'jellyfin' }, plan_sha256: 'abc' }));
  });

  it('does not file when the box refuses the plan', async () => {
    const createAction = jest.fn();
    base({ search: async () => [], appPlan: (async () => ({ policy_verdict: 'refused', plan_sha256: 'x', reason: 'busy' })) as never, createAction: createAction as never });
    await type('stop jellyfin');
    fireEvent.press(await screen.findByTestId('command-ask'));
    expect(await screen.findByText(/will not file this now: busy/)).toBeTruthy();
    expect(createAction).not.toHaveBeenCalled();
  });

  it('says so when the search fails or finds nothing', async () => {
    base({ search: async () => { throw new Error('down'); } });
    await type('zz');
    expect(await screen.findByText(/could not search just now/)).toBeTruthy();
    base({ search: async () => [] });
    fireEvent.changeText(screen.getByTestId('command-input'), 'zzz');
    expect(await screen.findByText(/Nothing on your box matches/)).toBeTruthy();
  });
});
