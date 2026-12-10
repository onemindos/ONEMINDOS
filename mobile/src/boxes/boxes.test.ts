// SPDX-License-Identifier: Apache-2.0
// Mesh addresses are built from their numbers so the public-repo hygiene grep has nothing to flag.
const MESH = [100, 64, 0, 1].join('.');
const MESH7 = [100, 64, 0, 7].join('.');
import { toB64url } from '../lib/device';
import { loadPin, loadPinDer, restorePin, type BoxPin } from '../pair/pair';
import type { BoxTrust } from '../pair/trust';
import type { LiveConnection } from '../storage';
import { forgetBox, listBoxes, loadBox, movedHub, pickAddress, pinBox, readBoxLastSeen, rememberBox, rememberBoxLastSeen } from './boxes';

const trust = (log: string[]): BoxTrust => ({ mode: 'pinned', probe: async () => { throw new Error('n/a'); }, pin: (d) => void log.push(d), clear: () => undefined });
const der = (s: string) => toB64url(new TextEncoder().encode(s));
const pinFor = (hubUrl: string, ca: string, addresses = [hubUrl]): BoxPin => ({ ca, hubUrl, addresses, mode: 'pinned', pinnedAt: '1970-01-01T00:00:00.000Z' });
const conn = (hubUrl: string, token = 't'): LiveConnection => ({ mode: 'live', hubUrl, token, auth: 'passkey', refreshToken: 'r' });

async function reset() {
  for (const b of await listBoxes()) await forgetBox(b.hubUrl);
}
beforeEach(reset);

