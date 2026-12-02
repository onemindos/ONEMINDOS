// SPDX-License-Identifier: Apache-2.0
import { fireEvent, render, screen, waitFor } from '@testing-library/react-native';
import type { ReactNode } from 'react';
import { HubDataProvider } from '../data';
import { Features, OP } from '../api/client';
import type { PhoneNodeView } from '../api/types';
import { SessionProvider, useSession, type SessionDeps } from '../session';
import type { Connection } from '../storage';
import { v0Api } from '../test/fakes';
import { PhoneNodeScreen } from './PhoneNodeScreen';

let mockSaved: string | null = null;
// Only this screen's own key is kept: the box record that sign-in saves (G5) must not overwrite what the test reads back.
const PHONE_NODE_KEY = 'onemind.phonenode.v1';
jest.mock('../storage', () => ({ ...jest.requireActual('../storage'),
  loadSecret: async (k: string) => (k === PHONE_NODE_KEY ? mockSaved : null),
  saveSecret: async (k: string, v: string) => { if (k === PHONE_NODE_KEY) mockSaved = v; } }));
jest.mock('../lib/install', () => ({ loadThisPhone: async () => ({ installId: 'i'.repeat(22), name: 'Pixel 9' }) }));

const LIVE: Connection = { mode: 'live', hubUrl: 'https://hub.example', token: 't' };
const ME = { principal: { id: 'u1', kind: 'person' as const, role: 'owner' as const }, token: null, session: null, passkeys: 1, capabilities: ['can_approve', 'can_request'] };
const NODE: PhoneNodeView = { id: 'mdv_1', kind: 'phone', label: 'Pixel 9', status: 'online', last_seen: new Date().toISOString(), battery_pct: 77, charging: false,
  storage_free_bytes: 5e9, storage_total_bytes: 1e10, network: 'wifi', position: null, lends: [], grants: [] };

function Gate({ children }: { children: ReactNode }) {
  const s = useSession().session;
  return s && s.features.source !== 'unknown' ? children : null;
}
async function mount(ops: string[], over = {}) {
  const api = v0Api({ features: async () => new Features(ops, 'openapi'), me: async () => ME, actions: async () => [], ...over });
  const deps: SessionDeps = { load: async () => LIVE, save: async () => undefined, clear: async () => undefined, makeApi: () => api };
  await render(<SessionProvider deps={deps}><Gate><HubDataProvider intervalMs={0}><PhoneNodeScreen /></HubDataProvider></Gate></SessionProvider>);
}
const ON = [OP.me, OP.phoneNodeReport, OP.phoneNodes, OP.phoneNodeRequests, OP.phoneNodeAnswer];

beforeEach(() => { mockSaved = null; });

it('starts with everything off and says what the box sees', async () => {
  await mount(ON, { phoneNodes: async () => [NODE], phoneNodeRequests: async () => [] });
  expect((await screen.findByTestId('phonenode-report')).props.value).toBe(false);
  expect(screen.getByTestId('phonenode-position').props.value).toBe(false);
  expect(screen.getByTestId('phonenode-camera').props.value).toBe(false);
  expect(await screen.findByText('77%')).toBeTruthy();
  expect(screen.getByText('not shared')).toBeTruthy();
});

it('turning reporting off also switches off position and every sensor', async () => {
  mockSaved = JSON.stringify({ report: true, sharePosition: true, lends: ['gps'] });
  await mount(ON, { phoneNodes: async () => [], phoneNodeRequests: async () => [] });
  fireEvent(await screen.findByTestId('phonenode-report'), 'valueChange', false);
  await screen.findByText('Nothing yet. Turn reporting on to see this phone here.');
  expect(JSON.parse(mockSaved!)).toEqual({ report: false, sharePosition: false, lends: [] });
});

it('lending a sensor is saved per sensor', async () => {
  mockSaved = JSON.stringify({ report: true, sharePosition: false, lends: [] });
  await mount(ON, { phoneNodes: async () => [], phoneNodeRequests: async () => [] });
  await fireEvent(await screen.findByTestId('phonenode-microphone'), 'valueChange', true);
  await screen.findByText('Sensors this phone may lend');
  // The save is asynchronous; wait for it rather than relying on how many ticks the screen took to settle.
  await waitFor(() => expect(JSON.parse(mockSaved!).lends).toEqual(['microphone']));
});

it('says plainly when the box has no phone nodes', async () => {
  await mount([OP.me]);
  expect(await screen.findByText('This box does not have phone nodes yet, so nothing is sent.')).toBeTruthy();
});
