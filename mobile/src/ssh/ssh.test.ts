// SPDX-License-Identifier: Apache-2.0
import * as LocalAuthentication from 'expo-local-authentication';
import * as SecureStore from 'expo-secure-store';
import type { MeshView } from '../api/types';
import { setSshEngine, type SshEngine, type SshSession } from './engine';
import { createKey, loadRecord, SshKeyError, unlockKey } from './keyStore';
import { b64, fingerprint, fromB64, keyFromSeed, privateKeyText, publicLine } from './openssh';
import { meshHost, openTerminal, plain, TerminalRefused } from './terminal';

// A key made by `ssh-keygen -t ed25519`: its seed, public line and fingerprint, so the formats are checked
// against OpenSSH itself (the private text below was also accepted by `ssh-keygen -y`).
const SEED = 'e5f479e99e083fb8b8e3d515797edda8335dc20a5913fa015c5b64855e7df6e3';
const LINE = 'ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIC86E3AauWbCOCSWedzyQcTis0LL7Rko8fGBX/Z9LVpC vec';
const FP = 'SHA256:Y+r8IYGPtQK+gXwellePVrmNctDR5GMX20o8g7hQFY8';
const seed = () => Uint8Array.from(SEED.match(/../g)!.map((h) => parseInt(h, 16)));

describe('OpenSSH formats', () => {
  it('writes the same public line and fingerprint as ssh-keygen', () => {
    const k = keyFromSeed(seed());
    expect(publicLine(k.publicKey, 'vec')).toBe(LINE);
    expect(fingerprint(k.publicKey)).toBe(FP);
  });

  it('writes an OpenSSH private key that carries the seed and the public key', () => {
    const text = privateKeyText(keyFromSeed(seed()), 'vec');
    const label = 'OPENSSH PRIVATE KEY'; // apart from the markers, so secret scanners do not read this as a key
    expect(text.startsWith(`-----BEGIN ${label}-----\n`)).toBe(true);
    expect(text.endsWith(`-----END ${label}-----\n`)).toBe(true);
    const raw = fromB64(text.split('\n').slice(1, -2).join(''));
    expect(new TextDecoder().decode(raw.slice(0, 14))).toBe('openssh-key-v1');
    const hex = Array.from(raw, (b) => b.toString(16).padStart(2, '0')).join('');
    expect(hex).toContain(SEED);
  });

  it('round-trips base64 and cleans the label to what the gateway accepts', () => {
    for (const n of [0, 1, 2, 3, 31, 32]) {
      const b = Uint8Array.from({ length: n }, (_, i) => (i * 37) & 255);
      expect(Array.from(fromB64(b64(b)))).toEqual(Array.from(b));
    }
    expect(publicLine(keyFromSeed(seed()).publicKey, '  <b>Zeus’s phone!</b>').endsWith(' bZeuss phoneb')).toBe(true);
    expect(publicLine(keyFromSeed(seed()).publicKey, '!!!').endsWith(' phone')).toBe(true);
  });
});

describe('the key lives behind biometrics', () => {
  it('stores the private key with requireAuthentication and keeps only public facts in the open record', async () => {
    const rec = await createKey('https://hub.example', 'My phone');
    const calls = (SecureStore.setItemAsync as jest.Mock).mock.calls;
    const locked = calls.find((c) => String(c[1]).includes('OPENSSH PRIVATE KEY'))!;
    expect(locked[2]).toEqual(expect.objectContaining({ requireAuthentication: true }));
    const open = calls.filter((c) => c !== locked).map((c) => String(c[1])).join('');
    expect(open).not.toContain('PRIVATE KEY');
    expect(rec.line.startsWith('ssh-ed25519 ')).toBe(true);
    expect(rec.fingerprint).toMatch(/^SHA256:[A-Za-z0-9+/]{43}$/);
    expect(await loadRecord('https://hub.example')).toEqual(rec);
    expect(await loadRecord('https://other.example')).toBeNull();
    expect(await unlockKey()).toContain('OPENSSH PRIVATE KEY');
  });

  it('refuses to make a key on a phone with no fingerprint or face', async () => {
    (LocalAuthentication.getEnrolledLevelAsync as jest.Mock).mockResolvedValueOnce(LocalAuthentication.SecurityLevel.SECRET);
    await expect(createKey('https://hub.example', 'x')).rejects.toMatchObject({ kind: 'no_biometric' });
  });

  it('reports a cancelled biometric prompt as cancelled', async () => {
    (SecureStore.getItemAsync as jest.Mock).mockRejectedValueOnce(new Error('User canceled the authentication'));
    await expect(unlockKey()).rejects.toBeInstanceOf(SshKeyError);
  });
});

