// SPDX-License-Identifier: Apache-2.0
import { act, render } from '@testing-library/react-native';
import { AppState } from 'react-native';
import { Features, OP } from '../api/client';
import type { PhoneSensorRequest } from '../api/types';
import { v0Api } from '../test/fakes';
import { usePhoneNodeSync } from './usePhoneNode';

jest.mock('expo-battery', () => ({ getBatteryLevelAsync: async () => 0.5, getBatteryStateAsync: async () => 1, BatteryState: { UNKNOWN: 0, CHARGING: 2, FULL: 3 } }));
jest.mock('expo-network', () => ({ getNetworkStateAsync: async () => ({ isConnected: true, type: 'WIFI' }), NetworkStateType: { WIFI: 'WIFI', CELLULAR: 'CELLULAR', ETHERNET: 'ETHERNET' } }));
jest.mock('../device/location', () => ({ currentPosition: async () => ({ latitude: 1, longitude: 2, accuracyMeters: 3, timestamp: 0 }) }));
jest.mock('../storage', () => {
  let mockSaved: string | null = JSON.stringify({ report: true, sharePosition: false, lends: ['gps'] });
  return { loadSecret: async () => mockSaved, saveSecret: async (_k: string, v: string) => { mockSaved = v; } };
});

const req = (id: string, sensor: PhoneSensorRequest['sensor']): PhoneSensorRequest => ({ id, phone_id: 'p', sensor, reason: 'why', requested_by: 'agent:x',
  created_at: '', expires_at: '', state: 'pending' });

function Probe({ api, features, ask }: Omit<Parameters<typeof usePhoneNodeSync>[0], 'label'>) {
  usePhoneNodeSync({ api, features, label: 'Pixel', ask });
  return null;
}
beforeEach(() => { (AppState as { currentState: string }).currentState = 'active'; });
const flush = () => act(async () => { await new Promise((r) => setTimeout(r, 20)); });

it('reports, then asks the person before anything is lent, and answers what they said', async () => {
  const reports: unknown[] = [];
  const answers: Array<[string, boolean]> = [];
  const asked: string[] = [];
  const api = v0Api({
    reportPhoneNode: async (b) => { reports.push(b); return {} as never; },
    phoneNodeRequests: async () => [req('psr_a', 'gps'), req('psr_b', 'camera')],
    answerPhoneRequest: async (id, allow) => { answers.push([id, allow]); return {} as never; },
  });
  const features = new Features([OP.phoneNodeReport], 'openapi');
  await render(<Probe api={api} features={features} ask={async (r) => { asked.push(r.id); return true; }} />);
  await flush();
  expect(reports).toHaveLength(1);
  expect(reports[0]).toMatchObject({ label: 'Pixel', share_position: false, lends: ['gps'] });
  // camera is not lent on this phone: it is never even shown
  expect(asked).toEqual(['psr_a']);
  expect(answers).toEqual([['psr_a', true]]);
});

it('does nothing on a box without phone nodes', async () => {
  const report = jest.fn();
  const api = v0Api({ reportPhoneNode: report });
  await render(<Probe api={api} features={new Features([], 'openapi')} ask={async () => true} />);
  await flush();
  expect(report).not.toHaveBeenCalled();
});
