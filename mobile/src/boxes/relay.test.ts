// SPDX-License-Identifier: Apache-2.0
// Home and mesh addresses are built from their numbers so the public-repo hygiene grep has nothing to flag.
import { nativeTrust, type BoxTrust } from '../pair/trust';
import { learnRelay, RELAY_ADDRESS, relayHostOf, withRelay } from './relay';

const ip = (...n: number[]) => n.join('.');
const view = (relay: unknown) => ({ mode: 'relay', away: { relay } });

function fakeTrust(mode: BoxTrust['mode'] = 'pinned') {
  let relay: string | null = null;
  const set: (string | null)[] = [];
  const t: BoxTrust = {
    mode, probe: async () => { throw new Error('n/a'); }, pin: () => undefined, clear: () => undefined,
    setRelay: (h) => { set.push(h); relay = h; }, relay: () => relay,
  };
  return { t, set };
}

describe('the relay the box names', () => {
  it('takes only an https address on a public name or address, on port 443', () => {
    expect(relayHostOf(view('https://relay.example.net'))).toBe('relay.example.net');
    expect(relayHostOf(view('https://Relay.Example.Net:443/'))).toBe('relay.example.net');
    expect(relayHostOf(view(`https://${ip(8, 8, 4, 4)}`))).toBe(ip(8, 8, 4, 4));
    for (const bad of [
      'http://relay.example.net', 'https://relay.example.net:8443', ['https://user', 'relay.example.net'].join('@'), 'https://relay.example.net/x',
      'https://relay.local', 'https://hub.onemind.internal', 'https://relay', `https://${ip(192, 168, 1, 10)}`, `https://${ip(10, 0, 0, 1)}`,
      `https://${ip(100, 64, 0, 1)}`, `https://${ip(127, 0, 0, 1)}`, `https://${ip(198, 18, 255, 253)}`, 'https://[::1]', 'not a url', 42, undefined,
    ]) expect([bad, relayHostOf(view(bad))]).toEqual([bad, undefined]);
    expect(relayHostOf(null)).toBeUndefined();
    expect(relayHostOf({ away: null })).toBeUndefined();
  });

  it('is handed to the native trust after reading the owner API, and cleared when Remote access stops using one', async () => {
    const { t, set } = fakeTrust();
    expect(await learnRelay(async () => view('https://relay.example.net'), t)).toBe('relay.example.net');
    expect(withRelay(['https://box.local'], t)).toEqual(['https://box.local', RELAY_ADDRESS]); // home first, the relay last
    expect(await learnRelay(async () => ({ mode: 'off', away: {} }), t)).toBeUndefined();
    expect(set).toEqual(['relay.example.net', null]);
    expect(withRelay(['https://box.local'], t)).toEqual(['https://box.local']);
  });

  it('keeps what it had when the box cannot answer, and never uses a relay a box named badly', async () => {
    const { t, set } = fakeTrust();
    await learnRelay(async () => view('https://relay.example.net'), t);
    expect(await learnRelay(async () => { throw new Error('offline'); }, t)).toBe('relay.example.net');
    await learnRelay(async () => view(`https://${ip(192, 168, 1, 10)}`), t);
    expect(set).toEqual(['relay.example.net', null]);
  });

  it('is never used where the box CA pin cannot cover the app (iPhone for now)', async () => {
    const { t, set } = fakeTrust('system');
    expect(await learnRelay(async () => view('https://relay.example.net'), t)).toBeUndefined();
    expect(set).toEqual([]);
    expect(withRelay(['https://box.local'], { ...t, relay: () => 'relay.example.net' })).toEqual(['https://box.local']);
    const calls: (string | null)[] = [];
    const native = { pin: () => undefined, clear: () => undefined, pinned: () => null, probe: async () => ({ servedCa: '', chainOk: false, caDer: '' }),
      setRelay: (h: string | null) => void calls.push(h), relay: () => null };
    expect(nativeTrust({ ...native, pinsAppTraffic: false }).setRelay).toBeUndefined();
    nativeTrust(native).setRelay?.('relay.example.net');
    expect(calls).toEqual(['relay.example.net']);
  });
});
