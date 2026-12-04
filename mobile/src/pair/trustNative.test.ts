// SPDX-License-Identifier: Apache-2.0
// The JS side of the box-trust module with fake native modules shaped like the Android and iPhone ones.
import type { BoxTrustNative } from '../../modules/onemind-box-trust';
import { nativeTrust } from './trust';

const probe = { servedCa: 'ab', chainOk: true, caDer: 'AQ' };
const fake = (over: Partial<BoxTrustNative> = {}): BoxTrustNative & { probe: jest.Mock; claimPhone: jest.Mock } =>
  ({ pin: jest.fn(), clear: jest.fn(), pinned: jest.fn(() => null), probe: jest.fn(async () => probe), claimPhone: jest.fn(async () => 200), ...over }) as never;

describe('nativeTrust', () => {
  it('Android pins the whole app: mode pinned', () => {
    expect(nativeTrust(fake()).mode).toBe('pinned');
  });

  it('iPhone pins only for pairing (pinsAppTraffic false): the app reports system mode and never claims a pin', () => {
    expect(nativeTrust(fake({ pinsAppTraffic: false })).mode).toBe('system');
  });

  it('passes probe and claim through with the timeouts and protocol, and pin/clear to the module', async () => {
    const n = fake({ pinsAppTraffic: false });
    const t = nativeTrust(n);
    expect(await t.probe('https://box.local')).toBe(probe);
    expect(n.probe).toHaveBeenCalledWith('https://box.local', 6000);
    expect(await t.claimPhone!('https://box.local', 'AQ', 'CODE')).toBe(200);
    expect(n.claimPhone).toHaveBeenCalledWith('https://box.local', 'AQ', 'CODE', expect.any(Number), 10000);
    t.pin('AQ');
    t.clear();
    expect(n.pin).toHaveBeenCalledWith('AQ');
    expect(n.clear).toHaveBeenCalled();
  });
});