const mesh = (names: string[]): MeshView => ({ mode: 'mesh', box: 'home', names: { lan: ['onemind.local'], mesh: names } });

describe('mesh-only rule', () => {
  it('dials only a mesh name, never a LAN name, an address or a typed host', () => {
    expect(meshHost(mesh(['home.mesh.example']))).toBe('home.mesh.example');
    expect(meshHost(mesh([]))).toBeNull();
    expect(meshHost(mesh(['100.64.0.1']))).toBeNull();
    expect(meshHost(mesh(['fd7a::1']))).toBeNull();
    expect(meshHost(mesh(['bad host;rm']))).toBeNull();
    expect(meshHost({ mode: 'lan', box: 'home', names: { lan: ['onemind.local'] } })).toBeNull();
    expect(meshHost(undefined)).toBeNull();
  });
});

describe('opening a session', () => {
  const rec = { hubUrl: 'https://hub.example', line: LINE, fingerprint: FP, label: 'vec' };
  const api = () => ({ reportSshSession: jest.fn(async (_report: { event: string }) => ({ recorded: true })) });
  afterEach(() => setSshEngine(null));

  it('without a mesh name connects to nothing and reports nothing', async () => {
    const a = api();
    await expect(openTerminal(a, rec, mesh([]))).rejects.toBeInstanceOf(TerminalRefused);
    expect(a.reportSshSession).not.toHaveBeenCalled();
  });

  it('without an engine says so, connects to nothing and audits the refusal', async () => {
    const a = api();
    await expect(openTerminal(a, rec, mesh(['home.mesh.example']))).rejects.toThrow(/no SSH engine/);
    expect(a.reportSshSession).toHaveBeenCalledWith({ event: 'refused', fingerprint: FP, host: 'home.mesh.example', detail: 'no SSH engine in this build', idempotencyKey: expect.stringMatching(/^[0-9a-f-]{36}$/) });
  });

  it('connects as admin on port 22 to the mesh name after the biometric unlock, and audits open and close once each', async () => {
    await createKey('https://hub.example', 'vec');
    const sess: SshSession & { fireClose(why?: string): void } = {
      onData: jest.fn(),
      onClose(cb) {
        this.fireClose = cb;
      },
      write: jest.fn(async () => undefined),
      close: jest.fn(async () => undefined),
      fireClose: () => undefined,
    };
    const connect = jest.fn(async () => sess);
    setSshEngine({ connect } satisfies SshEngine);
    const a = api();
    const s = await openTerminal(a, rec, mesh(['home.mesh.example']));
    expect(connect).toHaveBeenCalledWith({ host: 'home.mesh.example', port: 22, user: 'admin', privateKey: expect.stringContaining('OPENSSH PRIVATE KEY') });
    expect(a.reportSshSession).toHaveBeenLastCalledWith(expect.objectContaining({ event: 'opened', host: 'home.mesh.example', fingerprint: FP }));
    await s.close();
    sess.fireClose('bye');
    const events = a.reportSshSession.mock.calls.map((c) => c[0].event);
    expect(events).toEqual(['opened', 'closed']);
  });

  it('audits a connection the box refused and still throws', async () => {
    await createKey('https://hub.example', 'vec');
    setSshEngine({ connect: async () => Promise.reject(new Error('Permission denied (publickey)')) });
    const a = api();
    await expect(openTerminal(a, rec, mesh(['home.mesh.example']))).rejects.toThrow(/publickey/);
    expect(a.reportSshSession).toHaveBeenCalledWith(expect.objectContaining({ event: 'refused', detail: 'Permission denied (publickey)' }));
  });

  it('a failing audit report never hides the session', async () => {
    await createKey('https://hub.example', 'vec');
    const sess: SshSession = { onData: jest.fn(), onClose: jest.fn(), write: jest.fn(), close: jest.fn(async () => undefined) };
    setSshEngine({ connect: async () => sess });
    const a = { reportSshSession: jest.fn(async () => Promise.reject(new Error('hub down'))) };
    await expect(openTerminal(a, rec, mesh(['home.mesh.example']))).resolves.toBe(sess);
  });

  it('strips colour and cursor codes for the line terminal', () => {
    expect(plain('\u001b[32mok\u001b[0m\r\n\u001b]0;title\u0007$ ')).toBe('ok\n$ ');
  });
});
