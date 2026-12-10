// SPDX-License-Identifier: Apache-2.0
// Issue 697: the phone app declares its protocol generation, and a hub that no longer serves it
// turns the whole app into "Update needed" instead of a crash or screens that misread its answers.
import { fireEvent, render, screen, within } from '@testing-library/react-native';
import { Linking, Platform } from 'react-native';
import App from '../../App';
import { HttpApi } from '../api/client';
import { BUILT_IN_PROTOCOL, PROTOCOL_HEADER, PROTOCOL_MAX_HEADER, PROTOCOL_MIN_HEADER, PROTOCOL_VERSION, protocolVersion, resetProtocolState } from './protocol';

// eslint-disable-next-line @typescript-eslint/no-require-imports
jest.mock('react-native-safe-area-context', () => require('react-native-safe-area-context/jest/mock').default);

const range = (min: number, max = min) => ({ [PROTOCOL_MIN_HEADER]: String(min), [PROTOCOL_MAX_HEADER]: String(max) });
const instance = { name: 'box', version: '0', hub_node_id: null };

const originalPlatform = Platform.OS;
afterEach(() => {
  resetProtocolState();
  Platform.OS = originalPlatform;
  jest.restoreAllMocks();
});

describe('protocol generation (sdk/contracts/protocol-versions.md)', () => {
  it('speaks a generation the committed OpenAPI contract serves (N or N-1)', () => {
    // eslint-disable-next-line @typescript-eslint/no-require-imports
    const spec = require('../../../sdk/openapi/onemind-v1.json') as { info: { 'x-onemind-protocol': { header: string; current: number } } };
    const proto = spec.info['x-onemind-protocol'];
    expect(proto.header).toBe(PROTOCOL_HEADER);
    expect(BUILT_IN_PROTOCOL).toBeLessThanOrEqual(proto.current);
    expect(BUILT_IN_PROTOCOL).toBeGreaterThanOrEqual(proto.current - 1);
  });

  it('a lab build may only lower its generation', () => {
    expect(protocolVersion(undefined)).toBe(BUILT_IN_PROTOCOL);
    expect(protocolVersion('1')).toBe(1);
    for (const bad of ['0', String(BUILT_IN_PROTOCOL + 1), 'two', '1.5', '']) expect(protocolVersion(bad)).toBe(BUILT_IN_PROTOCOL);
  });

  it('sends X-OneMind-Protocol and keeps working with a hub that serves it', async () => {
    const calls: RequestInit[] = [];
    const api = new HttpApi({ baseUrl: 'https://hub.test', token: 't', fetchFn: async (_u, init) => (calls.push(init ?? {}), Response.json(instance, { headers: range(1, PROTOCOL_VERSION) })) });
    expect((await api.instance()).name).toBe('box');
    expect((calls[0]!.headers as Record<string, string>)[PROTOCOL_HEADER]).toBe(String(PROTOCOL_VERSION));
  });

  it('a lab build below the SDK generation declares its own on JSON calls, not the SDK one', async () => {
    const saved = process.env.EXPO_PUBLIC_ONEMIND_PROTOCOL;
    process.env.EXPO_PUBLIC_ONEMIND_PROTOCOL = '1';
    try {
      const calls: RequestInit[] = [];
      let lab: { HttpApi: typeof HttpApi; version: number } | undefined;
      jest.isolateModules(() => {
        // eslint-disable-next-line @typescript-eslint/no-require-imports
        lab = { HttpApi: require('../api/client').HttpApi, version: require('./protocol').PROTOCOL_VERSION };
      });
      expect(lab!.version).toBe(1);
      const api = new lab!.HttpApi({ baseUrl: 'https://hub.test', token: 't', fetchFn: async (_u, init) => (calls.push(init ?? {}), Response.json(instance, { headers: range(1, BUILT_IN_PROTOCOL) })) });
      expect((await api.instance()).name).toBe('box');
      expect((calls[0]!.headers as Record<string, string>)[PROTOCOL_HEADER]).toBe('1');
      expect(Object.keys(calls[0]!.headers as Record<string, string>).filter((k) => k.toLowerCase() === PROTOCOL_HEADER.toLowerCase())).toHaveLength(1);
    } finally {
      if (saved === undefined) delete process.env.EXPO_PUBLIC_ONEMIND_PROTOCOL;
      else process.env.EXPO_PUBLIC_ONEMIND_PROTOCOL = saved;
    }
  });

  it('keeps the Android compatibility gate and gives APK installs an update path', async () => {
    Platform.OS = 'android';
    const open = jest.spyOn(Linking, 'openURL').mockRejectedValueOnce(new Error('no browser'));
    const refusal = () => Response.json({ error: 'upgrade_required', reason: 'protocol_too_old', message: 'Update the app.' }, { status: 400, headers: range(PROTOCOL_VERSION + 1) });
    const api = new HttpApi({ baseUrl: 'https://hub.test', token: 't', fetchFn: async () => refusal() });
    await expect(api.instance()).rejects.toMatchObject({ code: 'upgrade_required' });
    await render(<App />);
    const gate = await screen.findByTestId('update-needed');
    expect(gate).toHaveProp('edges', { top: 'additive', right: 'additive', bottom: 'additive', left: 'additive' });
    expect(screen.getByText('Update needed')).toBeTruthy();
    expect(screen.queryByTestId('pair-card')).toBeNull();
    expect(screen.getByText('Update the OneMind app to connect to this box.')).toBeTruthy();
    expect(screen.queryByText(/App protocol/)).toBeNull();
    await fireEvent.press(within(gate).getByRole('button', { name: 'Show support details' }));
    expect(screen.getByText(`App protocol ${PROTOCOL_VERSION}. Box supports protocol ${PROTOCOL_VERSION + 1}.`)).toBeTruthy();
    await fireEvent.press(screen.getByRole('button', { name: 'Hide support details' }));
    expect(screen.queryByText(/App protocol/)).toBeNull();

    await fireEvent.press(screen.getByRole('button', { name: 'Open OneMind releases' }));
    expect(open).toHaveBeenCalledWith('https://github.com/onemindos/ONEMINDOS/releases');
    expect(await screen.findByText(/Open github.com\/onemindos\/ONEMINDOS\/releases in your browser/)).toBeTruthy();
  });
});