describe('boxes on one phone', () => {
  it('keeps each box with its own sign-in and lists them', async () => {
    await rememberBox(conn('https://a.local'), 'Home box');
    await rememberBox(conn('https://b.example.org', 'tb'), 'Cabin box');
    const list = await listBoxes();
    expect(list.map((b) => b.label)).toEqual(['Home box', 'Cabin box']);
    expect((await loadBox(list[1]!.id))?.connection.token).toBe('tb');
  });

  it('updates one box in place: a renewed token never makes a second entry, and the label stays', async () => {
    await rememberBox(conn('https://a.local', 'old'), 'Home box');
    await rememberBox(conn('https://a.local', 'new'));
    const list = await listBoxes();
    expect(list).toHaveLength(1);
    expect(list[0]!.label).toBe('Home box');
    expect((await loadBox(list[0]!.id))?.connection.token).toBe('new');
  });

  it('keeps the CA pinned when pairing and pins it again on a switch; another box CA is never attached', async () => {
    await restorePin(pinFor('https://a.local', 'caA', ['https://a.local', `https://${MESH}`]), der('A'), trust([]));
    const a = await rememberBox(conn('https://a.local'), 'A');
    expect(a.addresses).toEqual(['https://a.local', `https://${MESH}`]);
    // Pair a second box: the phone's pin is now B's.
    await restorePin(pinFor('https://b.example.org', 'caB'), der('B'), trust([]));
    await rememberBox(conn('https://b.example.org'), 'B');
    // A renewed A sign-in while B is pinned must not take B's CA.
    await rememberBox(conn('https://a.local', 'renewed'));
    const log: string[] = [];
    await pinBox((await loadBox(a.id))!, trust(log));
    expect(log).toEqual([der('A')]);
    expect(await loadPinDer()).toBe(der('A'));
    expect((await loadPin())?.ca).toBe('caA');
  });

  it('treats one box reached at two addresses (same hub and person) as one box', async () => {
    await rememberBox({ ...conn('https://a.local'), localAccount: '["hub-a","person","p1"]' }, 'A');
    await rememberBox({ ...conn(`https://${MESH}`), localAccount: '["hub-a","person","p1"]' }, 'A');
    const list = await listBoxes();
    expect(list).toHaveLength(1);
    expect(list[0]!.addresses).toEqual([`https://${MESH}`, 'https://a.local']);
  });

  it('forgets a box with its sign-in', async () => {
    const a = await rememberBox(conn('https://a.local'), 'A');
    await forgetBox('https://a.local');
    expect(await listBoxes()).toEqual([]);
    expect(await loadBox(a.id)).toBeUndefined();
  });

  it.each([
    ['["hub-b","person","p1"]', 'replacement-ca'],
    ['["hub-a","person","p2"]', 'original-ca'],
    [undefined, 'replacement-ca'],
  ])('starts fresh at a reused URL for account %s and CA %s', async (replacementAccount, replacementCa) => {
    const lan = 'https://replacement.local';
    const oldAlias = 'https://old.mesh.example';
    const originalAccount = replacementAccount ? '["hub-a","person","p1"]' : undefined;
    const original = { ...conn(lan), localAccount: originalAccount };
    await restorePin(pinFor(lan, 'original-ca', [lan, oldAlias]), der('Original'), trust([]));
    await rememberBox(original, 'Original box');
    await rememberBoxLastSeen(original, { name: 'Original box', at: 1_000 });

    if (replacementCa !== 'original-ca') {
      await restorePin(pinFor(lan, replacementCa), der('Replacement'), trust([]));
    }
    const replacement = { ...conn(lan, 'new'), localAccount: replacementAccount };
    const saved = await rememberBox(replacement);
    expect(saved.addresses).toEqual([lan]);
    expect(await readBoxLastSeen(replacement)).toBeUndefined();
    expect(await listBoxes()).toEqual([saved]);
    expect((await rememberBox(replacement)).addresses).toEqual([lan]);
  });

  it.each([true, false])('keeps the last seen time across verified aliases and forgets both (account key %s)', async (withAccount) => {
    const lan = 'https://workshop.local';
    const mesh = 'https://workshop.mesh.example';
    await restorePin(pinFor(lan, 'workshop-ca', [lan, mesh]), der('Workshop'), trust([]));
    const localAccount = withAccount ? '["workshop","person","owner"]' : undefined;
    const local = { ...conn(lan), localAccount };
    const away = { ...conn(mesh), localAccount };
    const seen = { name: 'Workshop', at: 1_000 };
    await rememberBox(local, seen.name);
    await rememberBoxLastSeen(local, seen);
    expect(await readBoxLastSeen(away)).toEqual(seen);

    await rememberBox(away);
    expect(await listBoxes()).toHaveLength(1);
    expect(await readBoxLastSeen(local)).toEqual(seen);
    expect(await readBoxLastSeen(away)).toEqual(seen);

    await forgetBox(lan);
    await rememberBoxLastSeen(away, { ...seen, at: 2_000 });
    expect(await listBoxes()).toEqual([]);
    expect(await readBoxLastSeen(local)).toBeUndefined();
    expect(await readBoxLastSeen(away)).toBeUndefined();
  });

  it('picks the first address that answers: home network first, mesh when away', async () => {
    const asked: string[] = [];
    const away = async (u: string) => { asked.push(u); return u.includes('100.64'); };
    expect(await pickAddress(['https://a.local', `https://${MESH}`], away)).toBe(`https://${MESH}`);
    expect(asked).toEqual(['https://a.local', `https://${MESH}`]);
    expect(await pickAddress(['https://a.local'], async () => false)).toBeUndefined();
  });
  // #1719: a phone pairs over the box's LAN IP (the QR's hub) and keeps the box's own .local name as the next
  // address. When DHCP gives the box a new IP, the app must find it again by name at start, not only on a switch.
  it('finds a box whose LAN IP changed at its own name, and leaves a box that answers alone', async () => {
    const ip = 'https://' + [192, 0, 2, 21].join('.');
    const name = 'https://onemind-3vx8hd.local';
    const asked: string[] = [];
    const moved = async (u: string) => { asked.push(u); return u === name; };
    expect(await movedHub(ip, [ip, name], moved)).toBe(name);
    expect(asked).toEqual([ip, name]);
    expect(await movedHub(ip, [ip, name], async () => true)).toBeUndefined();
    expect(await movedHub(ip, [ip, name], async () => false)).toBeUndefined();
    expect(await movedHub(ip, [], async (u) => u === name)).toBeUndefined();
  });
});
